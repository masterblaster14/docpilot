# Docpilot — Setup (VS Code)

A private dev copilot built from any docs site, in your terminal.
Stack: **Anakin scraper** (engine) + **fastembed** (local search) + **Ollama** (local LLM).
**No API keys. Fully offline after setup.**

---

## Before you start — install these once

1. **Docker Desktop** — https://docs.docker.com/get-docker/  (open it; the whale icon must be steady)
2. **Python 3.10+** — `python3 --version`
3. **Git** — `git --version`
4. **Ollama** — https://ollama.com/download

That's it. No accounts, no API keys.

---

## Step 1 — Open your workspace in VS Code

```bash
mkdir ~/anakin-blitz && cd ~/anakin-blitz
code .
```

In VS Code: **Terminal → New Terminal**. Run everything below in that terminal.

---

## Step 2 — Unzip docpilot here

Drag `docpilot.zip` into the VS Code file tree, then in the terminal:

```bash
unzip docpilot.zip
```

You should now see a `docpilot/` folder in the sidebar.

---

## Step 3 — Start the Anakin scraper engine

```bash
git clone https://github.com/Anakin-Inc/anakinscraper-oss.git
cd anakinscraper-oss
make up
```

This boots three Docker containers (scraper + browser + postgres). Wait until it stops printing logs. **Leave this terminal tab open.**

Verify in a second terminal tab:

```bash
curl http://localhost:8080/health
```

You should see `ok` or similar.

---

## Step 4 — Start Ollama and pull the model

In a **new** VS Code terminal tab:

```bash
ollama pull qwen2.5-coder:7b
```

Ollama auto-runs on `http://localhost:11434`. Confirm:

```bash
ollama list
```

You should see `qwen2.5-coder:7b` listed.

> Tight on RAM (<16GB)? Use `ollama pull qwen2.5-coder:3b` and later edit `.env`:
> `DOCPILOT_LLM_MODEL=qwen2.5-coder:3b`

---

## Step 5 — Install docpilot

Open a **new** terminal tab. From `~/anakin-blitz`:

```bash
cd docpilot
bash setup.sh
```

This creates a virtualenv, installs the package, copies `.env.example` to `.env`, and warms the local embedder (first run downloads ~50MB). `.env` is already configured for Ollama — no editing needed.

Activate the venv (do this in every new terminal tab where you run docpilot):

```bash
. .venv/bin/activate
```

---

## Step 6 — Verify everything is green

```bash
docpilot doctor
```

You want **all green ticks**:
- ✓ Anakin scraper reachable
- ✓ Embedder loaded
- ✓ LLM provider configured
- ✓ Local LLM server reachable

Any ✗? Match it to the table at the bottom.

---

## Step 7 — Index the demo docs

```bash
docpilot index https://docs.stripe.com/webhooks https://razorpay.com/docs/webhooks --max-pages 25
```

You'll see a progress bar as it scrapes and embeds. Stored locally under `~/.docpilot/`.

---

## Step 8 — Use it

```bash
docpilot ask "how do I handle failed webhook retries?"
docpilot ask "Node.js code to verify a webhook signature"
docpilot compare "webhook signature verification: Stripe vs Razorpay"
docpilot sources
```

Or run the scripted live demo (pauses between each step — perfect for stage):

```bash
make demo
```

---

## Daily workflow recap

You need **3 things running** for docpilot to work:

| Terminal tab | Command | Notes |
|---|---|---|
| 1 | `make up` in `anakinscraper-oss/` | The scraper. Leave open. |
| 2 | Ollama runs in background after install | Check with `ollama list` |
| 3 | `cd docpilot && . .venv/bin/activate` | Run docpilot commands here |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `docpilot doctor`: scraper NOT reachable | Go to terminal tab 1; is `make up` still running? Restart: `make down && make up` |
| `docpilot doctor`: Local LLM NOT reachable | Run `ollama serve` in a new tab. Confirm `ollama list` shows the model |
| Pages come back thin / empty | Site is JS-heavy: `docpilot index <url> --browser` |
| Answer says "not in these docs" but it should be there | Index more pages: `--max-pages 60` |
| Answer looks cut off | Smaller context: `DOCPILOT_TOP_K=3` in `.env`, or Modelfile `PARAMETER num_ctx 8192` |
| `docpilot: command not found` | You forgot `. .venv/bin/activate` in this terminal tab |
| Want to start fresh | `docpilot reset` (or `make clean`) |

## Sanity test (works without scraper/Ollama)
```bash
python smoke_test.py
```
Verifies chunking, embedding, retrieval, grounding, and compare — all offline.
