"""The copilot brain: retrieve -> ground/refuse -> answer (code & command aware).

Honesty features that win trust in a demo:
  * Confidence is *derived from retrieval similarity*, not a hardcoded label.
  * If the best match is below the floor, we refuse ("not in these docs") instead
    of inventing an answer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config
from .embed import Embedder
from .llm import complete
from .store import VectorStore

ASK_SYSTEM = """You are Docpilot, a precise developer documentation assistant.
Answer ONLY using the provided DOCUMENTATION CONTEXT below. Do not use outside knowledge.

REFUSAL RULE (highest priority):
- If the context does not actually answer the question, your ENTIRE reply must be exactly:
  NOT_IN_DOCS
  Nothing before it, nothing after it. No explanation, no apology, no partial answer.
  Never append NOT_IN_DOCS to a real answer.

WHEN YOU CAN ANSWER, follow this format:
1) A 1-3 sentence explanation in your own words.
2) The exact code snippet from the docs in a fenced block with its language tag (```javascript, ```python, etc.). INCLUDE THIS SECTION ONLY IF a matching snippet exists in the context. Do not invent code. Do not translate code into a different language than what the docs show.
3) A terminal command in a fenced ```bash block. INCLUDE THIS SECTION ONLY IF the docs give an actual shell command. Otherwise OMIT this section entirely — do not write "Not applicable" or "N/A".

LANGUAGE PREFERENCE:
- If the user asks for a specific language (e.g. "Node.js", "Python"), pick the snippet in that language from the context. If the context only has another language, use that and note the language in your explanation.

STYLE:
- Be tight. No padding, no preamble, no "Sure!", no headers like "Answer:".
- Do not write source URLs or citations inline — those are added separately by the renderer."""

COMPARE_SYSTEM = """You are Docpilot, comparing how two documentation sources handle a topic.
Use ONLY the provided context, which is grouped by SOURCE. Produce a short side-by-side:
for each source give the approach and the key code/command if present, then a 1-2 line
'Bottom line' on how they differ. If a source's context lacks the answer, say so for that
source. Do not use outside knowledge."""


SUGGEST_SYSTEM = """The user asked a question that is NOT covered in the indexed documentation.
You will receive the user's question plus a list of TOPIC TITLES (page > heading) that ARE in the docs and are the closest neighbours by embedding similarity.

Your job: write a SHORT, friendly redirect (1-3 sentences) that:
- Plainly states the docs don't cover their exact question.
- Suggests at most 2 of the most relevant adjacent topics from the list, by name, as things the docs DO cover that they might want instead.
- Does NOT invent any answer to the original question. Do NOT speculate. Do NOT use outside knowledge.

Format: plain prose, no bullet list, no headings. Tight."""


@dataclass
class Source:
    url: str
    heading_path: str
    source: str
    score: float


@dataclass
class AnswerResult:
    question: str
    answer: str
    sources: list[Source] = field(default_factory=list)
    confidence: str = "Low"
    top_score: float = 0.0
    grounded: bool = True
    is_compare: bool = False
    suggestion: str = ""        # friendly redirect when not grounded
    related: list[Source] = field(default_factory=list)  # closest in-docs topics


def _confidence(score: float, cfg: Config) -> str:
    if score >= cfg.high_threshold:
        return "High"
    if score >= cfg.medium_threshold:
        return "Medium"
    return "Low"


def _build_suggestion(question: str, hits: list[tuple[float, dict]], cfg: Config) -> tuple[str, list[Source]]:
    """When the docs don't have the answer, ask the LLM to redirect to the
    closest topics that ARE in the docs. Strictly bounded to titles — no hallucinated content."""
    if not hits:
        return "", []
    seen: set[tuple[str, str]] = set()
    related: list[Source] = []
    titles: list[str] = []
    for score, m in hits[:6]:
        key = (m["url"], m["heading_path"])
        if key in seen:
            continue
        seen.add(key)
        related.append(Source(m["url"], m["heading_path"], m["source"], score))
        path = f"{m['page_title']} > {m['heading_path']}".strip(" >") or m["url"]
        titles.append(f"- [{m['source']}] {path}")
        if len(titles) >= 5:
            break
    user = (
        f"USER QUESTION: {question}\n\n"
        f"CLOSEST TOPICS THAT ARE IN THE DOCS:\n" + "\n".join(titles)
    )
    try:
        msg = complete(SUGGEST_SYSTEM, user, cfg, temperature=0.2).strip()
    except Exception:  # noqa: BLE001 — suggestion is best-effort
        msg = ""
    return msg, related[:3]


def _context_block(hits: list[tuple[float, dict]], show_source: bool = False) -> str:
    blocks = []
    for score, m in hits:
        tag = f"[{m['source']}] " if show_source else ""
        head = f"{tag}{m['page_title']} > {m['heading_path']}".strip(" >")
        blocks.append(f"--- {head}\nURL: {m['url']}\n{m['text']}")
    return "\n\n".join(blocks)


def ask(store: VectorStore, embedder: Embedder, question: str, cfg: Config,
        sources: list[str] | None = None) -> AnswerResult:
    qvec = embedder.embed_query(question)
    hits = store.query(qvec, cfg.top_k, sources=sources)
    if not hits:
        return AnswerResult(question, "Nothing indexed yet. Run `docpilot index <url>` first.",
                            grounded=False, confidence="Low")

    top = hits[0][0]
    if top < cfg.floor_threshold:
        msg, related = _build_suggestion(question, hits, cfg)
        return AnswerResult(
            question,
            "I couldn't find this in the indexed docs.",
            sources=[Source(m["url"], m["heading_path"], m["source"], s) for s, m in hits[:2]],
            confidence="Low", top_score=top, grounded=False,
            suggestion=msg, related=related,
        )

    context = _context_block(hits)
    user = f"DOCUMENTATION CONTEXT:\n{context}\n\nQUESTION: {question}"
    text = complete(ASK_SYSTEM, user, cfg)

    if text.strip().upper().startswith("NOT_IN_DOCS"):
        msg, related = _build_suggestion(question, hits, cfg)
        return AnswerResult(question, "I couldn't find this in the indexed docs.",
                            confidence="Low", top_score=top, grounded=False,
                            sources=[Source(m["url"], m["heading_path"], m["source"], s) for s, m in hits[:2]],
                            suggestion=msg, related=related)

    return AnswerResult(
        question=question,
        answer=text,
        sources=[Source(m["url"], m["heading_path"], m["source"], s) for s, m in hits],
        confidence=_confidence(top, cfg),
        top_score=top,
        grounded=True,
    )


def compare(store: VectorStore, embedder: Embedder, question: str, cfg: Config,
            sources: list[str]) -> AnswerResult:
    qvec = embedder.embed_query(question)
    grouped_hits: list[tuple[float, dict]] = []
    src_objs: list[Source] = []
    for src in sources:
        hits = store.query(qvec, max(2, cfg.top_k // 2), sources=[src])
        grouped_hits.extend(hits)
        src_objs.extend(Source(m["url"], m["heading_path"], m["source"], s) for s, m in hits)

    if not grouped_hits:
        return AnswerResult(question, "Nothing indexed for those sources yet.",
                            grounded=False, is_compare=True)

    grouped_hits.sort(key=lambda h: (h[1]["source"], -h[0]))
    context = _context_block(grouped_hits, show_source=True)
    user = f"DOCUMENTATION CONTEXT (grouped by source):\n{context}\n\nCOMPARE: {question}"
    text = complete(COMPARE_SYSTEM, user, cfg)
    top = max(h[0] for h in grouped_hits)
    return AnswerResult(
        question=question, answer=text, sources=src_objs,
        confidence=_confidence(top, cfg), top_score=top, grounded=True, is_compare=True,
    )
