"""The Insights tab: this home's model findings (config/model-findings.md, editable) and the public provider facts
(read-only). Markdown is rendered with HTML in it turned off, so a file can't put a script on the page."""

from pathlib import Path

from markdown_it import MarkdownIt

from app.errors import Problem, Refused
from app.services.gatewayfile import write_atomic

FINDINGS = "model-findings.md"
EXAMPLE = "model-findings.example.md"
markdown = MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")


def render_markdown(text: str) -> str:
    return markdown.render(text)


def has_findings(config_dir: Path) -> bool:
    return (config_dir / FINDINGS).exists()


def read_findings(config_dir: Path) -> str:
    """This home's findings, or the example's text until they are first saved (the page says so)."""
    for name in (FINDINGS, EXAMPLE):
        path = config_dir / name
        if path.exists():
            return path.read_text(encoding="utf-8")
    return ""


def write_findings(config_dir: Path, text: str) -> None:
    try:
        write_atomic(config_dir / FINDINGS, text.replace("\r\n", "\n"))
    except OSError as e:
        raise Refused([Problem("text", f"Cannot write config/{FINDINGS} ({e.strerror}).")]) from e


def read_facts(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""
