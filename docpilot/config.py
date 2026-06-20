"""Configuration — everything is overridable via environment variables or a .env file.

Sensible defaults assume you're running the self-hosted Anakin scraper locally
(`make up` -> http://localhost:8080) and using local embeddings (no keys needed).
Only the LLM that writes the final answer needs a key.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # python-dotenv optional
    pass


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    # --- Anakin scraper -----------------------------------------------------
    # Default to the hosted API (https://api.anakin.io) so `pipx install docpilot`
    # works without Docker. Set ANAKIN_API_URL=http://localhost:8080 to use the
    # self-hosted scraper (free, keyless) once you've run `make up` in anakinscraper-oss.
    anakin_api_url: str = os.getenv("ANAKIN_API_URL", "https://api.anakin.io")
    anakin_api_key: str | None = os.getenv("ANAKIN_API_KEY") or None
    # Docs are often JS-heavy (Stripe, Razorpay) -> let the browser handler render them.
    use_browser: bool = _bool("ANAKIN_USE_BROWSER", True)
    scrape_timeout: int = int(os.getenv("ANAKIN_SCRAPE_TIMEOUT", "45"))

    # --- Storage ------------------------------------------------------------
    home: Path = field(default_factory=lambda: Path(os.getenv("DOCPILOT_HOME", str(Path.home() / ".docpilot"))))

    # --- Embeddings ---------------------------------------------------------
    # "local"  -> fastembed (ONNX, no torch, no key, runs offline)
    # "openai" -> OpenAI-compatible embeddings endpoint (needs key)
    embedder: str = os.getenv("DOCPILOT_EMBEDDER", "local")
    local_embed_model: str = os.getenv("DOCPILOT_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
    openai_embed_model: str = os.getenv("DOCPILOT_OPENAI_EMBED_MODEL", "text-embedding-3-small")

    # --- LLM (writes the final answer) -------------------------------------
    # provider: "openai" (also works for any OpenAI-compatible server incl. Ollama),
    #           or "anthropic".
    llm_provider: str = os.getenv("DOCPILOT_LLM_PROVIDER", "openai")
    llm_model: str = os.getenv("DOCPILOT_LLM_MODEL", "gpt-4o-mini")
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY") or None
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY") or None
    anthropic_base_url: str = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1")

    # --- Retrieval / chunking ----------------------------------------------
    chunk_chars: int = int(os.getenv("DOCPILOT_CHUNK_CHARS", "1200"))
    top_k: int = int(os.getenv("DOCPILOT_TOP_K", "5"))
    # Honest grounding thresholds on cosine similarity (tune per embed model).
    high_threshold: float = float(os.getenv("DOCPILOT_HIGH", "0.55"))
    medium_threshold: float = float(os.getenv("DOCPILOT_MEDIUM", "0.40"))
    # Below this we refuse rather than hallucinate.
    floor_threshold: float = float(os.getenv("DOCPILOT_FLOOR", "0.40"))

    def ensure_home(self) -> Path:
        self.home.mkdir(parents=True, exist_ok=True)
        return self.home


def load_config() -> Config:
    cfg = Config()
    cfg.ensure_home()
    return cfg
