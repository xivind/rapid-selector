import json

import pytest

from app.services.insights import read_facts, read_findings, render_markdown, write_findings

PASSWORD = "test-password-not-real"


@pytest.fixture
def ui(client):
    client.post("/login", data={"password": PASSWORD})
    return client


def test_markdown_escapes_html():
    html = render_markdown("# Title\n\n<script>alert(1)</script>\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<h1>Title</h1>" in html and "<table>" in html


def test_findings_from_the_example_until_saved(settings):
    example = (settings.config_dir / "model-findings.example.md")
    example.write_text("# Model findings\n\nThe example.\n")
    assert read_findings(settings.config_dir) == "# Model findings\n\nThe example.\n"
    write_findings(settings.config_dir, "# Mine\r\n\r\nSeen.\r\n")
    assert (settings.config_dir / "model-findings.md").read_text() == "# Mine\n\nSeen.\n"
    assert read_findings(settings.config_dir) == "# Mine\n\nSeen.\n"
    assert not list(settings.config_dir.glob("*.tmp"))


def test_no_findings_at_all(settings):
    assert read_findings(settings.config_dir) == ""


def test_facts(tmp_path):
    assert read_facts(tmp_path / "missing.md") == ""
    (tmp_path / "facts.md").write_text("# Facts\n")
    assert read_facts(tmp_path / "facts.md") == "# Facts\n"


def test_insights_page(ui, settings):
    (settings.config_dir / "model-findings.example.md").write_text("# Model findings\n\nThe example.\n")
    r = ui.get("/insights")
    assert r.status_code == 200 and 'aria-current="page"' in r.text and ">Insights</a>" in r.text
    findings = r.text.split('aria-label="Model findings"')[1].split("</section>")[0]
    assert "No findings yet; Edit starts from the example." in findings and "<p>The example.</p>" in findings
    assert 'hx-get="/fragments/insights/findings/edit"' in findings
    facts = r.text.split('aria-label="Provider facts"')[1].split("</section>")[0]
    assert "Edit" not in facts and "Read-only" in facts and "edit it in the repository" in facts


def test_edit_and_save_findings(ui, settings):
    (settings.config_dir / "model-findings.example.md").write_text("# Model findings\n")
    r = ui.get("/fragments/insights/findings/edit")
    assert "<textarea" in r.text and "# Model findings" in r.text and ">Save</button>" in r.text
    r = ui.post("/fragments/insights/findings", data={"text": "# Mine\n\n<b>bold</b>\n"})
    assert "<h1>Mine</h1>" in r.text and "&lt;b&gt;" in r.text and "No findings yet" not in r.text
    assert json.loads(r.headers["HX-Trigger"])["toast"]["message"] == "Findings saved."
    assert (settings.config_dir / "model-findings.md").read_text() == "# Mine\n\n<b>bold</b>\n"
    r = ui.get("/fragments/insights/findings")
    assert "<h1>Mine</h1>" in r.text and "<textarea" not in r.text


def test_save_findings_not_writable(ui, settings):
    settings.config_dir.chmod(0o500)
    try:
        r = ui.post("/fragments/insights/findings", data={"text": "# Mine, unsaved\n"})
    finally:
        settings.config_dir.chmod(0o700)
    assert r.status_code == 200 and "<textarea" in r.text and "# Mine, unsaved" in r.text
    assert json.loads(r.headers["HX-Trigger"])["toast"] == {
        "message": "Cannot write config/model-findings.md (Permission denied).", "kind": "error"}


def test_docs_placeholder(ui):
    r = ui.get("/docs")
    assert r.status_code == 200 and "Documentation comes here." in r.text and 'aria-current="page"' in r.text
    assert ui.get("/openapi.json").status_code == 404


def test_insights_needs_a_session(client):
    assert client.get("/insights", follow_redirects=False).status_code == 303
