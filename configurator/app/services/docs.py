"""The Docs tab: the repository's own documents, rendered with heading ids, so links between and within them work on
the page. A link to any other file in the repository goes to GitHub."""

import posixpath
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from markdown_it.token import Token

from app.services.insights import markdown

# In the page's order: the file, and the prefix that keeps its ids apart from the other document's.
DOCUMENTS = {"how-it-works.md": "how", "user-guide.md": "guide"}
GITHUB = "https://github.com/xivind/rapid-selector/blob/main/"


@dataclass(frozen=True)
class Doc:
    title: str
    id: str
    html: str
    sections: list[tuple[str, str]]  # id and text of each second-level heading


def slug(text: str) -> str:
    """The id GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def parse(text: str) -> list[Token]:
    return markdown.parse(text)


def load_docs(docs_dir: Path) -> list[Doc]:
    present = {name: prefix for name, prefix in DOCUMENTS.items() if (docs_dir / name).is_file()}
    return [_render(name, (docs_dir / name).read_text(encoding="utf-8"), present) for name in present]


def _render(name: str, text: str, present: dict[str, str]) -> Doc:
    prefix, title, sections, seen = present[name], name, [], Counter()
    tokens = parse(text)
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            heading = "".join(child.content for child in tokens[i + 1].children)
            base = slug(heading)
            anchor = f"{prefix}-{base}" + (f"-{seen[base]}" if seen[base] else "")
            seen[base] += 1
            token.attrSet("id", anchor)
            if token.tag == "h1":
                title = heading
            elif token.tag == "h2":
                sections.append((anchor, heading))
        for child in token.children or []:
            if child.type == "link_open":
                child.attrSet("href", _href(child.attrGet("href"), name, present))
    return Doc(title, prefix, markdown.renderer.render(tokens, markdown.options, {}), sections)


def _href(link: str, name: str, present: dict[str, str]) -> str:
    if re.match(r"[a-z]+:", link) or link.startswith("images/"):  # images/ is served beside the page
        return link
    path, _, anchor = link.partition("#")
    path = path or name
    if path in present:
        return f"#{present[path]}" + (f"-{anchor}" if anchor else "")
    return GITHUB + posixpath.normpath(f"docs/{path}") + (f"#{anchor}" if anchor else "")
