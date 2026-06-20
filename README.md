# docpilot 🛰️

**A private dev copilot built from any docs site — in your terminal.**

Built for Anakin Blitz 2026 by [@masterblaster14](https://github.com/masterblaster14).

---

## What it does

Scrape any documentation site → embed it locally → ask grounded, cited, code-aware questions. Runs fully offline.

```bash
docpilot index https://razorpay.com/docs/webhooks
docpilot ask "how do I verify a webhook signature in Node?"
```

You get the explanation, the actual code from the docs, and the exact page it cited.

## Why it's different

- **Refuses when it doesn't know** — instead of hallucinating, it says "not in these docs" and suggests what is covered.
- **Multi-doc compare** — `docpilot compare "Razorpay vs Cashfree webhook security"` for side-by-side, grounded answers.
- **Speaks MCP** — run `docpilot serve` and your indexed docs become live tools inside Claude Desktop, Cursor, and Windsurf.
- **100% local** — no API keys, no cloud, your docs stay on your machine.

## Install

```bash
pipx install git+https://github.com/masterblaster14/docpilot
docpilot doctor
```

You'll also need:
- [Ollama](https://ollama.com) → `ollama pull qwen2.5-coder:3b`
- [Anakin scraper](https://github.com/Anakin-Inc/anakin) → `git clone && make up`

Run `docpilot doctor` to verify everything's hooked up.

## Commands

| | |
|---|---|
| `docpilot index <url>` | Scrape + embed a docs site |
| `docpilot ask "..."` | Grounded, cited answer |
| `docpilot compare "..."` | Side-by-side across sources |
| `docpilot chat` | Interactive mode |
| `docpilot serve` | Run as an MCP server |
| `docpilot sources` | What's indexed |
| `docpilot doctor` | Environment check |

## Built with

[Anakin Universal Scraper](https://anakin.io) · [fastembed](https://github.com/qdrant/fastembed) · [Ollama](https://ollama.com) · [MCP](https://modelcontextprotocol.io) · Typer · Rich

## License

MIT.