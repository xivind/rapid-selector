import dataclasses
import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest
import yaml

from app.money import usd
from app.services import checks
from app.services.apply import apply
from app.services.gatewayfile import render
from app.services.metrics import render_metrics
from app.services.snapshot import load_snapshot, save_snapshot
from app.settings import Settings
from app.storage.models import CheckRun, State
from tests.fakes import fixture

pytestmark = pytest.mark.anyio
NOV_15 = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)
D = Decimal


@pytest.fixture
def bats(ctx, fake_litellm, seeded):
    """The fixtures as the former tests/ops-logic.bats gave them to status.jq, at 2026-11-15 12:00 UTC."""
    team = fixture("gateway-team-info.json")["team_info"]
    fake_litellm.teams = {
        "team-experiments": team,
        "team-production": dict(team, team_id="team-production", team_alias="team-production", max_budget=8,
                                spend=0.5),
    }
    fake_litellm.global_row = fixture("gateway-user-info-proxy-budget.json")["user_info"]
    return dataclasses.replace(ctx, clock=lambda: NOV_15)


def model_info(s):
    """/model/info as LiteLLM gives it for the file the snapshot renders."""
    return [{"model_name": e["model_name"], "litellm_params": e["litellm_params"], "model_info": e["model_info"]}
            for e in yaml.safe_load(render(s))["model_list"]]


async def test_status_as_status_jq(bats):
    run = await checks.run_status(bats)
    d = run.data
    assert run.check == "status" and run.ok and d["warnings"] == []
    assert D(d["balance_usd"]) == D("34.81")
    k = d["key"]
    assert [k["name"], D(k["limit_usd"]), D(k["remaining_usd"]), D(k["usage_month_usd"]), k["limit_reset"]] == [
        "rapidselector-gateway", 35, 28, 7, "monthly"]
    assert round(D(d["forecast_month_usd"]), 2) == D("14.48")
    g = d["gateway"]
    assert (D(g["spend_usd"]), D(g["budget_usd"]), g["reset_at"], D(g["spend_30d_usd"])) == (
        D("0.75"), 32, "2026-12-01T00:00:00Z", D("1.23"))
    assert sorted(t["id"] for t in d["teams"]) == ["team-experiments", "team-production"]
    assert [t["reset_at"] for t in d["teams"] if t["id"] == "team-experiments"] == ["2026-12-01T00:00:00Z"]
    assert d["management_key_days_left"] == 356 and d["not_set_up"] is False
    assert d["running"] == {"global_budget": "10", "retention_days": 90, "version": "1.110.4"}


async def one_warning(ctx):
    run = await checks.run_status(ctx)
    assert len(run.data["warnings"]) == 1, run.data["warnings"]
    return run.data["warnings"][0]


async def test_status_balance_below_10(bats, fake_openrouter):
    fake_openrouter.credits = {"total_credits": 42.25, "total_usage": 32.26}
    assert await one_warning(bats) == ("balance $9.99 is below $10.00: OpenRouter adds billing checks, so calls get "
                                       "slower and speed comparisons are unreliable")


async def test_status_key_disabled(bats, fake_openrouter):
    fake_openrouter.key_detail["hash-gateway"]["disabled"] = True
    assert await one_warning(bats) == "the inference key rapidselector-gateway is disabled: every model call fails"


async def test_status_team_above_80(bats, fake_litellm):
    fake_litellm.teams["team-production"]["spend"] = 19.3
    assert await one_warning(bats) == "team-production's budget is 241% spent ($19.30 of $8.00)"


async def test_status_global_above_80(bats, fake_litellm):
    fake_litellm.global_row["spend"] = 26
    assert await one_warning(bats) == "the global budget is 81% spent ($26.00 of $32.00)"


async def test_status_reset_not_aligned(bats, fake_litellm):
    fake_litellm.global_row["budget_reset_at"] = "2026-11-30T00:00:00Z"
    assert await one_warning(bats) == ("the global budget resets on 2026-11-30T00:00:00Z, OpenRouter's key limit on "
                                       "2026-12-01")


async def test_status_key_limit_not_monthly(bats, fake_openrouter):
    fake_openrouter.key_detail["hash-gateway"]["limit_reset"] = "weekly"
    assert await one_warning(bats) == "the inference key's limit resets weekly, not monthly like the gateway's budgets"


async def test_status_management_key_expiry(bats, fake_openrouter):
    fake_openrouter.current_key["expires_at"] = "2026-12-01T00:00:00Z"
    assert await one_warning(bats) == ("the management key expires in 15 days (2026-12-01): make a new one in "
                                       "OpenRouter's dashboard")
    fake_openrouter.current_key["expires_at"] = "2026-11-01T00:00:00Z"
    assert await one_warning(bats) == ("the management key expired on 2026-11-01: make a new one in OpenRouter's "
                                       "dashboard")


async def test_status_expiry_from_the_setting(bats, fake_openrouter):
    from datetime import date

    fake_openrouter.current_key["expires_at"] = None
    s = load_snapshot()
    save_snapshot(s.replace(management_key_expires=date(2026, 12, 1)))
    assert "expires in 15 days" in await one_warning(bats)
    save_snapshot(s)
    assert (await checks.run_status(bats)).data["management_key_days_left"] is None


async def test_status_not_set_up_without_a_management_key(bats, env, fake_litellm):
    from app.services.openrouter import OpenRouterClient

    orc = OpenRouterClient("https://openrouter.test/api/v1", None)
    ctx = dataclasses.replace(bats, openrouter=orc)
    run = await checks.run_status(ctx)
    assert run.ok and run.data["not_set_up"] is True and run.data["warnings"] == []
    assert run.data["balance_usd"] is None and run.data["key"] is None
    assert D(run.data["gateway"]["spend_usd"]) == D("0.75")


async def test_status_figure_not_permitted(bats, fake_openrouter):
    fake_openrouter.status_for["/api/v1/credits"] = 403
    run = await checks.run_status(bats)
    assert run.data["warnings"] == ["The management key cannot read the balance: fake refusal 403"]
    assert run.data["unreadable"] == [{"figure": "balance", "detail": "fake refusal 403"}]
    assert run.data["balance_usd"] is None


async def test_status_rule_8_unreadable(bats, fake_openrouter):
    fake_openrouter.status_for["/api/v1/keys"] = 403
    run = await checks.run_status(bats)
    assert run.data["warnings"] == [
        "The management key cannot read the inference key: fake refusal 403",
        "The global budget could not be checked against the inference key's limit: fake refusal 403"]


async def test_status_rule_8_above_the_limit(bats, fake_openrouter):
    fake_openrouter.key_detail["hash-gateway"]["limit"] = 5
    assert "The global budget is above the inference key's limit of $5." in (await checks.run_status(bats)).data["warnings"]


async def test_status_inference_key_not_found(bats, fake_openrouter):
    fake_openrouter.keys = [k for k in fake_openrouter.keys if k["name"] != "rapidselector-gateway"]
    run = await checks.run_status(bats)
    assert run.data["warnings"] == [
        "no key named rapidselector-gateway in OpenRouter's key list",
        "The global budget could not be checked against the inference key's limit: no key named "
        "rapidselector-gateway in OpenRouter's key list"]


async def test_status_unknown_keys(bats, fake_litellm, settings):
    from app.services.litellm import key_hash

    fake_litellm.keys = {
        key_hash(settings.key_open_webui): {"token": key_hash(settings.key_open_webui), "key_alias": "key-open-webui"},
        "aa" * 32: {"token": "aa" * 32, "key_alias": "key-node-red", "team_id": "team-production"},
        "bb" * 32: {"token": "bb" * 32, "key_alias": None, "team_id": None},
    }
    run = await checks.run_status(bats)
    assert run.data["unknown_keys"] == [{"hash": "aa" * 32, "alias": "key-node-red", "team_id": "team-production"},
                                        {"hash": "bb" * 32, "alias": None, "team_id": None}]
    assert run.data["warnings"] == ["Unknown key key-node-red in LiteLLM.", "Unknown key bbbbbbbb in LiteLLM."]


async def test_status_knows_keys_by_hash_not_by_name(bats, fake_litellm, settings):
    # Review: an old key named like a client (key-open-webui, a script's key-opencode) is still unknown, so it
    # can be deleted at the switch; an added client's key is known by the hash stored when it was made.
    from app.services.litellm import key_hash
    from app.services.snapshot import ClientSpec, load_snapshot, save_snapshot

    s = load_snapshot()
    save_snapshot(s.replace(clients=s.clients + (ClientSpec(name="opencode", team="production", budget=1, rpm=30,
                                                            tpm=1000, models=("vmodel-coding",), builtin=False,
                                                            key_hash="cc" * 32),)))
    fake_litellm.keys = {
        key_hash(settings.key_system_tests): {"token": key_hash(settings.key_system_tests), "key_alias": "key-system-tests"},
        "dd" * 32: {"token": "dd" * 32, "key_alias": "key-open-webui", "team_id": "team-production"},
        "cc" * 32: {"token": "cc" * 32, "key_alias": "key-opencode", "team_id": "team-production"},
        "ee" * 32: {"token": "ee" * 32, "key_alias": "key-opencode", "team_id": "team-production"},
    }
    run = await checks.run_status(bats)
    assert [k["hash"] for k in run.data["unknown_keys"]] == ["dd" * 32, "ee" * 32]


async def test_restart_needed(bats, fake_litellm, seeded):
    await apply(bats, seeded)
    fake_litellm.models = model_info(seeded)
    run = await checks.run_status(bats)
    assert run.data["restart_needed"] is False
    old = load_snapshot()
    m = old.model("kimi-k3@deepinfra").replace(input_price=usd("0.000003"))
    fake_litellm.models = model_info(old.replace(models=old.models[:-1] + (m,)))
    run = await checks.run_status(bats)
    assert run.data["restart_needed"] and "Restart needed: the gateway runs an older configuration." in run.data["warnings"]


async def test_restart_needed_for_budget_and_retention(bats, fake_litellm, seeded):
    await apply(bats, seeded)
    fake_litellm.models = model_info(seeded)
    fake_litellm.max_budget = D(12)
    assert (await checks.run_status(bats)).data["restart_needed"]
    fake_litellm.max_budget, fake_litellm.retention = D(10), "30d"
    assert (await checks.run_status(bats)).data["restart_needed"]


async def test_no_restart_before_the_first_apply(bats):
    assert (await checks.run_status(bats)).data["restart_needed"] is False


async def test_status_gateway_down(ctx, seeded, fake_litellm):
    fake_litellm.down = True
    run = await checks.run_status(ctx)
    assert not run.ok and run.data["unreachable"] == ["gateway"]
    assert [w.text for w in checks.warnings(ctx.clock())] == [
        "The status check could not reach the gateway at 2026-12-06 19:04 UTC."]


async def test_status_management_down(bats, fake_openrouter):
    fake_openrouter.down = True
    run = await checks.run_status(bats)
    assert not run.ok and run.data["unreachable"] == ["management"]
    assert run.data["warnings"] == []


# Prices.

async def test_prices_ok(ctx, seeded):
    run = await checks.run_prices(ctx)
    assert run.ok and {r["verdict"] for r in run.data["rows"]} == {"ok"} and len(run.data["rows"]) == 7


async def test_prices_store_output_limit_and_levels(ctx, seeded):
    await checks.run_prices(ctx)
    kimi = load_snapshot().model("kimi-k3@deepinfra")
    assert kimi.max_output == 943718 and kimi.effort_levels == ("max", "high", "low", "none")


async def test_prices_drift_gives_update_price(ctx, seeded, fake_openrouter):
    fake_openrouter.drift_price("moonshotai/kimi-k3", "deepinfra/mxfp4", prompt="0.000003")
    run = await checks.run_prices(ctx)
    assert not run.ok
    [w] = checks.warnings(ctx.clock())
    assert (w.kind, w.action) == ("error", "update-price:kimi-k3@deepinfra")
    assert w.text == ("kimi-k3@deepinfra (deepinfra/mxfp4): price is now 0.000003 / 0.00001425 per token, "
                      "configured 0.00000285 / 0.00001425")
    metrics = render_metrics(None, run, None)
    assert 'rapidselector_price_mismatch{model="kimi-k3@deepinfra"} 1\n' in metrics
    assert metrics.count("rapidselector_price_mismatch{") == len(load_snapshot().models) and metrics.count("} 1\n") == 1


async def test_prices_endpoint_gone(ctx, seeded, fake_openrouter):
    fake_openrouter.remove_endpoint("moonshotai/kimi-k3", "deepinfra/mxfp4")
    await checks.run_prices(ctx)
    [w] = checks.warnings(ctx.clock())
    assert w.text == ("kimi-k3@deepinfra (deepinfra/mxfp4): no zero data retention endpoint deepinfra/mxfp4 for "
                      "moonshotai/kimi-k3") and w.action is None


async def test_prices_openrouter_down(ctx, seeded, fake_openrouter):
    fake_openrouter.down = True
    run = await checks.run_prices(ctx)
    assert not run.ok and run.error == "openrouter unreachable: ConnectError"
    assert [w.text for w in checks.warnings(ctx.clock())] == [
        "The price check could not reach OpenRouter at 2026-12-06 19:04 UTC."]
    assert "price_mismatch" not in render_metrics(None, run, None)


# Reconciliation, as the former tests/ops-logic.bats.

C2 = {"2026-11-06": {"openai/gpt-oss-120b": "0.001018", "qwen/qwen3.8-2.4t-a95b": "5.10"},
      "2026-11-05": {"openai/gpt-oss-120b": "0.000020", "meta-llama/llama-3.2-1b-instruct": "0.000001"}}


def gateway_page(days, has_more=False):
    page = fixture("gateway-daily-activity.json")
    template = page["results"][0]
    metric = next(iter(template["breakdown"]["models"].values()))
    page["metadata"]["has_more"] = has_more
    page["results"] = [
        dict(template, date=day, breakdown=dict(template["breakdown"], models={
            f"openrouter/{m}": dict(metric, metrics=dict(metric["metrics"], spend=float(s))) for m, s in models.items()}))
        for day, models in days.items()]
    return page


@pytest.fixture
def nov_8(ctx):
    return dataclasses.replace(ctx, clock=lambda: datetime(2026, 11, 8, 3, 0, tzinfo=timezone.utc))


async def test_reconcile_two_hosts_meet(nov_8, seeded, fake_litellm, fake_openrouter):
    fake_litellm.activity_pages = [gateway_page(C2)]
    run = await checks.run_reconcile(nov_8)
    d = run.data
    line = next(x for x in d["lines"] if (x["day"], x["model"]) == ("2026-11-06", "openai/gpt-oss-120b"))
    assert (D(line["gateway_usd"]), D(line["openrouter_usd"]), D(line["diff_usd"]), line["flagged"]) == (
        D("0.001018"), D("0.001014"), D("0.000004"), False)
    assert run.ok and d["flagged"] == 0 and d["days"] == 7 and d["first"] == "2026-11-01" and d["last"] == "2026-11-07"
    assert [f"{x['day']} {x['model']}" for x in d["lines"]] == [
        "2026-11-06 openai/gpt-oss-120b", "2026-11-06 qwen/qwen3.8-2.4t-a95b",
        "2026-11-05 meta-llama/llama-3.2-1b-instruct", "2026-11-05 openai/gpt-oss-120b"]
    assert [x["day"] for x in d["day_totals"]] == ["2026-11-06", "2026-11-05"]
    assert (D(d["day_totals"][0]["gateway_usd"]), D(d["day_totals"][0]["openrouter_usd"])) == (
        D("5.101018"), D("5.101014"))
    assert "api_key_hash=hash-gateway" in str(fake_openrouter.requests[-1].url)


async def test_reconcile_large_difference_flagged(nov_8, seeded, fake_litellm, fake_openrouter):
    fake_litellm.activity_pages = [gateway_page(C2)]
    for row in fake_openrouter.activity:
        if row["model"] == "qwen/qwen3.8-2.4t-a95b":
            row["usage"] = 4.80
    run = await checks.run_reconcile(nov_8)
    assert not run.ok and run.data["flagged"] == 1 and D(run.data["max_abs_diff_usd"]) == D("0.3")
    [w] = checks.warnings(nov_8.clock())
    assert w.text == ("Reconciliation: 1 line differs between the gateway and OpenRouter by more than $0.05 or 5%, "
                      "the largest by $0.30.")


async def test_reconcile_under_the_floor(nov_8, seeded, fake_litellm):
    fake_litellm.activity_pages = [gateway_page({"2026-11-04": {"openai/gpt-oss-20b": "0.04"}})]
    run = await checks.run_reconcile(nov_8)
    line = next(x for x in run.data["lines"] if x["model"] == "openai/gpt-oss-20b")
    assert (D(line["gateway_usd"]), D(line["openrouter_usd"]), line["flagged"]) == (D("0.04"), 0, False)


async def test_reconcile_every_page_and_window(nov_8, seeded, fake_litellm):
    page1 = gateway_page({"2026-11-06": {"mistralai/mistral-small-3.2-24b-instruct": "0.000035"},
                          "2026-10-31": {"openai/gpt-oss-120b": "1"}}, has_more=True)
    fake_litellm.activity_pages = [page1, gateway_page({"2026-11-06": {"mistralai/mistral-small-3.2-24b-instruct":
                                                                       "0.000035"}})]
    run = await checks.run_reconcile(nov_8)
    line = next(x for x in run.data["lines"] if x["model"] == "mistralai/mistral-small-3.2-24b-instruct")
    assert D(line["gateway_usd"]) == D("0.00007")
    assert sorted({x["day"] for x in run.data["lines"]}) == ["2026-11-05", "2026-11-06"]


async def test_reconcile_not_set_up(nov_8, seeded):
    from app.services.openrouter import OpenRouterClient

    ctx = dataclasses.replace(nov_8, openrouter=OpenRouterClient("https://openrouter.test/api/v1", None))
    run = await checks.run_reconcile(ctx)
    assert run.ok and run.data == {"not_set_up": True}


async def test_reconcile_gateway_down(nov_8, seeded, fake_litellm):
    fake_litellm.down = True
    run = await checks.run_reconcile(nov_8)
    assert not run.ok and run.error == "gateway unreachable: ConnectError"
    assert [w.text for w in checks.warnings(nov_8.clock())] == [
        "The reconciliation could not reach the gateway at 2026-11-08 03:00 UTC."]


async def test_reconcile_key_not_readable(nov_8, seeded, fake_openrouter):
    fake_openrouter.status_for["/api/v1/activity"] = 403
    run = await checks.run_reconcile(nov_8)
    assert not run.ok and run.error == "the management key cannot read the activity: fake refusal 403"
    assert [w.text for w in checks.warnings(nov_8.clock())] == [
        "The management key cannot read the activity: fake refusal 403"]


# The warnings list.

async def test_warnings_not_fully_applied(ctx, seeded):
    State.put("apply_missing", ["key-open-webui not applied: gateway unreachable: ConnectError"])
    [w] = checks.warnings(ctx.clock())
    assert (w.kind, w.action) == ("error", "apply-again")
    assert w.text == "Not fully applied: key-open-webui not applied: gateway unreachable: ConnectError"


async def test_warnings_restart_and_unknown_key_actions(bats, fake_litellm, seeded):
    await apply(bats, seeded)
    fake_litellm.keys["aa" * 32] = {"token": "aa" * 32, "key_alias": "key-node-red"}
    await checks.run_status(bats)
    ws = {w.text: w for w in checks.warnings(bats.clock())}
    assert ws["Restart needed: the gateway runs an older configuration."].action == "copy-restart"
    assert ws["Unknown key key-node-red in LiteLLM."].action == "delete-key:" + "aa" * 32


async def test_warnings_title_model(ctx, seeded):
    s = load_snapshot()
    simple = s.model("vmodel-simple-chat").replace(input_price=usd("0.000001"))
    save_snapshot(s.replace(models=tuple(simple if m.name == simple.name else m for m in s.models)))
    [w] = checks.warnings(ctx.clock())
    assert w.kind == "due" and w.text == ("vmodel-simple-chat is dearer than vmodel-advanced-chat: Open WebUI's "
                                          "titles no longer use the cheaper model.")


async def test_no_warnings_on_a_fresh_start(ctx, seeded):
    assert checks.warnings(ctx.clock()) == []


async def test_reconcile_inference_key_not_found(nov_8, seeded, fake_openrouter):
    fake_openrouter.keys = []
    run = await checks.run_reconcile(nov_8)
    assert not run.ok and [w.text for w in checks.warnings(nov_8.clock())] == [
        "no key named rapidselector-gateway in OpenRouter's key list"]


async def test_status_before_the_first_apply(ctx, seeded):
    """LiteLLM has no teams yet: they are left out, not an error."""
    run = await checks.run_status(ctx)
    assert run.data["unreachable"] == [] and run.data["teams"] == []
    assert run.data["warnings"] == []


async def test_status_gateway_refuses(ctx, seeded, fake_litellm):
    fake_litellm.status_for["/team/info"] = 401
    run = await checks.run_status(ctx)
    assert not run.ok and run.data["unreachable"] == ["gateway"]
    assert run.error == "gateway unreachable: the gateway refused (401): fake refusal 401"


def test_only_the_last_runs_of_each_check_are_kept(db):
    from datetime import timedelta

    from app.storage.models import CheckRun
    start = datetime(2026, 11, 15, tzinfo=timezone.utc)
    checks._store("prices", start, {}, True)
    for i in range(checks.KEEP_RUNS + 5):
        checks._store("status", start + timedelta(minutes=15 * i), {"i": i}, True)
    status = CheckRun.select().where(CheckRun.check == "status")
    assert status.count() == checks.KEEP_RUNS
    assert min(r.data["i"] for r in status) == 5
    assert checks.latest("status").data["i"] == checks.KEEP_RUNS + 4
    assert CheckRun.select().where(CheckRun.check == "prices").count() == 1


def test_forget_an_unknown_key_a_newer_status_check_no_longer_lists(db):
    # The delete waits on LiteLLM; a scheduled status check may store a run without the key meanwhile.
    data = {"unknown_keys": [], "warnings": ["Restart needed: the gateway runs an older configuration."],
            "kinds": ["due"], "unreachable": []}
    run = CheckRun.create(check="status", ran_at=datetime(2026, 12, 8, tzinfo=timezone.utc), ok=False, data=data)
    checks.forget_unknown_key("ab" * 32)
    assert CheckRun.get_by_id(run.id).data == data and not CheckRun.get_by_id(run.id).ok
