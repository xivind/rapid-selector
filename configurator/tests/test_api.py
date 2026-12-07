from datetime import timedelta

import pytest

from app.services.rules import check_client_budget
from app.services.smoke import estimate
from app.services.snapshot import load_snapshot
from app.storage.models import CheckRun, State
from tests.conftest import FIXED_NOW

KIMI = "moonshotai/kimi-k3"
LLAMA = "meta-llama/llama-3.1-8b-instruct"


@pytest.fixture
def api(client):
    client.headers["Authorization"] = "Bearer test-password-not-real"
    return client


@pytest.fixture
def applied(api):
    State.put("applied_once", True)
    return api


def test_bearer_only(client):
    assert client.get("/api/configuration").status_code == 401
    client.post("/login", data={"password": "test-password-not-real"})
    assert client.get("/api/configuration").status_code == 401  # a session is not enough
    assert client.get("/api/configuration", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_configuration(api):
    r = api.get("/api/configuration")
    body = r.json()
    kimi = next(m for m in body["models"] if m["name"] == "kimi-k3@deepinfra")
    assert kimi["input_price"] == "0.00000285" and kimi["kind"] == "experiment"
    webui = next(c for c in body["clients"] if c["name"] == "open-webui")
    assert webui["key"] == "key-open-webui" and "key_hash" not in webui and webui["budget"] == "2"
    assert set(body["budgets"]) == {"global", "production", "experiments"} and body["budgets"]["production"] == "6"
    assert body["settings"]["allowed_hosts"] == ["coreweave", "deepinfra"]
    assert body["warnings"] == [] and body["runs"] == {"status": None, "prices": None, "reconcile": None}
    assert body["applied"] is False


def test_configuration_with_runs_and_warnings(api):
    CheckRun.create(check="status", ran_at=FIXED_NOW - timedelta(minutes=4), ok=False,
                    data={"warnings": ["balance $1.20 is below $10.00"], "kinds": ["due"]})
    body = api.get("/api/configuration").json()
    assert body["runs"]["status"]["ran_at"] == "2026-12-06T19:00:05+00:00"
    assert body["warnings"] == [{"kind": "due", "title": "Low balance", "text": "balance $1.20 is below $10.00",
                                 "action": None}]


def test_live_models_and_endpoints(api):
    models = api.get("/api/live/models").json()
    assert any(m["id"] == KIMI and m["default_effort"] == "max" for m in models["models"])
    assert models["fetched_at"] == "2026-12-06T19:04:05+00:00"
    eps = api.get(f"/api/live/models/{KIMI}/endpoints").json()["endpoints"]
    mx = next(e for e in eps if e["tag"] == "deepinfra/mxfp4")
    wafer = next(e for e in eps if e["tag"] == "wafer/fast")
    assert mx["pickable"] is True and mx["prompt"] == "0.00000285"
    assert wafer["pickable"] is False and wafer["reason"] == "Host not allowed"


def test_add_model(api):
    r = api.post("/api/models", json={"model_id": LLAMA, "tag": "deepinfra/fp8", "use_as": "experiment",
                                      "name": "llama-3.1-8b-instruct@deepinfra", "max_tokens": 2048})
    assert r.status_code == 201 and r.json()["name"] == "llama-3.1-8b-instruct@deepinfra"
    assert load_snapshot().model("llama-3.1-8b-instruct@deepinfra").max_tokens == 2048


def test_refused_gives_the_problems(api):
    r = api.post("/api/models", json={"model_id": KIMI, "tag": "deepinfra/mxfp4", "use_as": "experiment",
                                      "name": "kimi-k3@deepinfra", "max_tokens": 8192})
    problems = r.json()["problems"]
    assert r.status_code == 422 and all(set(p) == {"field", "message"} for p in problems)
    assert any(p["field"] == "name" for p in problems)


def test_refused_budget_same_message_as_the_page(applied):
    r = applied.post("/api/clients", json={"name": "x", "team": "production", "budget": "9", "rpm": 1, "tpm": 1,
                                           "models": ["vmodel-coding"]})
    expected = check_client_budget("production", 9, load_snapshot())[0].message
    assert r.status_code == 422 and {"field": "budget", "message": expected} in r.json()["problems"]


def test_change_preview_and_change(api):
    body = {"model_id": KIMI, "tag": "deepinfra/mxfp4", "max_tokens": 8192, "effort": "high"}
    p = api.post("/api/models/vmodel-coding/change/preview", json=body).json()
    assert p["dearer"] is True and p["factor_range"].endswith("dearer per token") and p["rows"][0][0] == "Model"
    r = api.post("/api/models/vmodel-coding/change", json=body)
    assert r.status_code == 200 and load_snapshot().model("vmodel-coding").openrouter_id == KIMI


def test_patch_and_delete_model(api):
    r = api.patch("/api/models/kimi-k3@deepinfra", json={"max_tokens": 4096})
    m = load_snapshot().model("kimi-k3@deepinfra")
    assert r.status_code == 200 and (m.max_tokens, m.reasoning_effort) == (4096, "high")
    api.patch("/api/models/kimi-k3@deepinfra", json={"effort": None})
    assert load_snapshot().model("kimi-k3@deepinfra").reasoning_effort is None
    assert api.patch("/api/models/nothing@here", json={}).status_code == 404
    assert api.delete("/api/models/kimi-k3@deepinfra").status_code == 200
    assert api.delete("/api/models/kimi-k3@deepinfra").status_code == 404


def test_update_price(api, fake_openrouter):
    fake_openrouter.drift_price(KIMI, "deepinfra/mxfp4", prompt="0.000003")
    assert api.post("/api/models/kimi-k3@deepinfra/update-price").status_code == 200
    assert str(load_snapshot().model("kimi-k3@deepinfra").input_price) == "0.000003"


def test_apply(api, fake_litellm):
    r = api.post("/api/apply")
    assert r.status_code == 200 and r.json()["missing"] == [] and State.read("applied_once")
    fake_litellm.down = True
    r = api.post("/api/apply")
    assert r.status_code == 200 and r.json()["missing"]


def test_unreachable_is_503(api, fake_openrouter):
    fake_openrouter.down = True
    r = api.post("/api/models/kimi-k3@deepinfra/update-price")
    assert r.status_code == 503 and "openrouter unreachable" in r.json()["error"]


def test_clients(applied):
    r = applied.post("/api/clients", json={"name": "home-assistant", "team": "production", "budget": "1", "rpm": 30,
                                           "tpm": 100000, "models": ["vmodel-simple-agent"]})
    assert r.status_code == 201 and r.headers["Cache-Control"] == "no-store"
    assert r.json()["key"].startswith("sk-") and r.json()["key_name"] == "key-home-assistant"
    assert applied.patch("/api/clients/home-assistant", json={"budget": "2"}).status_code == 200
    c = load_snapshot().client("home-assistant")
    assert str(c.budget) == "2" and c.rpm == 30
    assert applied.patch("/api/clients/nobody", json={}).status_code == 404
    assert applied.delete("/api/clients/home-assistant").status_code == 200
    r = applied.delete("/api/clients/open-webui")
    assert r.status_code == 422 and "cannot be deleted" in r.json()["problems"][0]["message"]


def test_unknown_key(api, fake_litellm):
    h = "ab" * 32
    CheckRun.create(check="status", ran_at=FIXED_NOW, ok=False,
                    data={"unknown_keys": [{"alias": "key-old", "hash": h}], "warnings": [], "kinds": []})
    assert api.delete(f"/api/unknown-keys/{h}").status_code == 200
    assert api.delete(f"/api/unknown-keys/{'cd' * 32}").status_code == 422


def test_budgets_and_settings(api):
    r = api.put("/api/budgets", json={"global": "12", "production": "8", "experiments": "2"})
    assert r.status_code == 200 and str(load_snapshot().global_budget) == "12"
    settings = {"allowed_hosts": ["coreweave", "deepinfra", "siliconflow"], "default_max_tokens": 4096,
                "retention_days": 30, "inference_key_name": "rapidselector-gateway", "management_key_expires": None,
                "metrics_enabled": True}
    assert api.put("/api/settings", json=settings).status_code == 200
    s = load_snapshot()
    assert (s.default_max_tokens, s.retention_days, s.metrics_enabled) == (4096, 30, True)
    r = api.put("/api/settings", json=settings | {"allowed_hosts": ["deepinfra"]})
    assert r.status_code == 422 and r.json()["problems"][0]["field"] == "allowed_hosts"


def test_run_a_check(api):
    r = api.post("/api/checks/status/run")
    assert r.status_code == 200 and r.json()["check"] == "status" and "data" in r.json()
    assert api.post("/api/checks/nothing/run").status_code == 404


def test_smoke_needs_the_estimate(api, fake_litellm):
    names = ["vmodel-coding"]
    r = api.post("/api/smoke", json={"names": names, "confirm_cost_usd": "0.00"})
    assert r.status_code == 422
    assert "estimate" in r.json()["problems"][0]["message"] and fake_litellm.requests == []
    cost = str(estimate([load_snapshot().model("vmodel-coding")]))
    r = api.post("/api/smoke", json={"names": names, "confirm_cost_usd": cost})
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["rows"][0]["name"] == "vmodel-coding"
    assert api.post("/api/smoke", json={"names": ["nothing"], "confirm_cost_usd": "0"}).status_code == 404


def test_findings(api, settings):
    (settings.config_dir / "model-findings.example.md").write_text("# Example\n")
    assert api.get("/api/insights/findings").json() == {"text": "# Example\n", "saved": False}
    assert api.put("/api/insights/findings", json={"text": "# Mine\n"}).status_code == 200
    assert api.get("/api/insights/findings").json() == {"text": "# Mine\n", "saved": True}


def test_findings_not_writable(api, settings):
    settings.config_dir.chmod(0o500)
    try:
        r = api.put("/api/insights/findings", json={"text": "# Mine\n"})
    finally:
        settings.config_dir.chmod(0o700)
    assert r.status_code == 422
    assert r.json() == {"problems": [{"field": "text",
                                      "message": "Cannot write config/model-findings.md (Permission denied)."}]}


def test_reference_lists_the_routes(api, client):
    spec = api.get("/api/openapi.json").json()
    paths = set(spec["paths"])
    assert {"/api/configuration", "/api/models", "/api/smoke", "/api/insights/findings"} <= paths
    assert not any(p.startswith("/fragments") or p == "/" for p in paths)
    assert client.get("/api/openapi.json", headers={"Authorization": ""}).status_code == 401


def test_smoke_cost_not_a_number(api):
    r = api.post("/api/smoke", json={"names": ["vmodel-coding"], "confirm_cost_usd": "cheap"})
    assert r.status_code == 422 and r.json()["problems"][0]["field"] == "confirm_cost_usd"


def test_gateway_refusing_is_502(applied, fake_litellm):
    applied.post("/api/clients", json={"name": "home-assistant", "team": "production", "budget": "1", "rpm": 30,
                                       "tpm": 100000, "models": ["vmodel-simple-agent"]})
    fake_litellm.status_for["/key/delete"] = 400
    r = applied.delete("/api/clients/home-assistant")
    assert r.status_code == 502 and "error" in r.json()
