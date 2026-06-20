"""A tiny, dependency-light vector store.

Brute-force cosine over a normalized numpy matrix. For a few thousand chunks this
is instant and — importantly for a hackathon — has zero moving parts to break.
Everything persists under DOCPILOT_HOME so the knowledge base is local and survives
restarts (no re-scraping). Per-source tagging powers multi-doc compare.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .indexing import Chunk


class VectorStore:
    def __init__(self, home: Path):
        self.home = home
        self.vec_path = home / "vectors.npy"
        self.meta_path = home / "meta.jsonl"
        self._vectors: np.ndarray | None = None
        self._meta: list[dict] = []
        self._load()

    # -- persistence --------------------------------------------------------
    def _load(self) -> None:
        if self.vec_path.exists() and self.meta_path.exists():
            self._vectors = np.load(self.vec_path)
            self._meta = [json.loads(l) for l in self.meta_path.read_text().splitlines() if l.strip()]
        else:
            self._vectors = None
            self._meta = []

    def _save(self) -> None:
        if self._vectors is not None:
            np.save(self.vec_path, self._vectors)
        with self.meta_path.open("w") as f:
            for m in self._meta:
                f.write(json.dumps(m) + "\n")

    # -- writes -------------------------------------------------------------
    def add(self, source: str, chunks: list[Chunk], vectors: np.ndarray) -> int:
        rows = []
        for c in chunks:
            rows.append({
                "source": source,
                "url": c.url,
                "heading_path": c.heading_path,
                "page_title": c.page_title,
                "has_code": c.has_code,
                "code_langs": c.code_langs,
                "text": c.text,
            })
        if self._vectors is None:
            self._vectors = vectors.astype(np.float32)
        else:
            self._vectors = np.vstack([self._vectors, vectors.astype(np.float32)])
        self._meta.extend(rows)
        self._save()
        return len(rows)

    def clear(self, source: str | None = None) -> None:
        if source is None:
            self._vectors, self._meta = None, []
        else:
            keep = [i for i, m in enumerate(self._meta) if m["source"] != source]
            self._vectors = self._vectors[keep] if self._vectors is not None and keep else None
            self._meta = [self._meta[i] for i in keep]
        self._save()

    # -- reads --------------------------------------------------------------
    def sources(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for m in self._meta:
            counts[m["source"]] = counts.get(m["source"], 0) + 1
        return counts

    def query(self, qvec: np.ndarray, k: int, sources: list[str] | None = None) -> list[tuple[float, dict]]:
        if self._vectors is None or not self._meta:
            return []
        sims = self._vectors @ qvec  # both normalized -> cosine
        idx = np.argsort(-sims)
        out: list[tuple[float, dict]] = []
        for i in idx:
            m = self._meta[i]
            if sources and m["source"] not in sources:
                continue
            out.append((float(sims[i]), m))
            if len(out) >= k:
                break
        return out
