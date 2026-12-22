"""Every relative link in the README files and docs/ leads somewhere, on GitHub and in the Docs tab."""

import re

import pytest

from app.services.docs import load_docs, parse, slug
from tests.conftest import REPO

FILES = sorted(p for pattern in ("README.md", "*/README.md", "docs/**/*.md") for p in REPO.glob(pattern)
               if "superpowers" not in p.parts)


def anchors(path):
    """The heading ids GitHub gives a file."""
    seen, ids = {}, set()
    tokens = parse(path.read_text(encoding="utf-8"))
    for token, inline in zip(tokens, tokens[1:]):
        if token.type == "heading_open":
            base = slug("".join(c.content for c in inline.children))
            ids.add(f"{base}-{seen[base]}" if base in seen else base)
            seen[base] = seen.get(base, 0) + 1
    return ids


def targets(path):
    for token in parse(path.read_text(encoding="utf-8")):
        for child in token.children or []:
            link = child.attrGet("href") or child.attrGet("src")
            if link and not re.match(r"[a-z]+:", link):
                yield link


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(REPO)))
def test_relative_links(path):
    broken = []
    for link in targets(path):
        name, _, anchor = link.partition("#")
        target = (path.parent / name).resolve() if name else path
        if not target.exists() or (anchor and anchor not in anchors(target)):
            broken.append(link)
    assert broken == []


def test_links_within_the_docs_tab_have_a_target():
    docs = load_docs(REPO / "docs")
    html = "".join(d.html for d in docs)
    ids = [d.id for d in docs] + re.findall(r'id="([^"]+)"', html)
    assert ids and len(ids) == len(set(ids))
    assert set(re.findall(r'href="#([^"]+)"', html)) <= set(ids)
