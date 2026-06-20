"""Pretty terminal output. Banner + answers render with syntax-highlighted code,
a sources block with deep links + similarity, an honest confidence tag, and a
clear visual separation between grounded answers and refusals.
"""
from __future__ import annotations

from contextlib import contextmanager

from rich.align import Align
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.spinner import Spinner
from rich.text import Text

from .answer import AnswerResult

console = Console()

ACCENT_GRADIENT = ["bright_cyan", "cyan", "blue", "magenta", "bright_magenta", "magenta"]
ACCENT = "bright_cyan"

_CONF_COLOR = {"High": "green", "Medium": "yellow", "Low": "red"}


def banner(version: str = "0.1.0") -> None:
    try:
        from pyfiglet import Figlet
        art = Figlet(font="slant").renderText("docpilot").rstrip("\n")
        t = Text()
        for i, line in enumerate(art.split("\n")):
            t.append(line + "\n", style=ACCENT_GRADIENT[i % len(ACCENT_GRADIENT)])
        console.print(t, end="")
    except Exception:
        console.print(Text("docpilot", style=f"bold {ACCENT}"))
    console.print(Align.center(Text("a private dev copilot from any docs site", style="italic dim")))
    console.print(Align.center(Text(f"powered by Anakin Scraper  ·  fully offline  ·  v{version}", style="dim")))
    console.print()


@contextmanager
def thinking(label: str = "thinking"):
    sp = Spinner("dots", text=Text(f"  {label}…", style=ACCENT))
    with Live(sp, console=console, refresh_per_second=12, transient=True):
        yield


def render_answer(res: AnswerResult) -> None:
    if not res.grounded:
        console.print(Panel(
            Text(res.answer, style="red"),
            title="[bold red]✗ Not found in these docs[/]",
            subtitle=f"[dim]best match {res.top_score:.2f}[/]",
            border_style="red", padding=(0, 1),
        ))
        if res.suggestion:
            console.print(Panel(
                Markdown(res.suggestion),
                title="[bold yellow]→ But the docs do cover…[/]",
                subtitle="[dim]suggested next from indexed pages — not an answer to your question[/]",
                border_style="yellow", padding=(0, 1),
            ))
        if res.related:
            _render_sources_list(res.related, label="Closest indexed topics")
        elif res.sources:
            _render_sources_list(res.sources, label="Closest pages")
        return

    title = "⇄ Compare" if res.is_compare else "✓ Answer"
    console.print(Panel(
        Markdown(res.answer),
        title=f"[bold {ACCENT}]{title}[/]",
        border_style=ACCENT, padding=(0, 1),
    ))
    _render_sources_list(res.sources, label="Sources")
    color = _CONF_COLOR.get(res.confidence, "white")
    console.print(
        Text(f"  Confidence: {res.confidence}", style=f"bold {color}")
        + Text(f"   top similarity {res.top_score:.2f}", style="dim")
    )
    console.print()


def _render_sources(res: AnswerResult, label: str = "Sources") -> None:
    _render_sources_list(res.sources, label)


def _render_sources_list(sources_list, label: str = "Sources") -> None:
    seen = set()
    lines = []
    for s in sources_list:
        key = (s.url, s.heading_path)
        if key in seen:
            continue
        seen.add(key)
        crumb = f" — {s.heading_path}" if s.heading_path else ""
        lines.append(
            f"  [dim]{s.score:.2f}[/]  [bold]{s.source}[/]{crumb}\n"
            f"        [blue underline]{s.url}[/]"
        )
    if lines:
        console.print(Panel(
            "\n".join(lines),
            title=f"[bold]{label}[/]",
            border_style="grey50", padding=(0, 1),
        ))


def info(msg: str) -> None:
    console.print(f"[{ACCENT}]›[/] {msg}")


def warn(msg: str) -> None:
    console.print(f"[yellow]![/] {msg}")


def ok(msg: str) -> None:
    console.print(f"[green]✓[/] {msg}")


def section(title: str) -> None:
    console.print(Rule(f"[bold {ACCENT}]{title}[/]", style=ACCENT))
