import json

import pytest

from app.services.rules import check_vmodel_name
from app.services.snapshot import load_snapshot
from app.storage.models import State

PASSWORD = "test-password-not-real"
LLAMA = "meta-llama/llama-3.1-8b-instruct"
KIMI = "moonshotai/kimi-k3"


@pytest.fixture
def ui(client):
    client.post("/login", data={"password": PASSWORD})
    return client


def trigger(r) -> dict:
    return json.loads(r.headers.get("HX-Trigger", "{}"))


def test_search_by_name_or_provider(ui):
    r = ui.get("/fragments/models/search", params={"q": "kimi"})
    assert "Kimi K3" in r.text and "Llama" not in r.text
    r = ui.get("/fragments/models/search", params={"q": "META-llama"})
    assert "Llama 3.1 8B Instruct" in r.text and "Kimi" not in r.text
    assert ":free" not in ui.get("/fragments/models/search", params={"q": ""}).text


def test_search_shows_how_many_endpoints_can_be_picked(ui):
    r = ui.get("/fragments/models/search", params={"q": "gpt-oss"})
    assert "openai/gpt-oss-120b · 2 can be picked" in r.text


def test_list_holds_only_models_that_can_be_picked(ui, fake_openrouter):
    fake_openrouter.drop_zdr(LLAMA, "deepinfra/fp8")  # no zero retention left
    for e in fake_openrouter.zdr:
        if e["model_id"] == KIMI:
            e["tag"] = "together/fp8"  # zero retention, on a host that is not allowed
    r = ui.get("/fragments/models/search", params={"q": ""})
    assert "deepseek/deepseek-v4.1-flash ·" in r.text and "openai/gpt-oss-120b ·" in r.text
    assert f"{LLAMA} ·" not in r.text and f"{KIMI} ·" not in r.text


def test_list_rows_do_not_shrink_into_each_other(ui):
    # A row in the list's flex column shrank to fit its max-height, and its wrapped second line ran into the
    # next row; flex: none keeps each row as tall as its text.
    r = ui.get("/fragments/models/search", params={"q": ""})
    rows = r.text.split("<button")[1:]
    assert rows and all("flex: none" in row.split(">")[0] for row in rows)


def test_add_dialog(ui):
    r = ui.get("/fragments/models/add")
    assert '<h2 id="dlg-title" style="margin: 0; font-size: 20px">Add model</h2>' in r.text
    assert "From OpenRouter's live list, fetched just now." in r.text
    uses = [o for o in ("New model@host name (experiments)", "New virtual model", "vmodel-simple-chat")]
    positions = [r.text.index(f">{u}</option>") for u in uses]
    assert positions == sorted(positions)
    assert ">Cancel</button>" in r.text and ">Add model</button>" in r.text


def test_endpoints_can_be_picked_or_not(ui):
    r = ui.get("/fragments/models/endpoints", params={"model_id": KIMI})
    rows = r.text.split('<label class="row"')[1:]
    mx = next(x for x in rows if "deepinfra/mxfp4" in x)
    wafer = next(x for x in rows if "wafer/fast" in x)
    assert ">Yes</span>" in mx and " checked" in mx and " disabled" not in mx
    assert ">Host not allowed</span>" in wafer and " disabled" in wafer and "opacity: 0.55" in wafer
    assert "color: var(--bad)" in wafer.split(">Host not allowed</span>")[0].rsplit("<span", 1)[1]  # red, not grey
    assert 'value="kimi-k3@deepinfra"' in r.text
    efforts = [o for o in ("The model&#39;s default (max)", ">max<", ">high<", ">low<", ">none<")]
    positions = [r.text.index(e) for e in efforts]
    assert positions == sorted(positions)


def test_picker_says_a_model_is_gone(ui, fake_openrouter):
    del fake_openrouter.endpoints[KIMI]
    r = ui.get("/fragments/models/endpoints", params={"model_id": KIMI})
    assert r.status_code == 200 and "can&#39;t be reached" not in r.text and "404" not in r.text
    assert '<p class="err">' in r.text and "No longer on OpenRouter&#39;s live list." in r.text


def test_saving_a_model_that_is_gone(ui, fake_openrouter):
    del fake_openrouter.endpoints[LLAMA]
    r = ui.post("/fragments/models/add", data={"model_id": LLAMA, "tag": "deepinfra/fp8", "use_as": "experiment",
                                               "name": "llama-3.1-8b-instruct@deepinfra", "max_tokens": "2048"})
    assert "HX-Retarget" not in r.headers and "can&#39;t be reached" not in r.text
    assert "No longer on OpenRouter&#39;s live list." in r.text


def test_model_that_does_not_reason(ui):
    r = ui.get("/fragments/models/endpoints", params={"model_id": LLAMA})
    assert "Not used</div>" in r.text and "This model doesn't reason." in r.text
    assert 'name="effort"' not in r.text


def test_new_virtual_model_name_has_the_prefix(ui):
    r = ui.get("/fragments/models/endpoints", params={"model_id": LLAMA, "use_as": "new-vmodel"})
    assert '>vmodel-</span>' in r.text and 'id="name"' in r.text and 'value=""' in r.text


def test_field_check_says_what_saving_says(ui):
    r = ui.post("/fragments/check/model/name", data={"use_as": "new-vmodel", "name": "Bad Name"})
    expected = check_vmodel_name("Bad Name", load_snapshot())[0].message
    assert expected in r.text and 'class="err"' in r.text
    r = ui.post("/fragments/check/model/name", data={"use_as": "new-vmodel", "name": "fine"})
    assert 'class="err"' not in r.text
    r = ui.post("/fragments/check/model/max_tokens", data={"max_tokens": "lots"})
    assert 'class="err"' in r.text
    assert ui.post("/fragments/check/model/colour", data={}).status_code == 404


def test_save_a_new_experiment(ui):
    r = ui.post("/fragments/models/add", data={"model_id": LLAMA, "tag": "deepinfra/fp8", "use_as": "experiment",
                                               "name": "llama-3.1-8b-instruct@deepinfra", "max_tokens": "2048"})
    assert r.status_code == 200 and r.headers["HX-Retarget"] == "main" and r.headers["HX-Reselect"] == "main"
    t = trigger(r)
    assert t["toast"]["message"] == "llama-3.1-8b-instruct@deepinfra added."
    # htmx fires HX-Trigger before the swap: closing the dialog then empties it, the Save button that sent the
    # request leaves the page, and htmx can no longer resolve HX-Retarget from it ("Invalid re-target main"),
    # so the page was not swapped. The dialog is closed after the swap instead.
    assert "closeDialog" not in t
    assert json.loads(r.headers["HX-Trigger-After-Swap"]) == {"closeDialog": True}
    assert 'aria-label="Models"' in r.text and ">llama-3.1-8b-instruct@deepinfra<" in r.text
    assert load_snapshot().model("llama-3.1-8b-instruct@deepinfra").max_tokens == 2048


def test_refused_shows_the_problem_under_its_field(ui):
    r = ui.post("/fragments/models/add", data={"model_id": KIMI, "tag": "deepinfra/mxfp4", "use_as": "experiment",
                                               "name": "kimi-k3@deepinfra", "max_tokens": "8192"})
    assert "HX-Retarget" not in r.headers and 'id="dlg-title"' in r.text
    name_part = r.text.split('id="name"')[1].split("</div>")[0]
    assert 'class="err"' in name_part


def test_live_list_down_shows_a_banner_in_the_dialog(ui, fake_openrouter):
    fake_openrouter.down = True
    r = ui.get("/fragments/models/add")
    assert r.status_code == 200 and "OpenRouter&#39;s live list can&#39;t be reached" in r.text and 'role="alert"' in r.text


def test_change_model_opens_with_the_virtual_model_chosen(ui):
    r = ui.get("/fragments/models/add", params={"vmodel": "vmodel-coding"})
    assert ">Change model</h2>" in r.text and '<option value="vmodel-coding" selected>' in r.text
    r = ui.get("/fragments/models/endpoints", params={"model_id": KIMI, "use_as": "vmodel-coding"})
    assert ">Next</button>" in r.text and 'hx-post="/fragments/models/change/preview"' in r.text


def test_confirm_step(ui):
    r = ui.post("/fragments/models/change/preview", data={
        "use_as": "vmodel-simple-chat", "model_id": KIMI, "tag": "deepinfra/mxfp4", "max_tokens": "8192",
        "effort": "high"})
    assert "Change model · step 2 of 2" in r.text and "times dearer per token" in r.text
    assert "×" in r.text and "Open WebUI" in r.text
    assert "Open WebUI&#39;s titles would no longer use the cheaper model" in r.text
    assert ">high</span>" in r.text and 'hx-post="/fragments/models/change"' in r.text


def test_change_saves(ui):
    r = ui.post("/fragments/models/change", data={"use_as": "vmodel-coding", "model_id": KIMI,
                                                  "tag": "deepinfra/mxfp4", "max_tokens": "8192", "effort": ""})
    assert trigger(r)["toast"]["message"] == "vmodel-coding now points to kimi-k3 on deepinfra/mxfp4."
    assert load_snapshot().model("vmodel-coding").openrouter_id == KIMI


def test_remove_asks_first(ui):
    r = ui.get("/fragments/models/kimi-k3@deepinfra/remove")
    assert "Remove kimi-k3@deepinfra?" in r.text and 'hx-post="/fragments/models/kimi-k3@deepinfra/remove"' in r.text
    assert any(m.name == "kimi-k3@deepinfra" for m in load_snapshot().models)
    r = ui.post("/fragments/models/kimi-k3@deepinfra/remove")
    assert trigger(r)["toast"]["message"] == "kimi-k3@deepinfra removed."
    assert not any(m.name == "kimi-k3@deepinfra" for m in load_snapshot().models)


def test_remove_refused_shows_in_the_toast(ui):
    r = ui.post("/fragments/models/vmodel-coding/remove")
    assert trigger(r)["toast"]["kind"] == "error" and "HX-Retarget" in r.headers


def test_update_price(ui, fake_openrouter):
    fake_openrouter.drift_price(KIMI, "deepinfra/mxfp4", prompt="0.000003")
    r = ui.post("/fragments/models/kimi-k3@deepinfra/update-price")
    assert trigger(r)["toast"]["message"] == "Price of kimi-k3@deepinfra updated."
    assert str(load_snapshot().model("kimi-k3@deepinfra").input_price) == "0.000003"


def test_edit_model(ui):
    r = ui.get("/fragments/models/kimi-k3@deepinfra/edit")
    assert 'Edit <span class="mono" style="font-size: 19px">kimi-k3@deepinfra</span>' in r.text
    assert '<option value="high" selected>high</option>' in r.text
    assert "To try another model or host, add it as a new model@host name." in r.text
    r = ui.post("/fragments/models/kimi-k3@deepinfra/edit", data={"max_tokens": "lots", "effort": "high"})
    assert 'class="err"' in r.text and "HX-Retarget" not in r.headers
    r = ui.post("/fragments/models/kimi-k3@deepinfra/edit", data={"max_tokens": "4096", "effort": ""})
    assert trigger(r)["toast"]["message"] == "kimi-k3@deepinfra saved."
    m = load_snapshot().model("kimi-k3@deepinfra")
    assert m.max_tokens == 4096 and m.reasoning_effort is None


def test_edit_virtual_model_points_to_change_model(ui):
    r = ui.get("/fragments/models/vmodel-coding/edit")
    assert "To point vmodel-coding at another model or host, use Change model." in r.text and ">Virtual</span>" in r.text


def test_apply(ui):
    r = ui.post("/fragments/apply")
    assert trigger(r)["toast"]["kind"] == "success" and State.read("applied_once")


def test_apply_gateway_down(ui, fake_litellm):
    fake_litellm.down = True
    r = ui.post("/fragments/apply")
    assert trigger(r)["toast"]["kind"] == "warning" and "not applied" in trigger(r)["toast"]["message"]


def test_restart_banner_after_a_save(ui):
    ui.post("/fragments/apply")
    r = ui.post("/fragments/models/kimi-k3@deepinfra/edit", data={"max_tokens": "4096", "effort": "high"})
    assert 'aria-label="Restart needed"' in r.text


def test_smoke_confirm_then_run(ui):
    r = ui.get("/fragments/smoke", params={"names": "vmodel-coding"})
    assert "Test vmodel-coding?" in r.text and "Costs about $0.01" in r.text
    assert '<input type="hidden" name="names" value="vmodel-coding">' in r.text
    r = ui.get("/fragments/smoke")
    assert "Test all 5 virtual models?" in r.text
    r = ui.post("/fragments/smoke", data={"names": "vmodel-coding"})
    assert "vmodel-coding" in r.text and "Passed" in r.text and trigger(r)["toast"]["kind"] == "success"


def test_unknown_model(ui):
    assert ui.get("/fragments/models/nothing@here/edit").status_code == 404




ADD = {"model_id": LLAMA, "tag": "deepinfra/fp8", "use_as": "experiment", "name": "llama-3.1-8b-instruct@deepinfra",
       "max_tokens": "2048"}


def test_add_with_bad_max_tokens(ui):
    r = ui.post("/fragments/models/add", data=ADD | {"max_tokens": "lots"})
    assert 'class="err"' in r.text.split('id="max"')[1] and load_snapshot().models[-1].name != ADD["name"]


def test_add_when_openrouter_goes_down(ui, fake_openrouter):
    ui.get("/fragments/models/add")  # the list is cached now
    fake_openrouter.down = True
    r = ui.post("/fragments/models/add", data=ADD)
    assert "OpenRouter can&#39;t be reached" in r.text and 'role="alert"' in r.text


def test_preview_refused_and_unreachable(ui, fake_openrouter):
    preview = {"use_as": "vmodel-coding", "model_id": KIMI, "tag": "wafer/fast", "max_tokens": "8192"}
    r = ui.post("/fragments/models/change/preview", data=preview | {"max_tokens": "x"})
    assert 'class="err"' in r.text and "step 2 of 2" not in r.text
    r = ui.post("/fragments/models/change/preview", data=preview)
    assert "<span>Host not allowed</span></p>" in r.text and "step 2 of 2" not in r.text
    fake_openrouter.down = True
    r = ui.post("/fragments/models/change/preview", data=preview | {"tag": "deepinfra/mxfp4"})
    assert "OpenRouter can&#39;t be reached" in r.text


def test_change_refused_and_unreachable(ui, fake_openrouter):
    change = {"use_as": "vmodel-coding", "model_id": KIMI, "tag": "deepinfra/mxfp4", "max_tokens": "x"}
    r = ui.post("/fragments/models/change", data=change)
    assert 'class="err"' in r.text and "HX-Retarget" not in r.headers
    fake_openrouter.down = True
    r = ui.post("/fragments/models/change", data=change | {"max_tokens": "8192"})
    assert "OpenRouter can&#39;t be reached" in r.text


def test_field_check_for_an_experiment(ui):
    r = ui.post("/fragments/check/model/name", data={"use_as": "experiment", "name": "kimi-k3@deepinfra"})
    assert 'class="err"' in r.text
    r = ui.post("/fragments/check/model/name", data={"use_as": "vmodel-coding", "name": "anything"})
    assert 'class="err"' not in r.text


def test_edit_while_openrouter_is_down(ui, fake_openrouter):
    fake_openrouter.down = True
    r = ui.get("/fragments/models/kimi-k3@deepinfra/edit")
    assert "OpenRouter&#39;s live list can&#39;t be reached" in r.text
    assert ui.post("/fragments/models/nothing@here/edit", data={"max_tokens": "1"}).status_code == 404
    assert ui.get("/fragments/models/nothing@here/remove").status_code == 404


def test_update_price_refused(ui, fake_openrouter):
    fake_openrouter.remove_endpoint(KIMI, "deepinfra/mxfp4")
    r = ui.post("/fragments/models/kimi-k3@deepinfra/update-price")
    t = trigger(r)["toast"]
    assert t["kind"] == "error" and t["message"].startswith("Price of kimi-k3@deepinfra not updated: ")


def test_apply_refused(ui, fake_openrouter):
    fake_openrouter.remove_endpoint(KIMI, "deepinfra/mxfp4")
    t = trigger(ui.post("/fragments/apply"))["toast"]
    assert t["kind"] == "error" and t["message"].startswith("Not applied: ")


def test_saved_but_not_everything_reached_the_gateway(ui, fake_litellm):
    ui.post("/fragments/apply")
    fake_litellm.down = True
    t = trigger(ui.post("/fragments/models/kimi-k3@deepinfra/edit", data={"max_tokens": "4096", "effort": "high"}))
    assert t["toast"]["kind"] == "warning" and "Not everything reached the gateway" in t["toast"]["message"]


def test_smoke_gateway_down(ui, fake_litellm):
    fake_litellm.down = True
    r = ui.post("/fragments/smoke", data={"names": "vmodel-coding"})
    assert "The gateway can&#39;t be reached" in r.text


def test_endpoints_that_can_be_picked_come_first(ui):
    # As the mockup: the picked kind first, then the others, each in OpenRouter's order.
    r = ui.get("/fragments/models/endpoints", params={"model_id": KIMI})
    rows = r.text.split('<label class="row"')[1:]
    picked = [" disabled" not in x for x in rows]
    assert picked == sorted(picked, reverse=True) and picked[0] and not picked[-1]
