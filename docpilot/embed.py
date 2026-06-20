"""Embeddings with two interchangeable backends.

local  -> fastembed (ONNX bge-small): no torch, no key, runs offline. Default.
openai -> OpenAI-compatible /embeddings endpoint: needs a key, used if you'd
          rather not install the local model.

bge models retrieve better when the *query* carries a short instruction; passages
are embedded plain. We honour that below.
"""
from __future__ import annotations

import numpy as np
import requests

from .config import Config

_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def _normalize(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return mat / norms


class Embedder:
    dim: int = 0

    def embed_passages(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError

    def embed_query(self, text: str) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError


class LocalEmbedder(Embedder):
    def __init__(self, model_name: str):
        try:
            from fastembed import TextEmbedding
        except ImportError as e:  # pragma: no cover
            raise ImportError(
                "Local embeddings need fastembed. Install with `pip install fastembed`, "
                "or set DOCPILOT_EMBEDDER=openai to use an API instead."
            ) from e
        self.model = TextEmbedding(model_name=model_name)
        self._is_bge = "bge" in model_name.lower()
        # probe dim
        probe = next(iter(self.model.embed(["dim probe"])))
        self.dim = len(probe)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        vecs = list(self.model.embed(texts))
        return _normalize(np.array(vecs, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        q = (_BGE_QUERY_PREFIX + text) if self._is_bge else text
        vec = next(iter(self.model.embed([q])))
        return _normalize(np.array([vec], dtype=np.float32))[0]


class OpenAIEmbedder(Embedder):
    def __init__(self, cfg: Config):
        if not cfg.openai_api_key:
            raise ValueError("DOCPILOT_EMBEDDER=openai requires OPENAI_API_KEY.")
        self.cfg = cfg
        self.model = cfg.openai_embed_model
        self.url = f"{cfg.openai_base_url.rstrip('/')}/embeddings"
        self.headers = {"Authorization": f"Bearer {cfg.openai_api_key}"}
        self.dim = 1536  # text-embedding-3-small

    def _embed(self, texts: list[str]) -> np.ndarray:
        r = requests.post(
            self.url, headers=self.headers,
            json={"model": self.model, "input": texts}, timeout=60,
        )
        r.raise_for_status()
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        return _normalize(np.array([d["embedding"] for d in data], dtype=np.float32))

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed(texts)

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([text])[0]


def get_embedder(cfg: Config) -> Embedder:
    if cfg.embedder == "openai":
        return OpenAIEmbedder(cfg)
    return LocalEmbedder(cfg.local_embed_model)
