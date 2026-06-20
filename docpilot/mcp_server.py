"""MCP server — exposes docpilot's local docs knowledge base as tools any
MCP-compatible client (Claude Desktop, Cursor, Windsurf, Zed) can call live
while you code.

The win: your indexed docs become persistent, private context for the AI agent
inside your editor — not the public web, not a hallucination, not the agent's
training cutoff. Just your docs, cited, grounded.

Transports:
  stdio  — for desktop clients (Claude Desktop, Cursor)  ← default
  http   — for remote / network clients
"""
from __future__ import annotations

import json
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from . import answer as ans
from .config import load_config
from .embed import get_embedder
from .store import VectorStore


# Lazy globals so we only load the embedder on first call (saves ~3s on cold start)
_cfg = None
_embedder = None
_store = None


def _ctx():
    global _cfg, _embedder, _store
    if _cfg is None:
        _cfg = load_config()
        _store = VectorStore(_cfg.ensure_home())
        _embedder = get_embedder(_cfg)
    return _cfg, _embedder, _store


mcp = FastMCP("docpilot")


@mcp.tool()
def list_indexed_docs() -> str:
    """List the documentation sources currently indexed in docpilot's local
    knowledge base, with chunk counts. Call this first to see what docs are
    available before asking questions."""
    _, _, store = _ctx()
    counts = store.sources()
    if not counts:
        return "No docs indexed yet. Run `docpilot index <url>` in a terminal to add some."
    return json.dumps({"indexed_sources": counts}, indent=2)


@mcp.tool()
def ask_docs(
    question: Annotated[str, Field(description="A specific technical question to answer from the indexed docs.")],
    source: Annotated[str | None, Field(description="Optional: restrict to one indexed source (e.g. 'stripe', 'razorpay').")] = None,
) -> str:
    """Answer a developer question using docpilot's local, indexed documentation —
    grounded, cited, and refused-when-not-known.

    Returns a structured answer with sources. If the docs don't cover the question,
    the response will say so explicitly instead of hallucinating, and suggest
    adjacent topics that ARE covered. Use this instead of guessing or web-searching
    when working with docs the user has indexed locally."""
    cfg, embedder, store = _ctx()
    res = ans.ask(store, embedder, question, cfg, sources=[source] if source else None)
    return json.dumps({
        "grounded": res.grounded,
        "answer": res.answer if res.grounded else None,
        "refusal": None if res.grounded else res.answer,
        "suggestion": res.suggestion or None,
        "confidence": res.confidence,
        "top_similarity": round(res.top_score, 3),
        "sources": [
            {"source": s.source, "heading": s.heading_path, "url": s.url, "similarity": round(s.score, 3)}
            for s in (res.sources if res.grounded else res.related or res.sources)
        ],
    }, indent=2)


@mcp.tool()
def compare_docs(
    question: Annotated[str, Field(description="The topic to compare, e.g. 'webhook signature verification'.")],
    sources: Annotated[list[str] | None, Field(description="Optional: which indexed sources to compare. Defaults to all.")] = None,
) -> str:
    """Compare how multiple indexed documentation sources handle the same topic.
    Use this when the user is choosing between providers (e.g. Stripe vs Razorpay)
    or when they ask 'how does X differ between A and B'."""
    cfg, embedder, store = _ctx()
    src_list = sources or list(store.sources().keys())
    if len(src_list) < 2:
        return json.dumps({"error": "Need at least 2 indexed sources to compare.",
                           "available": list(store.sources().keys())}, indent=2)
    res = ans.compare(store, embedder, question, cfg, src_list)
    return json.dumps({
        "comparison": res.answer,
        "confidence": res.confidence,
        "top_similarity": round(res.top_score, 3),
        "sources": [
            {"source": s.source, "heading": s.heading_path, "url": s.url, "similarity": round(s.score, 3)}
            for s in res.sources
        ],
    }, indent=2)


def run_stdio() -> None:
    """Run the MCP server over stdio (default for Claude Desktop, Cursor, etc.)."""
    mcp.run(transport="stdio")


def run_http(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Run the MCP server over HTTP (for remote / network clients)."""
    # FastMCP's built-in streamable HTTP transport
    mcp.settings.host = host
    mcp.settings.port = port
    mcp.run(transport="streamable-http")
