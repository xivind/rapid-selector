from decimal import Decimal

import pytest

from app.errors import Problem
from app.money import usd
from app.services.rules import (
    check_budget_text, check_client_budget, check_client_name, check_delete_client, check_effort, check_limit_text,
    check_max_tokens_text, check_model_endpoint_free, check_model_host_name, check_remove_host, check_remove_model,
    check_snapshot, check_team_budget, check_vmodel_name, rule_global_fits_key_limit,
)
from app.services.snapshot import ClientSpec


@pytest.fixture
def base(seeded):
    return seeded


def client(name, budget, team="production", models=("vmodel-coding",), **kw):
    return ClientSpec(name=name, team=team, budget=usd(budget), rpm=kw.get("rpm", 30), tpm=kw.get("tpm", 1000),
                      models=frozenset(models), builtin=False)


def with_clients(s, specs):
    return s.replace(clients=tuple(client(n, b) for n, b in specs))


def messages(problems):
    return [p.message for p in problems]


def test_seeded_configuration_passes(base):
    assert check_snapshot(base) == []


# Offline rules on the whole configuration.

def test_rule_4_allowed_hosts(base):
    m = base.model("kimi-k3@deepinfra").replace(endpoint="together")
    s = base.replace(models=base.models[:-1] + (m,))
    assert messages(check_snapshot(s)) == ["Host together is not an allowed host."]


def test_rule_5_prices_above_zero(base):
    m = base.model("vmodel-coding").replace(output_price=usd(0))
    s = base.replace(models=tuple(m if x.name == m.name else x for x in base.models))
    assert messages(check_snapshot(s)) == ["vmodel-coding: prices must be above zero."]


def test_rule_5_cache_price_above_zero_when_set(base):
    m = base.model("vmodel-coding").replace(cache_read_price=usd(0))
    s = base.replace(models=tuple(m if x.name == m.name else x for x in base.models))
    assert messages(check_snapshot(s)) == ["vmodel-coding: prices must be above zero."]


def test_rule_7_max_tokens(base):
    m = base.model("vmodel-coding").replace(max_tokens=0)
    s = base.replace(models=tuple(m if x.name == m.name else x for x in base.models))
    assert messages(check_snapshot(s)) == ["vmodel-coding: max tokens must be a whole number above zero."]


def test_rule_8_global_fits_key_limit():
    assert rule_global_fits_key_limit(usd(10), usd(35)) == []
    assert rule_global_fits_key_limit(usd(35), usd(35)) == []
    assert rule_global_fits_key_limit(usd(10), None) == []
    assert messages(rule_global_fits_key_limit(usd(36), usd(35))) == [
        "The global budget is above the inference key's limit of $35."]


def test_rule_9_teams_fit_global(base):
    assert check_snapshot(base.replace(global_budget=usd(8))) == []
    assert messages(check_snapshot(base.replace(global_budget=usd("7.5")))) == [
        "The teams' budgets add up to $8, more than $7.50."]


def test_rule_10_clients_fit_their_team(base):
    s = base.replace(clients=base.clients + (client("opencode", "4"),))
    assert check_snapshot(s) == []
    s = base.replace(clients=base.clients + (client("opencode", "4.01"),))
    assert messages(check_snapshot(s)) == ["Team production's clients add up to $6.01, more than $6."]


def test_rule_11_production_calls_virtual_models_only(base):
    s = base.replace(clients=base.clients + (client("opencode", "1", models=("vmodel-coding", "kimi-k3@deepinfra")),))
    assert messages(check_snapshot(s)) == ["opencode: production clients call virtual models only."]


def test_rule_11_at_least_one_model(base):
    s = base.replace(clients=base.clients + (client("opencode", "1", models=()),))
    assert messages(check_snapshot(s)) == ["Pick at least one virtual model."]


def test_rule_11_experiments_may_call_all(base):
    s = base.replace(clients=base.clients + (client("bench", "1", team="experiments", models=()),))
    assert check_snapshot(s) == []


def test_unknown_model_in_a_client(base):
    s = base.replace(clients=base.clients + (client("opencode", "1", models=("vmodel-gone",)),))
    assert messages(check_snapshot(s)) == ["opencode: vmodel-gone is not a name."]


def test_defaults_present(base):
    s = base.replace(models=tuple(m for m in base.models if m.name != "vmodel-coding"))
    assert "The default virtual model vmodel-coding is missing." in messages(check_snapshot(s))


def test_names_well_formed_and_unique(base):
    kimi = base.model("kimi-k3@deepinfra")
    s = base.replace(models=base.models + (kimi.replace(endpoint="coreweave/fp8"),))
    assert messages(check_snapshot(s)) == ["kimi-k3@deepinfra is there twice."]
    s = base.replace(models=base.models + (kimi.replace(name="Kimi@deepinfra", endpoint="coreweave/fp8"),))
    assert messages(check_snapshot(s)) == ["Kimi@deepinfra is not a well-formed name."]
    v = base.model("vmodel-coding")
    s = base.replace(models=base.models + (v.replace(name="coding", default=False),))
    assert messages(check_snapshot(s)) == ["coding is not a well-formed name."]


def test_one_name_per_model_and_host(base):
    kimi = base.model("kimi-k3@deepinfra")
    s = base.replace(models=base.models + (kimi.replace(name="kimi-again@deepinfra"),))
    assert messages(check_snapshot(s)) == [
        "moonshotai/kimi-k3 on deepinfra/mxfp4 has two names: kimi-k3@deepinfra, kimi-again@deepinfra."]
    # several virtual models may point to the same model and endpoint
    v = base.model("vmodel-coding")
    s = base.replace(models=base.models + (v.replace(name="vmodel-coding-2", default=False),))
    assert check_snapshot(s) == []


def test_budgets_add_up_exactly(base):  # Review Focus 1
    s = base.replace(team_budgets={"production": usd("0.3"), "experiments": usd(0)}, clients=())
    s = with_clients(s, [("a", "0.1"), ("b", "0.2")])
    assert check_snapshot(s) == []


# Field checks for forms.

def test_field_vmodel_name(base):
    assert check_vmodel_name("coding-2", base) == []
    assert check_vmodel_name("Coding!", base)[0] == Problem("name", "Lowercase letters, digits and - only.")
    assert messages(check_vmodel_name("", base)) == ["Lowercase letters, digits and - only."]
    assert messages(check_vmodel_name("coding", base)) == ["That name is taken."]


def test_vmodel_name_prefix_enforced(base):
    assert check_vmodel_name("Coding!", base)[0].field == "name"
    assert check_vmodel_name("coding-2", base) == []


def test_field_model_host_name(base):
    assert check_model_host_name("qwen3-8b@deepinfra", base) == []
    assert check_model_host_name("deepseek-v4.1-flash@deepinfra", base) == []
    for bad in ("Qwen3@deepinfra", "qwen_3@deepinfra", "qwen@deep@infra", "qwen@deep.infra", "qwen"):
        assert messages(check_model_host_name(bad, base)) == [
            "Lowercase letters, digits, . and -, and one @, as model@host."]
    assert messages(check_model_host_name("kimi-k3@deepinfra", base)) == ["That name is taken."]


def test_model_host_name_cannot_start_vmodel(base):
    assert check_model_host_name("vmodel-x@deepinfra", base) == [
        Problem("name", "Only virtual models start with vmodel-.")]


def test_field_model_endpoint_free(base):
    assert check_model_endpoint_free("moonshotai/kimi-k3", "together", base) == []
    assert messages(check_model_endpoint_free("moonshotai/kimi-k3", "deepinfra/mxfp4", base)) == [
        "moonshotai/kimi-k3 on deepinfra/mxfp4 already has a name: kimi-k3@deepinfra."]


def test_field_client_name(base):
    assert check_client_name("node-red", base) == []
    assert messages(check_client_name("Node Red", base)) == ["Lowercase letters, digits and - only."]
    assert messages(check_client_name("open-webui", base)) == ["That is a built-in client's name."]
    s = base.replace(clients=base.clients + (client("opencode", "1"),))
    assert messages(check_client_name("opencode", s)) == ["That name is taken."]


@pytest.mark.parametrize("text, value", [("2", Decimal(2)), ("0", Decimal(0)), (" 2.50 ", Decimal("2.50"))])
def test_field_budget_ok(text, value):
    assert check_budget_text(text) == (value, [])


@pytest.mark.parametrize("text", ["", "-1", "abc", "1e3", "NaN", "inf", "$2"])
def test_field_budget_refused(text):
    assert check_budget_text(text) == (None, [Problem("budget", "A number of USD, at least 0.")])


def test_field_limit():
    assert check_limit_text("30", required=True) == (30, [])
    assert check_limit_text("", required=False) == (None, [])
    assert check_limit_text("", required=True) == (None, [Problem("limit", "Required for added clients.")])
    for bad in ("0", "-3", "2.5", "x"):
        assert check_limit_text(bad, required=False) == (None, [Problem("limit", "A whole number above zero.")])
    assert check_limit_text("x", required=False, field="rpm")[1][0].field == "rpm"


def test_field_max_tokens():
    assert check_max_tokens_text("8192", 943718) == (8192, [])
    assert check_max_tokens_text("8192", None) == (8192, [])
    assert check_max_tokens_text("0", None) == (None, [Problem("max_tokens", "A whole number above zero.")])
    assert check_max_tokens_text("16384", 8192) == (
        None, [Problem("max_tokens", "At most 8192, this endpoint's output limit.")])


def test_field_effort():
    levels = ("max", "high", "low", "none")
    assert check_effort(None, levels, True) == []
    assert check_effort("", levels, True) == []
    assert check_effort("high", levels, True) == []
    assert check_effort("medium", levels, True) == [Problem("effort", "Not a level this model accepts.")]
    assert check_effort("high", (), False) == [Problem("effort", "This model doesn't reason.")]


def test_field_team_budget(base):
    assert check_team_budget("production", usd(8), base) == []
    assert check_team_budget("production", usd("8.01"), base) == [
        Problem("budget", "The global budget has $8 left of $10.")]


def test_budget_filling_team_exactly_is_allowed(base):
    assert check_client_budget("production", usd(4), base) == []


def test_budget_message_without_who(base):
    s = base.replace(clients=base.clients + (client("opencode", "3"),))
    [p] = check_client_budget("production", usd(2), s)
    assert p == Problem("budget", "Team production has $1 left of $6.")
    assert "open" not in p.message.lower()


def test_client_budget_leaves_out_the_client_edited(base):
    assert check_client_budget("production", usd(6), base, editing="open-webui") == []


def test_remove_host_in_use(base):
    assert check_remove_host("together", base) == []
    assert check_remove_host("deepinfra", base) == [Problem("allowed_hosts", (
        "Pinned to deepinfra: vmodel-simple-agent, vmodel-advanced-agent, vmodel-simple-chat, "
        "vmodel-advanced-chat, vmodel-coding, kimi-k3@deepinfra."))]


def test_remove_model(base):
    assert check_remove_model("kimi-k3@deepinfra", base) == []
    assert messages(check_remove_model("vmodel-coding", base)) == ["A default virtual model cannot be removed."]
    added = base.model("vmodel-coding").replace(name="vmodel-coding-2", default=False)
    s = base.replace(models=base.models + (added,))
    assert check_remove_model("vmodel-coding-2", s) == []
    s = s.replace(clients=s.clients + (client("opencode", "1", models=("vmodel-coding-2",)),
                                       client("node-red", "1", models=("vmodel-coding-2",))))
    assert messages(check_remove_model("vmodel-coding-2", s)) == ["Still called by opencode, node-red."]


def test_delete_client(base):
    s = base.replace(clients=base.clients + (client("opencode", "1"),))
    assert check_delete_client("opencode", s) == []
    assert messages(check_delete_client("open-webui", s)) == ["A built-in client cannot be deleted."]
