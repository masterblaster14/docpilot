"""docpilot — a private dev copilot built from any docs site, in your terminal.

Commands:
  docpilot index <url> [<url2> ...]   scrape + embed docs into a local KB
  docpilot ask "question"             grounded, code-aware answer with citations
  docpilot compare "question"         side-by-side across indexed sources
  docpilot sources                    list what's indexed
  docpilot chat                       interactive follow-up session
  docpilot reset [--source NAME]      clear the KB (or one source)
"""
from __future__ import annotations

import urllib.parse as up

import typer
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from . import answer as ans
from . import __version__
from .config import load_config
from .embed import get_embedder
from .indexing import chunk_markdown
from .render import console, info, ok, warn, render_answer, banner, thinking, section
from .scraper import AnakinScraper, ScrapeError
from .store import VectorStore


def _version_cb(value: bool):
    if value:
        banner(__version__)
        raise typer.Exit()


app = typer.Typer(
    add_completion=False,
    help="docpilot — a private dev copilot built from any docs site. Powered by Anakin Scraper.",
    epilog="Quickstart:  docpilot index <url>  ·  docpilot ask \"...\"  ·  docpilot chat",
    no_args_is_help=True,
)


@app.callback()
def _root(
    version: bool = typer.Option(False, "--version", "-V", callback=_version_cb, is_eager=True, help="Show version and exit."),
):
    pass


def _source_name(url: str) -> str:
    host = up.urlparse(url).netloc.replace("www.", "")
    return host.split(".")[0] if host else url


@app.command()
def index(
    urls: list[str] = typer.Argument(..., help="One or more docs base URLs."),
    max_pages: int = typer.Option(40, "--max-pages", "-n", help="Max pages per site."),
    use_browser: bool = typer.Option(None, "--browser/--no-browser", help="Force browser rendering on/off."),
    name: str = typer.Option(None, "--name", help="Override source name (single URL only)."),
):
    """Scrape a docs site, chunk it, and embed it into the local knowledge base."""
    cfg = load_config()
    scraper = AnakinScraper(cfg)
    if not scraper.health():
        warn(f"Anakin scraper not reachable at {cfg.anakin_api_url}. "
             f"Start it with `make up` or set ANAKIN_API_URL.")
        raise typer.Exit(1)

    info("Loading local embedder…")
    embedder = get_embedder(cfg)
    store = VectorStore(cfg.ensure_home())

    for base in urls:
        src = name if (name and len(urls) == 1) else _source_name(base)
        info(f"Discovering pages under [bold]{base}[/] …")
        try:
            page_urls = scraper.discover(base, max_pages)
        except Exception as e:  # noqa: BLE001
            warn(f"discovery failed: {e}")
            continue
        ok(f"Found {len(page_urls)} pages for [bold]{src}[/]")

        all_chunks = []
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"),
                      BarColumn(), TaskProgressColumn(), console=console) as prog:
            task = prog.add_task(f"Scraping {src}", total=len(page_urls))
            for u in page_urls:
                try:
                    page = scraper.scrape(u, use_browser=use_browser)
                    all_chunks.extend(chunk_markdown(page.markdown, u, cfg.chunk_chars))
                except ScrapeError as e:
                    prog.console.print(f"[dim]skip {u}: {e}[/]")
                prog.advance(task)

        if not all_chunks:
            warn(f"no content extracted for {src}")
            continue

        info(f"Embedding {len(all_chunks)} chunks…")
        vectors = embedder.embed_passages([c.embed_text() for c in all_chunks])
        added = store.add(src, all_chunks, vectors)
        ok(f"Indexed [bold]{added}[/] chunks for [bold]{src}[/] (stored locally in {cfg.home})")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Your question."),
    source: str = typer.Option(None, "--source", "-s", help="Restrict to one source."),
    k: int = typer.Option(None, "--k", help="Top-k chunks to retrieve."),
):
    """Ask a grounded, code-aware question across the indexed docs."""
    cfg = load_config()
    if k:
        cfg.top_k = k
    embedder = get_embedder(cfg)
    store = VectorStore(cfg.ensure_home())
    with thinking(f'asking "{question[:50]}"'):
        res = ans.ask(store, embedder, question, cfg, sources=[source] if source else None)
    render_answer(res)


@app.command()
def compare(
    question: str = typer.Argument(..., help="What to compare, e.g. 'webhook verification'."),
    sources: str = typer.Option(None, "--sources", help="Comma-separated sources (default: all)."),
):
    """Compare how multiple indexed docs handle the same topic."""
    cfg = load_config()
    embedder = get_embedder(cfg)
    store = VectorStore(cfg.ensure_home())
    src_list = [s.strip() for s in sources.split(",")] if sources else list(store.sources().keys())
    if len(src_list) < 2:
        warn("Need at least 2 indexed sources to compare. Index another with `docpilot index <url>`.")
        raise typer.Exit(1)
    with thinking(f'comparing across {", ".join(src_list)}'):
        res = ans.compare(store, embedder, question, cfg, src_list)
    render_answer(res)


@app.command()
def sources():
    """List indexed sources and chunk counts."""
    cfg = load_config()
    store = VectorStore(cfg.ensure_home())
    counts = store.sources()
    if not counts:
        warn("Nothing indexed yet. Try `docpilot index https://docs.stripe.com`.")
        return
    for s, n in counts.items():
        console.print(f"  [bold cyan]{s}[/]: {n} chunks")


@app.command()
def chat(source: str = typer.Option(None, "--source", "-s")):
    """Interactive follow-up session (Ctrl-C to exit)."""
    cfg = load_config()
    embedder = get_embedder(cfg)
    store = VectorStore(cfg.ensure_home())
    banner()
    counts = store.sources()
    if counts:
        info("Indexed: " + ", ".join(f"[bold]{s}[/]({n})" for s, n in counts.items()))
    console.print("[dim]ask anything across your indexed docs. Ctrl-C to quit.[/]\n")
    try:
        while True:
            q = console.input("[bold bright_cyan]docpilot ›[/] ")
            if not q.strip():
                continue
            with thinking("retrieving + generating"):
                res = ans.ask(store, embedder, q, cfg, sources=[source] if source else None)
            render_answer(res)
    except (KeyboardInterrupt, EOFError):
        console.print("\n[dim]bye[/]")


@app.command()
def reset(source: str = typer.Option(None, "--source", help="Clear only this source.")):
    """Wipe the local knowledge base (or a single source)."""
    cfg = load_config()
    store = VectorStore(cfg.ensure_home())
    store.clear(source)
    ok(f"cleared {'source ' + source if source else 'all sources'}")


@app.command()
def serve(
    transport: str = typer.Option("stdio", "--transport", "-t", help="MCP transport: 'stdio' (Claude Desktop / Cursor) or 'http'."),
    host: str = typer.Option("127.0.0.1", "--host", help="HTTP host (only used when --transport=http)."),
    port: int = typer.Option(8765, "--port", help="HTTP port (only used when --transport=http)."),
):
    """Run docpilot as an MCP server so AI agents (Claude Desktop, Cursor,
    Windsurf, Zed) can call your indexed docs as a live tool while you code.

    Default transport is stdio — wire this into your client's MCP config:

      {"command": "docpilot", "args": ["serve"]}
    """
    from .mcp_server import run_stdio, run_http
    if transport == "http":
        # http mode is verbose; show banner + status
        banner(__version__)
        info(f"MCP server listening on http://{host}:{port}")
        info("Tools exposed: ask_docs, compare_docs, list_indexed_docs")
        run_http(host, port)
    else:
        # stdio MUST stay silent — any stdout output corrupts the protocol
        run_stdio()


@app.command()
def doctor():
    """Check that the scraper, embedder, LLM, and storage are all ready."""
    cfg = load_config()
    banner()
    section("environment check")

    # 1. Anakin scraper
    if AnakinScraper(cfg).health():
        ok(f"Anakin scraper reachable at {cfg.anakin_api_url}")
    else:
        warn(f"Anakin scraper NOT reachable at {cfg.anakin_api_url}\n"
             f"      → in anakinscraper-oss run `make up`, or set ANAKIN_API_URL")

    # 2. Embedder
    try:
        emb = get_embedder(cfg)
        emb.embed_query("ping")
        ok(f"Embedder '{cfg.embedder}' loaded (dim={emb.dim})")
    except Exception as e:  # noqa: BLE001
        warn(f"Embedder '{cfg.embedder}' failed: {e}\n"
             f"      → `pip install fastembed`, or set DOCPILOT_EMBEDDER=openai")

    # 3. LLM (only the answer step needs this; indexing does not)
    if cfg.llm_provider == "anthropic":
        key_ok = bool(cfg.anthropic_api_key)
    else:
        key_ok = bool(cfg.openai_api_key) or "localhost" in cfg.openai_base_url or "127.0.0.1" in cfg.openai_base_url
    if key_ok:
        ok(f"LLM provider '{cfg.llm_provider}' configured (model {cfg.llm_model})")
    else:
        warn(f"LLM provider '{cfg.llm_provider}' has no key set\n"
             f"      → add a key to .env. (Indexing works without it; answers need it.)")

    # 3b. Local LLM server reachability (Ollama etc.)
    if cfg.llm_provider != "anthropic" and ("localhost" in cfg.openai_base_url or "127.0.0.1" in cfg.openai_base_url):
        try:
            import requests as _rq
            r = _rq.get(cfg.openai_base_url.rstrip("/") + "/models", timeout=3)
            if r.ok:
                ok(f"Local LLM server reachable at {cfg.openai_base_url}")
            else:
                warn(f"Local LLM server at {cfg.openai_base_url} returned {r.status_code}")
        except Exception:  # noqa: BLE001
            warn(f"Local LLM server NOT reachable at {cfg.openai_base_url}\n"
                 f"      → start it: `ollama serve`  •  pull the model: `ollama pull {cfg.llm_model}`")

    # 4. Storage
    counts = VectorStore(cfg.ensure_home()).sources()
    if counts:
        info(f"Indexed: {counts}")
    else:
        info("No docs indexed yet — run `docpilot index <url>`")
    console.print(f"\n[dim]Knowledge base: {cfg.home}[/]")


if __name__ == "__main__":
    app()
