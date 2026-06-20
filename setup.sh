#!/usr/bin/env bash
set -e
echo "› Creating virtualenv…"
python3 -m venv .venv
. .venv/bin/activate
echo "› Installing docpilot…"
pip install -q --upgrade pip
pip install -q -e .
if [ ! -f .env ]; then cp .env.example .env; echo "› Created .env  —  add your OPENAI_API_KEY to it"; fi
echo "› Pre-warming the local embedder (first run downloads the model)…"
python -c "from docpilot.config import load_config; from docpilot.embed import get_embedder; get_embedder(load_config()).embed_query('warm')" 2>/dev/null && echo "  embedder ready" || echo "  (warm skipped — run 'make warm' later)"
echo
echo "✓ Docpilot installed. Next:"
echo "   1. Start the engine:   cd anakinscraper-oss && make up        (needs Docker)"
echo "   2. Add OPENAI_API_KEY to .env"
echo "   3. Activate + check:   . .venv/bin/activate && docpilot doctor"
