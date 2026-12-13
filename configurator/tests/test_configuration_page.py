import json
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

import pytest

from app.money import usd
from app.services.snapshot import ClientSpec, load_snapshot, save_snapshot
from app.storage.models import CheckRun, State
from tests.conftest import FIXED_NOW

PASSWORD = "test-password-not-real"
ALL = ["vmodel-simple-agent", "vmodel-advanced-agent", "vmodel-simple-chat", "vmodel-advanced-chat", "vmodel-coding",
       "gpt-oss-120b@coreweave", "kimi-k3@deepinfra"]


class Page(HTMLParser):
    """Sections in order, grid cells and buttons, from the rendered page."""

    def __init__(self, html):
        super().__init__()
        self.sections, self.cells, self.texts = [], {}, []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and a.get("aria-label"):
            self.sections.append(a["aria-label"])
        if a.get("data-cell"):
            row, col = a["data-cell"].split("|")
            self.cells[(row, col)] = a.get("data-on") == "1"

    def handle_data(self, data):
        if data.strip():
            self.texts.append(data.strip())


@pytest.fixture
def page(client):
    client.post("/login", data={"password": PASSWORD})

    def get():
        html = client.get("/").text
        return html, Page(html)

    return get


def status_run(**data):
    base = {"not_set_up": False, "balance_usd": "34.81", "unreachable": [], "unreadable": [], "warnings": [],
            "kinds": [], "unknown_keys": [], "restart_needed": False, "management_key_days_left": 71,
            "management_key_expires": "2027-02-14", "running": {"version": "1.110.4"},
            "key": {"name": "rapidselector-gateway", "disabled": False, "limit_usd": "10", "remaining_usd": "8",
                    "usage_month_usd": "2", "limit_reset": "monthly", "expires_at": None}}
    return CheckRun.create(check="status", ran_at=FIXED_NOW - timedelta(minutes=4), ok=True, data=base | data)


def test_sections_in_order(page):
    State.put("applied_once", True)
    _, p = page()
    assert p.sections == ["Keys and checks", "Warnings", "Clients and models", "Models", "Budgets", "Settings",
                          "Rules"]


def test_not_applied_yet_banner_first(page):
    html, p = page()
    assert p.sections[0] == "Not applied yet"
    assert "Not applied yet: review the configuration, then Apply" in html and 'hx-post="/fragments/apply"' in html


def test_restart_and_gateway_banners(page):
    State.put("applied_once", True)
    status_run(restart_needed=True, unreachable=["gateway"])
    html, p = page()
    assert p.sections[:2] == ["Restart needed", "Gateway unreachable"]
    assert 'data-copy="./rapidselector.sh restart gateway"' in html


def test_the_restart_banner_says_saves_are_applied_and_how_it_goes_away(page):
    # On the host: a save after the first Apply left no Apply button, and the banner stayed until Run now.
    State.put("applied_once", True)
    status_run(restart_needed=True)
    html, _ = page()
    assert "Saves are applied at once, but the gateway reads its file only when it starts." in html
    assert "then <strong>Run now</strong> on the Status check tile." in html


def test_restart_shows_once_as_the_banner(page):
    State.put("applied_once", True)
    status_run(restart_needed=True, warnings=["Restart needed: the gateway runs an older configuration."],
               kinds=["due"])
    html, p = page()
    assert p.sections[0] == "Restart needed"
    assert "Gateway restart needed" not in html and "No warnings" in html
    assert html.count('data-copy="./rapidselector.sh restart gateway"') == 1


def test_grid(page, seeded_with_opencode):
    html, p = page()
    vmodels = [n for n in ALL if n.startswith("vmodel-")]
    assert list(dict.fromkeys(c for _, c in p.cells)) == ["open-webui", "opencode"]
    assert {r for r, _ in p.cells} == set(vmodels)
    for name in vmodels:
        assert p.cells[(name, "open-webui")] is (name in ("vmodel-simple-chat", "vmodel-advanced-chat"))
        assert p.cells[(name, "opencode")] is (name == "vmodel-coding")
    for text in ("Clients", "Virtual models available to production keys", "All clients"):
        assert text in p.texts
    assert "Production keys call one or more virtual models only; experiments keys call every model." in html
    assert "Who can call what" not in html


@pytest.fixture
def seeded_with_opencode(client):
    s = load_snapshot()
    oc = ClientSpec(name="opencode", team="production", budget=usd(2), rpm=30, tpm=1_000_000,
                    models=frozenset({"vmodel-coding"}), builtin=False, key_hash="ab" * 32)
    save_snapshot(s.replace(clients=s.clients[:1] + (oc,) + s.clients[1:]))


def test_clients_built_in_and_delete(page, seeded_with_opencode):
    html, p = page()
    assert html.count(">Built in</span>") == 2
    assert html.count(">Delete</button>") == 1 and 'hx-get="/fragments/clients/opencode/delete"' in html
    assert "30 requests · 1M tokens" in html and "none: a person types" in html
    assert ">Open WebUI<" in html and 'class="mono">key-open-webui<' in html


def test_no_warnings(page):
    State.put("applied_once", True)
    html, _ = page()
    assert "No warnings" in html and "Every rule passes, prices match the live list" in html


def test_drift_warning_shows_update_price(page):
    State.put("applied_once", True)
    CheckRun.create(check="prices", ran_at=FIXED_NOW, ok=False, data={"rows": [
        {"name": "kimi-k3@deepinfra", "endpoint": "deepinfra/mxfp4",
         "verdict": "price is now 0.000003 / 0.00001425 per token, configured 0.00000285 / 0.00001425"}]})
    html, _ = page()
    assert "1 warning<" in html and "Price changed on a host" in html
    assert 'hx-post="/fragments/models/kimi-k3@deepinfra/update-price"' in html and ">Update price</button>" in html


def test_tiles_not_set_up_without_a_management_key(page):
    status_run(not_set_up=True, key=None, balance_usd=None, management_key_days_left=None,
               management_key_expires=None)
    html, _ = page()
    tiles = html.split('aria-label="Keys and checks"')[1].split("</section>")[0]
    assert tiles.count("Not set up") == 2


def test_tiles_with_figures(page):
    status_run()
    html, _ = page()
    tiles = html.split('aria-label="Keys and checks"')[1].split("</section>")[0]
    assert ">Enabled<" in tiles and ">No expiry<" in tiles and "Monthly limit $10, resets on the 1st." in tiles
    assert ">71<" in tiles and "Expires 14 Feb 2027" in tiles
    assert ">4 min<" in tiles and 'hx-post="/fragments/checks/status/run"' in tiles


def test_tile_not_available_for_an_unreadable_figure(page):
    status_run(key=None, unreadable=[{"figure": "inference key", "detail": "403"}])
    html, _ = page()
    assert "Not available" in html.split('aria-label="Keys and checks"')[1].split("</section>")[0]


def test_models_rows(page):
    html, _ = page()
    models = html.split('aria-label="Models"')[1].split("</section>")[0]
    assert ">kimi-k3@deepinfra<" in models and "effort: high" in models
    assert '<span class="mono" style="text-align: right">2.85</span>' in models
    assert '<span class="mono" style="text-align: right">–</span>' in models  # llama has no cache price
    assert models.count(">Change model</a>") == 5 and models.count(">Remove</a>") == 2
    assert models.count(">Edit</a>") == 7 and models.count(">Test</a>") == 7
    assert "Add model</button>" in models and "Test all virtual models</button>" in models


def test_budgets_given_out(page, seeded_with_opencode):
    html, _ = page()
    budgets = html.split('aria-label="Budgets"')[1].split("</section>")[0]
    assert "Limits only, not spending" in budgets
    assert re.search(r">\$8</span><span[^>]*> of \$10 given out", budgets)
    assert "Open WebUI $2, opencode $2." in budgets and "system-tests $1." in budgets


def test_settings(page):
    html, _ = page()
    settings = html.split('aria-label="Settings"')[1].split("</section>")[0]
    assert settings.count('color: var(--ok); font-weight: 500">') == 2
    assert ">90 days<" in settings and 'role="switch"' in settings and 'aria-checked="false"' in settings


def test_rules_in_the_spec_order(page):
    html, _ = page()
    rules = html.split('aria-label="Rules"')[1].split("</section>")[0]
    titles = re.findall(r'<div style="font-weight: 600">([^<]+)</div>', rules)
    assert titles == ["One provider", "Named models only", "Pinned, no retention", "Allowed hosts only",
                      "Correct prices", "Cache prices", "Output limit", "Global fits the key’s limit",
                      "Teams fit the global budget", "Keys fit their team", "Production calls virtual models",
                      "Monthly reset", "No prompts stored"]


def test_metrics_switch(client, page):
    page()
    r = client.post("/fragments/settings/metrics", headers={"HX-Request": "true"})
    assert r.status_code == 200 and 'aria-checked="true"' in r.text and load_snapshot().metrics_enabled
    client.post("/fragments/settings/metrics")
    assert not load_snapshot().metrics_enabled


def test_metrics_switch_says_what_it_did(client, page):
    page()
    on = client.post("/fragments/settings/metrics", headers={"HX-Request": "true"})
    assert json.loads(on.headers["HX-Trigger"]) == {
        "toast": {"message": "Metrics endpoint on: /metrics answers.", "kind": "success"}}
    off = client.post("/fragments/settings/metrics", headers={"HX-Request": "true"})
    assert json.loads(off.headers["HX-Trigger"]) == {
        "toast": {"message": "Metrics endpoint off: /metrics answers 404.", "kind": "success"}}


def test_section_fragments(client, page):
    page()
    for part in ("tiles", "warnings", "grid", "models", "budgets", "settings"):
        r = client.get(f"/fragments/section/{part}")
        assert r.status_code == 200 and "<section" in r.text and "<html" not in r.text


@pytest.mark.parametrize("text, action, title", [
    ("balance $1.20 is below $2.00: OpenRouter adds a fee", None, "Low balance"),
    ("the inference key rapidselector-gateway is disabled: every model call fails", None, "Inference key disabled"),
    ("team production is 85% spent ($5.10 of $6.00)", None, "Budget nearly spent"),
    ("the inference key's limit resets never, not monthly like the gateway's budgets", None, "Key limit not monthly"),
    ("team production resets on 2027-01-02, OpenRouter's key limit on 2027-01-01", None,
     "Budget resets not aligned"),
    ("the management key expired on 2026-12-01: make a new one", None, "Management key expiring"),
    ("the management key expires in 9 days (2026-12-15): make a new one", None, "Management key expiring"),
    ("The management key cannot read the balance: 403", None, "A figure could not be read"),
    ("no key named rapidselector-gateway in OpenRouter's key list", None, "Inference key not found"),
    ("2 keys named rapidselector-gateway in OpenRouter's key list: give it a name of its own", None,
     "Inference key name not unique"),
    ("The global budget could not be checked against the inference key's limit: 403", None,
     "Global budget and the key's limit"),
    ("The global budget is above the inference key's limit of $10.", None, "Global budget and the key's limit"),
    ("Restart needed: the gateway runs an older configuration.", "copy-restart", "Gateway restart needed"),
    ("Unknown key old in LiteLLM.", "delete-key:abcd", "Unknown key in the gateway"),
    ("Not fully applied: key-x not applied: gateway unreachable", "apply-again", "Not fully applied"),
    ("The status check could not reach the gateway at 2026-12-06 19:00 UTC.", None, "A check could not run"),
    ("kimi-k3@deepinfra (deepinfra/mxfp4): price is now 0.000003 / 0.00001425 per token", "update-price:kimi-k3@deepinfra",
     "Price changed on a host"),
    ("kimi-k3@deepinfra (deepinfra/mxfp4): endpoint no longer on the live list", None,
     "Name no longer matches the live list"),
    ("Reconciliation: 2 lines differ between the gateway and OpenRouter", None, "Spend differs from OpenRouter's"),
    ("vmodel-simple-chat is dearer than vmodel-advanced-chat: Open WebUI's titles no longer use the cheaper model.",
     None, "Open WebUI's title model"),
    ("something new", None, "Warning"),
])
def test_warning_titles(text, action, title):
    from app.services.checks import Warning
    from app.web.view import warning_title

    assert warning_title(Warning("due", text, action)) == title


def test_limits_and_budget_texts():
    from app.web.view import limits_text, tokens_short

    assert [tokens_short(n) for n in (1_000_000, 100_000, 12_345)] == ["1M", "100k", "12,345"]
    c = ClientSpec(name="x", team="production", budget=usd(1), rpm=None, tpm=5000, models=frozenset(),
                   builtin=False, key_hash=None)
    assert limits_text(c) == "5k tokens"
    assert limits_text(c.__class__(**(c.__dict__ | {"tpm": None}))) == "none"


def test_unknown_partial(client, page):
    page()
    assert client.get("/fragments/section/nothing").status_code == 404


def test_run_now(client, page, fake_litellm):
    page()
    r = client.post("/fragments/checks/status/run", headers={"HX-Request": "true"})
    assert r.status_code == 200 and '"The status check ran."' in r.headers["HX-Trigger"]
    assert "<main" in r.text
    tiles = r.text.split('aria-label="Keys and checks"')[1].split("</section>")[0]
    assert ">Enabled<" in tiles and "days left" in tiles and ">just now</span>" in tiles
    assert CheckRun.select().where(CheckRun.check == "status").count() == 1


def test_run_now_while_running(client, page):
    from app import scheduler

    page()
    scheduler._running.add("prices")
    try:
        r = client.post("/fragments/checks/prices/run")
    finally:
        scheduler._running.discard("prices")
    assert r.status_code == 200 and "already running" in r.headers["HX-Trigger"] and '"error"' in r.headers["HX-Trigger"]
    assert client.post("/fragments/checks/nothing/run").status_code == 404


def test_warnings_newest_first(page):
    State.put("applied_once", True)
    CheckRun.create(check="reconcile", ran_at=FIXED_NOW - timedelta(hours=13), ok=False,
                    data={"warnings": ["Reconciliation: 1 line differs"], "kinds": ["due"]})
    CheckRun.create(check="prices", ran_at=FIXED_NOW - timedelta(minutes=20), ok=False,
                    data={"rows": [{"name": "kimi-k3@deepinfra", "endpoint": "deepinfra/mxfp4",
                                    "verdict": "endpoint no longer on the live list"}]})
    status_run(warnings=["balance $1.20 is below $10.00"], kinds=["due"])
    html, _ = page()
    assert "Newest first. Each goes away once fixed." in html
    order = [html.index(t) for t in ("balance $1.20", "kimi-k3@deepinfra (deepinfra/mxfp4)", "Reconciliation: 1 line")]
    assert order == sorted(order)


MOCKUP_ORDER = ["vmodel-simple-chat", "vmodel-advanced-chat", "vmodel-simple-agent", "vmodel-advanced-agent",
                "vmodel-coding"]


def test_virtual_models_show_in_the_mockups_order_with_added_ones_after(page):
    s = load_snapshot()
    extra = next(m for m in s.models if m.name == "vmodel-coding")
    import dataclasses
    save_snapshot(dataclasses.replace(s, models=(dataclasses.replace(extra, name="vmodel-added", default=False),)
                                      + s.models))
    _, p = page()
    grid_rows = list(dict.fromkeys(row for row, _ in p.cells))
    assert grid_rows == MOCKUP_ORDER + ["vmodel-added"]
    names = grid_rows + ["gpt-oss-120b@coreweave", "kimi-k3@deepinfra"]
    models = [t for t in p.texts if t in names]
    # The Models section lists every name after the grid, the virtual models in the grid's order.
    assert models[len(grid_rows):] == names
