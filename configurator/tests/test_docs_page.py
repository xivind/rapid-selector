import re

import pytest

PASSWORD = "test-password-not-real"


@pytest.fixture
def docs_dir(settings):
    (settings.docs_dir / "images").mkdir(parents=True)
    (settings.docs_dir / "how-it-works.md").write_text("# How it works\n\n![A drawing](images/a.svg)\n\n## Key ideas\n")
    (settings.docs_dir / "user-guide.md").write_text("# User guide\n\n## Top up the balance\n")
    (settings.docs_dir / "provider-facts.md").write_text("# Facts\n")
    (settings.docs_dir / "images" / "a.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    return settings.docs_dir


@pytest.fixture
def ui(client):
    client.post("/login", data={"password": PASSWORD})
    return client


def test_both_documents_and_a_contents_list(ui, docs_dir):
    r = ui.get("/docs")
    assert r.status_code == 200 and 'aria-current="page"' in r.text and ">Docs</a>" in r.text
    contents = r.text.split('aria-label="Contents"')[1].split("</nav>")[0]
    links = re.findall(r'href="#([^"]+)"[^>]*>([^<]+)<', contents)
    assert links == [("how", "How it works"), ("how-key-ideas", "Key ideas"),
                     ("guide", "User guide"), ("guide-top-up-the-balance", "Top up the balance")]
    for anchor, _ in links:
        assert r.text.count(f'id="{anchor}"') == 1
    assert '<img src="images/a.svg" alt="A drawing"' in r.text


def test_the_documents_are_not_mounted(ui):
    r = ui.get("/docs")
    assert r.status_code == 200 and "The documents aren't mounted" in r.text
    assert 'aria-label="Contents"' not in r.text


def test_a_drawing(ui, docs_dir):
    r = ui.get("/images/a.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and "<svg" in r.text


@pytest.mark.parametrize("name", ["missing.svg", "%2e%2e", "%2e%2e%2fprovider-facts.md", ""])
def test_no_such_drawing(ui, docs_dir, name):
    assert ui.get(f"/images/{name}").status_code == 404


def test_needs_a_session(client, docs_dir):
    for path in ("/docs", "/images/a.svg"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"


def test_fastapis_own_docs_are_off(ui):
    assert ui.get("/openapi.json").status_code == 404
