"""Turn a page's markdown into retrieval chunks.

Two rules that matter for *docs* specifically:
  1. Carry a heading breadcrumb (Page > H2 > H3) on every chunk — improves both
     retrieval quality and the citation we show the user.
  2. Never split inside a fenced code block. Code is the payload in dev docs; a
     half-snippet is worse than useless.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE = re.compile(r"^\s*(```|~~~)(.*)$")
_LANG = re.compile(r"```([a-zA-Z0-9_+-]+)")


@dataclass
class Chunk:
    text: str                # raw text shown to the user
    url: str
    heading_path: str        # "Webhooks > Verify signatures"
    page_title: str
    has_code: bool = False
    code_langs: list[str] = field(default_factory=list)

    def embed_text(self) -> str:
        # Prepend the breadcrumb so the embedding knows the section context.
        prefix = f"{self.page_title} > {self.heading_path}".strip(" >")
        return f"{prefix}\n\n{self.text}" if prefix else self.text


def _flush(buf: list[str], headings: dict[int, str], url: str, title: str) -> Chunk | None:
    text = "\n".join(buf).strip()
    if not text:
        return None
    path = " > ".join(headings[k] for k in sorted(headings) if headings[k])
    langs = _LANG.findall(text)
    return Chunk(
        text=text,
        url=url,
        heading_path=path,
        page_title=title,
        has_code="```" in text or "~~~" in text,
        code_langs=sorted(set(langs)),
    )


def chunk_markdown(markdown: str, url: str, max_chars: int = 1200) -> list[Chunk]:
    lines = markdown.splitlines()
    chunks: list[Chunk] = []
    buf: list[str] = []
    headings: dict[int, str] = {}
    title = ""
    in_code = False
    size = 0

    for line in lines:
        fence = _FENCE.match(line)
        if fence:
            in_code = not in_code
            buf.append(line)
            size += len(line)
            continue

        if not in_code:
            h = _HEADING.match(line)
            if h:
                level = len(h.group(1))
                text = h.group(2).strip()
                if level == 1 and not title:
                    title = text
                # New heading at this level -> close the current chunk first.
                if buf and size > 0:
                    c = _flush(buf, headings, url, title)
                    if c:
                        chunks.append(c)
                    buf, size = [], 0
                # Reset deeper headings.
                for deeper in [k for k in headings if k >= level]:
                    headings.pop(deeper, None)
                headings[level] = text
                continue

        buf.append(line)
        size += len(line) + 1

        # Only break on size when we're outside a code fence.
        if size >= max_chars and not in_code:
            c = _flush(buf, headings, url, title)
            if c:
                chunks.append(c)
            buf, size = [], 0

    c = _flush(buf, headings, url, title)
    if c:
        chunks.append(c)
    # Drop trivially tiny chunks (nav crumbs etc.)
    return [c for c in chunks if len(c.text) > 40]
