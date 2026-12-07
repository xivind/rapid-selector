import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.storage.models import CheckRun
from app.web.filters import ago, utc
from app.web.templating import STATIC, templates

NOW = datetime(2026, 12, 6, 19, 4, 5, tzinfo=timezone.utc)


@pytest.fixture
def logged_in(client):
    client.post("/login", data={"password": "test-password-not-real"})
    return client


@pytest.mark.parametrize("then, text", [
    (NOW - timedelta(seconds=30), "just now"),
    (NOW - timedelta(minutes=4), "4 min ago"),
    (NOW - timedelta(hours=2, minutes=10), "2 h ago"),
    (datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc), "today 06:00"),
    (datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc), "yesterday 06:00"),
    (datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc), "2026-12-04 06:00"),
])
def test_ago(then, text):
    assert ago(then, NOW) == text


def test_ago_none():
    assert ago(None, NOW) == "never"


def test_utc():
    assert utc(NOW) == "2026-12-06 19:04:05 UTC"


def test_money_filters():
    from decimal import Decimal

    env = templates.env
    assert env.filters["money"](Decimal("19.3")) == "$19.30"
    assert env.filters["budget"](Decimal("6")) == "$6"
    assert env.filters["per_million"](Decimal("0.000000285")) == "$0.285"


def test_page_loads_nothing_from_the_internet(logged_in):
    html = logged_in.get("/").text
    urls = re.findall(r'(?:src|href)="([^"]*)"', html)
    assert urls and all(u.startswith(("/", "#")) for u in urls), urls
    assert "http" not in " ".join(urls)
    for u in urls:
        if u.startswith("/static/"):
            assert logged_in.get(u).status_code == 200, u


def test_top_bar_as_the_mockup(logged_in):
    html = logged_in.get("/").text
    assert ">rapid-selector</span>" in html and ">configurator</span>" in html
    for tab in ("Configuration", "Insights", "Docs"):
        assert f">{tab}</a>" in html
    assert 'action="/logout"' in html and "Log out</button>" in html
    for part in ("messageToast", "toastTitle", "toastMessage", "toastProgressBar"):
        assert f'id="{part}"' in html


def test_footer_shows_the_commit_and_the_litellm_version(logged_in, env):
    html = logged_in.get("/").text
    assert 'Built from <span class="mono">unknown</span> · LiteLLM unknown' in html
    CheckRun.create(check="status", ran_at=NOW, ok=True, data={"running": {"version": "1.110.4"}})
    assert "· LiteLLM v1.110.4</footer>" in logged_in.get("/").text


def test_vendored_files_carry_their_versions():
    vendor = STATIC / "vendor"
    assert (vendor / "htmx-2.0.11.min.js").exists() and (vendor / "htmx-2.0.11.LICENSE").exists()
    for w in (400, 500, 600, 700):
        assert (vendor / "fonts" / f"inter-5.3.1-latin-{w}.woff2").exists()
    for w in (400, 500):
        assert (vendor / "fonts" / f"jetbrains-mono-5.3.1-latin-{w}.woff2").exists()
    assert "htmx-2.0.11" in (vendor / "README.md").read_text()
    css = (STATIC / "css" / "configurator.css").read_text()
    assert "url(/static/vendor/fonts/inter-5.3.1-latin-600.woff2)" in css


def test_tokens_exactly():
    css = (STATIC / "css" / "configurator.css").read_text()
    for token in ("--bg: #0e1116", "--card: #151a21", "--raised: #1c222b", "--line: #29303a", "--ink: #e7eaef",
                  "--muted: #9ba5b2", "--accent: #86abff", "--btn: #2f5fe0", "--atint: #1a2640", "--ok: #5bd17a",
                  "--oktint: #12261a", "--due: #e8b84a", "--duetint: #2a2313", "--bad: #ff8a80",
                  "--badtint: #2d1617", "--track: #3a424e"):
        assert token in css


def test_a_dialog_takes_the_focus_itself_not_its_close_button(logged_in):
    # The mockups show no focus ring on the close button; Tab still reaches the first control.
    html = logged_in.get("/").text
    assert '<dialog id="dialog" class="dlg" tabindex="-1">' in html
    js = logged_in.get("/static/js/configurator.js").text
    assert "dialog.showModal();\n    dialog.focus();" in js
    css = logged_in.get("/static/css/configurator.css").text
    assert "dialog.dlg:focus { outline: none; }" in css


def test_own_css_and_js_carry_the_commit_so_an_update_is_not_hidden_by_the_cache(client, logged_in):
    # The vendored files carry their version in their names; ours carry the commit the image was built from.
    commit = client.app.state.settings.commit
    for html in (logged_in.get("/").text, client.get("/login").text):
        assert f'href="/static/css/configurator.css?v={commit}"' in html
    assert f'src="/static/js/configurator.js?v={commit}"' in logged_in.get("/").text


def test_the_toast_shows_above_an_open_dialog(logged_in):
    # A modal dialog is in the browser's top layer, above any z-index: the toast showed under its backdrop.
    # As a popover it goes in the top layer too, shown after (so above) the dialog.
    html = logged_in.get("/").text
    assert '<div id="messageToast" class="toast-box" popover="manual"' in html
    js = logged_in.get("/static/js/configurator.js").text
    assert "toast.showPopover();" in js and 'classList.add("show")' not in js
    css = logged_in.get("/static/css/configurator.css").text
    assert ".toast-box.show" not in css and "z-index: 50" not in css


def test_copy_works_inside_an_open_dialog(logged_in):
    # Over http on the LAN the copy falls back to a selected text field. An open modal dialog makes the page
    # outside it inert, so a field added to <body> could not be selected and the copy failed.
    js = logged_in.get("/static/js/configurator.js").text
    assert "document.body.appendChild(area)" not in js and "near.after(area);" in js


def test_a_button_shows_a_spinner_while_its_request_runs(logged_in):
    # The smoke test takes several seconds; htmx marks the button that sent a request with htmx-request.
    css = logged_in.get("/static/css/configurator.css").text
    assert ".btn.htmx-request::before {" in css and "@keyframes spin" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
