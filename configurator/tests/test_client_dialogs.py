import dataclasses
import json
import re
from datetime import timedelta

import pytest

from app.services.snapshot import load_snapshot
from app.storage.models import CheckRun, State
from tests.conftest import FIXED_NOW

PASSWORD = "test-password-not-real"
NEW = {"name": "home-assistant", "team": "production", "models": "vmodel-simple-agent", "budget": "1", "rpm": "30",
       "tpm": "100000"}


@pytest.fixture
def ui(client):
    client.post("/login", data={"password": PASSWORD})
    return client


@pytest.fixture
def applied(ui):
    State.put("applied_once", True)
    return ui


def trigger(r) -> dict:
    return json.loads(r.headers.get("HX-Trigger", "{}"))


def test_new_client_dialog(ui):
    r = ui.get("/fragments/clients/new")
    assert '<h2 id="nc-title" style="margin: 0; font-size: 20px">New client</h2>' in r.text
    assert ">Production</span>" in r.text and ">Experiments</span>" in r.text and 'aria-pressed="true"' in r.text
    assert r.text.count('name="models"') == 5 and ">Create client</button>" in r.text


def test_experiments_calls_all_models(ui):
    r = ui.get("/fragments/clients/new", params={"team": "experiments"})
    assert ">All models</div>" in r.text and 'name="models"' not in r.text


def test_the_last_picked_model_stays_picked(ui):
    r = ui.get("/fragments/clients/new", params={"team": "production", "models": "vmodel-coding"})
    pill = r.text.split('value="vmodel-coding"')[1].split(">")[0]
    assert "checked" in pill and 'aria-disabled="true"' in pill
    r = ui.get("/fragments/clients/new", params={"team": "production", "models": ["vmodel-coding", "vmodel-simple-chat"]})
    assert 'aria-disabled="true"' not in r.text


def test_create_shows_the_key_once(applied, fake_litellm):
    r = applied.post("/fragments/clients/new", data=NEW)
    assert r.headers["Cache-Control"] == "no-store"
    assert "New key created: home-assistant" in r.text and "Shown only now" in r.text
    assert "Team production · vmodel-simple-agent · $1 a month · 30 requests and 100,000 tokens a minute" in r.text
    assert "http://[gateway address]:[port]/v1" in r.text and ">I've stored it</button>" in r.text
    key = re.search(r'data-copy="(sk-[^"]+)"', r.text).group(1)
    assert r.text.count(key) == 2  # shown, and on the copy button
    assert 'id="grid" hx-swap-oob="true"' in r.text and ">key-home-assistant<" in r.text
    assert key not in applied.get("/").text
    assert any(c.name == "home-assistant" for c in load_snapshot().clients)


def test_base_url_from_the_environment(applied):
    ctx = applied.app.state.ctx
    applied.app.state.ctx = dataclasses.replace(
        ctx, settings=dataclasses.replace(ctx.settings, lan_address="192.0.2.10", gateway_port="4000"))
    r = applied.post("/fragments/clients/new", data=NEW)
    assert "http://192.0.2.10:4000/v1" in r.text


def test_create_before_the_first_apply(ui):
    r = ui.post("/fragments/clients/new", data=NEW)
    assert "Apply the configuration first." in r.text and "New key created" not in r.text


def test_budget_error_under_the_field(applied):
    r = applied.post("/fragments/clients/new", data=NEW | {"budget": "9"})
    budget = r.text.split('id="budget"')[1].split("</div>")[0]
    assert "Team production has $4 left of $6." in budget and 'class="err"' in budget
    assert 'aria-invalid="true"' in r.text.split('id="budget"')[1].split(">")[0]
    assert "New key created" not in r.text


def test_field_checks(ui):
    r = ui.post("/fragments/check/client/budget", data={"team": "production", "budget": "9"})
    assert 'class="err"' in r.text and "Team production has $4 left of $6." in r.text
    r = ui.post("/fragments/check/client/budget", data={"team": "production", "budget": "1"})
    assert 'class="err"' not in r.text and "Team production has $4 left of $6." in r.text
    r = ui.post("/fragments/check/client/name", data={"name": "open-webui"})
    assert "That is a built-in client&#39;s name." in r.text
    r = ui.post("/fragments/check/client/name", data={"name": "fine-name"})
    assert 'class="err"' not in r.text and "key-fine-name" in r.text
    r = ui.post("/fragments/check/client/rpm", data={"rpm": ""})
    assert "Required for added clients." in r.text
    r = ui.post("/fragments/check/budgets/global_budget", data={"global_budget": "x"})
    assert 'class="err"' in r.text
    r = ui.post("/fragments/check/settings/default_max_tokens", data={"default_max_tokens": "0"})
    assert 'class="err"' in r.text
    assert ui.post("/fragments/check/client/colour", data={}).status_code == 404


def test_edit_open_webui_offers_only_its_two_models(ui):
    r = ui.get("/fragments/clients/open-webui/edit")
    assert "Edit Open WebUI" in r.text
    assert "vmodel-simple-chat" in r.text and "vmodel-advanced-chat" in r.text and "vmodel-coding" not in r.text
    assert 'name="rpm"' not in r.text
    r = ui.post("/fragments/clients/open-webui/edit", data={"budget": "3"})
    assert trigger(r)["toast"]["message"] == "Open WebUI saved."
    assert str(load_snapshot().client("open-webui").budget) == "3"


def test_edit_an_added_client(applied):
    applied.post("/fragments/clients/new", data=NEW)
    r = applied.get("/fragments/clients/home-assistant/edit")
    assert 'value="30"' in r.text and r.text.count('name="models"') == 5
    r = applied.post("/fragments/clients/home-assistant/edit", data=NEW | {"budget": "99"})
    assert "Team production has $4 left of $6." in r.text and "HX-Retarget" not in r.headers
    assert applied.get("/fragments/clients/nobody/edit").status_code == 404


def test_delete_a_built_in_is_refused(ui):
    r = ui.post("/fragments/clients/open-webui/delete")
    assert trigger(r)["toast"]["kind"] == "error" and "cannot be deleted" in trigger(r)["toast"]["message"]
    assert ui.get("/fragments/clients/open-webui/delete").status_code == 404
    assert any(c.name == "open-webui" for c in load_snapshot().clients)


def test_delete_an_added_client(applied):
    applied.post("/fragments/clients/new", data=NEW)
    r = applied.get("/fragments/clients/home-assistant/delete")
    assert "Delete home-assistant?" in r.text and 'hx-post="/fragments/clients/home-assistant/delete"' in r.text
    r = applied.post("/fragments/clients/home-assistant/delete")
    assert trigger(r)["toast"]["message"] == "home-assistant deleted, with its key."
    assert not any(c.name == "home-assistant" for c in load_snapshot().clients)


def test_delete_an_unknown_key(ui, fake_litellm):
    h = "ab" * 32
    CheckRun.create(check="status", ran_at=FIXED_NOW - timedelta(minutes=1), ok=False,
                    data={"unknown_keys": [{"alias": "key-old", "hash": h}], "warnings": [], "kinds": []})
    r = ui.get(f"/fragments/keys/{h}/delete")
    assert "Delete key-old?" in r.text
    r = ui.post(f"/fragments/keys/{h}/delete")
    assert trigger(r)["toast"]["message"] == "key-old deleted."
    r = ui.post(f"/fragments/keys/{'cd' * 32}/delete")
    assert trigger(r)["toast"]["kind"] == "error"
    assert ui.get(f"/fragments/keys/{'cd' * 32}/delete").status_code == 404


def test_a_deleted_unknown_key_leaves_the_warnings_at_once(ui, fake_litellm):
    # On the host its warning stayed until the next status check, up to 15 minutes, so the key was deleted
    # three times, each time with "deleted.".
    keys = {"key-node-red": "ab" * 32, "key-system-scripts": "cd" * 32}
    for alias, h in keys.items():
        fake_litellm.keys[h] = {"token": h, "key_alias": alias}
    CheckRun.create(check="status", ran_at=FIXED_NOW - timedelta(minutes=1), ok=False,
                    data={"unknown_keys": [{"alias": a, "hash": h, "team_id": None} for a, h in keys.items()],
                          "warnings": [f"Unknown key {a} in LiteLLM." for a in keys], "kinds": ["error", "error"]})
    r = ui.post(f"/fragments/keys/{keys['key-node-red']}/delete")
    assert "Unknown key key-node-red in LiteLLM." not in r.text
    assert "Unknown key key-system-scripts in LiteLLM." in r.text
    r = ui.post(f"/fragments/keys/{keys['key-system-scripts']}/delete")
    assert "Unknown key" not in r.text and "No warnings" in r.text
    r = ui.post(f"/fragments/keys/{keys['key-system-scripts']}/delete")
    assert trigger(r)["toast"]["kind"] == "error"


def test_budgets(ui):
    r = ui.get("/fragments/budgets")
    assert "Edit budgets" in r.text and 'name="global_budget"' in r.text and 'value="6"' in r.text
    r = ui.post("/fragments/budgets", data={"global_budget": "x", "production_budget": "6", "experiments_budget": "2"})
    assert 'class="err"' in r.text.split('id="global_budget"')[1].split("</div>")[0]
    r = ui.post("/fragments/budgets", data={"global_budget": "12", "production_budget": "8", "experiments_budget": "2"})
    assert trigger(r)["toast"]["message"] == "Budgets saved."
    assert str(load_snapshot().global_budget) == "12"


def test_budgets_teams_above_the_global(ui):
    r = ui.post("/fragments/budgets", data={"global_budget": "5", "production_budget": "6", "experiments_budget": "2"})
    assert "add up to $8, more than $5." in r.text.split('id="global_budget"')[1].split("</div>")[0]
    assert "HX-Retarget" not in r.headers
    r = ui.post("/fragments/budgets", data={"global_budget": "10", "production_budget": "1", "experiments_budget": "2"})
    assert "Team production&#39;s clients add up to $2" in r.text.split('id="production_budget"')[1].split("</div>")[0]


def test_settings_form(ui):
    r = ui.get("/fragments/settings")
    assert r.text.lstrip().startswith('<section id="settings"') and 'name="allowed_hosts"' in r.text
    assert 'value="coreweave deepinfra"' in r.text
    form = {"allowed_hosts": "deepinfra", "default_max_tokens": "8192", "retention_days": "90",
            "inference_key_name": "rapidselector-gateway", "management_key_expires": ""}
    r = ui.post("/fragments/settings", data=form)
    hosts = r.text.split('id="allowed_hosts"')[1].split("</div>")[0]
    assert "Pinned to coreweave: gpt-oss-120b@coreweave." in hosts
    r = ui.post("/fragments/settings", data=form | {"allowed_hosts": "coreweave deepinfra siliconflow"})
    assert trigger(r)["toast"]["message"] == "Settings saved."
    assert load_snapshot().allowed_hosts == ("coreweave", "deepinfra", "siliconflow")


def test_metrics_switch_toggles_the_endpoint(ui):
    assert ui.get("/metrics").status_code == 404
    ui.post("/fragments/settings/metrics")
    assert ui.get("/metrics").status_code == 200
    ui.post("/fragments/settings/metrics")
    assert ui.get("/metrics").status_code == 404


def test_create_with_the_gateway_down(applied, fake_litellm):
    fake_litellm.down = True
    r = applied.post("/fragments/clients/new", data=NEW)
    assert "No key was made: gateway unreachable" in r.text and "New key created" not in r.text
    assert not any(c.name == "home-assistant" for c in load_snapshot().clients)


def test_create_an_experiments_client(applied):
    r = applied.post("/fragments/clients/new", data=NEW | {"team": "experiments", "models": ""})
    assert "any name in the Models list" in r.text
    r = applied.post("/fragments/clients/new", data=NEW | {"name": "two", "models": ["vmodel-coding", "vmodel-simple-agent"],
                                                          "budget": "0.5"})
    assert "one of vmodel-coding, vmodel-simple-agent" in r.text


def test_edit_toggles_and_refusals(applied):
    applied.post("/fragments/clients/new", data=NEW)
    r = applied.get("/fragments/clients/home-assistant/edit",
                    params={"team": "experiments", "models": ["vmodel-coding", "vmodel-simple-agent"], "budget": "1"})
    assert r.text.count("checked") == 2 and ">All models</div>" not in r.text  # the team stays the client's
    assert applied.post("/fragments/clients/nobody/edit", data={}).status_code == 404
    r = applied.post("/fragments/clients/open-webui/edit", data={"budget": "99"})
    assert "Team production has $5 left of $6." in r.text and "vmodel-advanced-chat" in r.text


def test_unknown_team_has_no_budget_line(ui):
    r = ui.get("/fragments/clients/new", params={"team": "other"})
    assert "left of" not in r.text


def test_settings_field_checks(ui):
    def check(name, value):
        return ui.post(f"/fragments/check/settings/{name}", data={name: value}).text

    assert "Host names: lowercase letters" in check("allowed_hosts", "Deep Infra!")
    assert "Pinned to coreweave" in check("allowed_hosts", "deepinfra")
    assert 'class="err"' not in check("allowed_hosts", "coreweave deepinfra")
    assert 'class="err"' not in check("inference_key_name", "")
    assert ui.post("/fragments/check/settings/colour", data={}).status_code == 404
    assert ui.post("/fragments/check/budgets/colour", data={}).status_code == 404


def test_budget_check_while_editing_leaves_out_the_client_itself(ui):
    r = ui.get("/fragments/clients/open-webui/edit")
    assert '<input type="hidden" name="editing" value="open-webui">' in r.text
    r = ui.post("/fragments/check/client/budget", data={"team": "production", "budget": "6", "editing": "open-webui"})
    assert 'class="err"' not in r.text and "Team production has $6 left of $6." in r.text


def test_new_client_lists_the_virtual_models_in_the_mockups_order(ui):
    import re
    html = ui.get("/fragments/clients/new").text
    names = list(dict.fromkeys(re.findall(r'value="(vmodel-[a-z-]+)"', html)))
    assert names == ["vmodel-simple-chat", "vmodel-advanced-chat", "vmodel-simple-agent", "vmodel-advanced-agent",
                     "vmodel-coding"]


def test_edit_client_with_the_gateway_down_shows_the_banner(applied, fake_litellm):
    fake_litellm.down = True
    r = applied.post("/fragments/clients/open-webui/edit", data={"budget": "1"})
    assert r.status_code == 200 and "Nothing was saved: gateway unreachable" in r.text
    assert load_snapshot().client("open-webui").budget == 2


def test_edit_budgets_with_the_gateway_down_shows_the_banner(applied, fake_litellm):
    fake_litellm.down = True
    r = applied.post("/fragments/budgets", data={"global_budget": "9", "production_budget": "5",
                                                 "experiments_budget": "2"})
    assert r.status_code == 200 and "Nothing was saved: gateway unreachable" in r.text
    assert load_snapshot().global_budget == 10
