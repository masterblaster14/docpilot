"""One function to get a completion, whichever provider you configured.

  openai    -> works with OpenAI *and* any OpenAI-compatible server (incl. Ollama:
               set OPENAI_BASE_URL=http://localhost:11434/v1 for true-offline answers).
  anthropic -> Claude via the Messages API.

Plain `requests` on purpose — no heavyweight SDKs to install during a sprint.
"""
from __future__ import annotations

import requests

from .config import Config


class LLMError(RuntimeError):
    pass


def complete(system: str, user: str, cfg: Config, temperature: float = 0.1) -> str:
    if cfg.llm_provider == "anthropic":
        return _anthropic(system, user, cfg, temperature)
    return _openai(system, user, cfg, temperature)


def _openai(system: str, user: str, cfg: Config, temperature: float) -> str:
    if not cfg.openai_api_key and "localhost" not in cfg.openai_base_url and "127.0.0.1" not in cfg.openai_base_url:
        raise LLMError("OPENAI_API_KEY is not set (needed for the answer step).")
    url = f"{cfg.openai_base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {cfg.openai_api_key or 'local'}"}
    body = {
        "model": cfg.llm_model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    try:
        r = requests.post(url, headers=headers, json=body, timeout=600)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except requests.RequestException as e:
        raise LLMError(f"LLM request failed: {e}") from e


def _anthropic(system: str, user: str, cfg: Config, temperature: float) -> str:
    if not cfg.anthropic_api_key:
        raise LLMError("ANTHROPIC_API_KEY is not set.")
    url = f"{cfg.anthropic_base_url.rstrip('/')}/messages"
    headers = {
        "x-api-key": cfg.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    body = {
        "model": cfg.llm_model,
        "max_tokens": 1024,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    try:
        r = requests.post(url, headers=headers, json=body, timeout=90)
        r.raise_for_status()
        parts = r.json().get("content", [])
        return "".join(p.get("text", "") for p in parts).strip()
    except requests.RequestException as e:
        raise LLMError(f"LLM request failed: {e}") from e
