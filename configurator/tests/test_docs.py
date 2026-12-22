import pytest

from app.services.docs import load_docs, slug

GITHUB = "https://github.com/xivind/rapid-selector/blob/main/"


@pytest.fixture
def docs(tmp_path):
    """Writes the two documents and gives them back rendered: (how it works, user guide)."""
    def write(how="# How\n", guide="# User guide\n"):
        (tmp_path / "how-it-works.md").write_text(how)
        (tmp_path / "user-guide.md").write_text(guide)
        return load_docs(tmp_path)
    return write


@pytest.mark.parametrize("text, expected", [
    ("Restart the gateway after a change", "restart-the-gateway-after-a-change"),
    ("Add a model@host name", "add-a-modelhost-name"),
    ("Change a model's max tokens or reasoning effort", "change-a-models-max-tokens-or-reasoning-effort"),
    ("Stopping all spending (manual kill switch)", "stopping-all-spending-manual-kill-switch"),
    ("A - b_c", "a---b_c"),
])
def test_slug_is_githubs(text, expected):
    assert slug(text) == expected


def test_title_and_sections(docs):
    how, guide = docs("# How it works\n\n## The parts\n\n### Not listed\n\n## Use `code` here\n")
    assert (how.title, how.id) == ("How it works", "how")
    assert how.sections == [("how-the-parts", "The parts"), ("how-use-code-here", "Use code here")]
    assert '<h2 id="how-the-parts">' in how.html and '<h3 id="how-not-listed">' in how.html
    assert guide.title == "User guide"


def test_a_repeated_heading_gets_its_own_id(docs):
    how, _ = docs("# How\n\n## Same\n\n## Same\n")
    assert [i for i, _ in how.sections] == ["how-same", "how-same-1"]


def test_the_same_heading_in_both_documents(docs):
    how, guide = docs("# How\n\n[a](#cost)\n\n## Cost\n", "# User guide\n\n[a](#cost)\n\n## Cost\n")
    assert 'href="#how-cost"' in how.html and 'id="how-cost"' in how.html
    assert 'href="#guide-cost"' in guide.html and 'id="guide-cost"' in guide.html


@pytest.mark.parametrize("link, href", [
    ("user-guide.md#top-up", "#guide-top-up"),
    ("user-guide.md", "#guide"),
    ("../README.md#backups", GITHUB + "README.md#backups"),
    ("onboarding.md", GITHUB + "docs/onboarding.md"),
    ("test-procedures/configurator-first-setup.md", GITHUB + "docs/test-procedures/configurator-first-setup.md"),
    ("images/a.svg", "images/a.svg"),
    ("https://openrouter.ai/", "https://openrouter.ai/"),
])
def test_links(docs, link, href):
    how, _ = docs(f"# How\n\n[a]({link})\n")
    assert f'href="{href}"' in how.html


def test_image_keeps_its_path_and_text(docs):
    how, _ = docs("# How\n\n![A drawing](images/a.svg)\n")
    assert '<img src="images/a.svg" alt="A drawing"' in how.html


def test_html_is_escaped(docs):
    how, _ = docs("# How\n\n<script>alert(1)</script>\n")
    assert "<script>" not in how.html and "&lt;script&gt;" in how.html


def test_a_missing_document_is_left_out(tmp_path):
    assert load_docs(tmp_path) == []
    (tmp_path / "user-guide.md").write_text("# User guide\n")
    assert [d.title for d in load_docs(tmp_path)] == ["User guide"]


def test_a_link_to_a_missing_document_goes_to_github(tmp_path):
    (tmp_path / "how-it-works.md").write_text("# How\n\n[a](user-guide.md#cost)\n")
    assert f'href="{GITHUB}docs/user-guide.md#cost"' in load_docs(tmp_path)[0].html


def test_a_document_without_a_title(tmp_path):
    (tmp_path / "user-guide.md").write_text("Only text.\n")
    doc = load_docs(tmp_path)[0]
    assert (doc.title, doc.id, doc.sections) == ("user-guide.md", "guide", [])
    assert "<p>Only text.</p>" in doc.html
