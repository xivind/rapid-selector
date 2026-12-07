from datetime import date

import pytest

from app.errors import Refused
from app.money import usd
from app.services import config
from app.services.snapshot import load_snapshot

pytestmark = pytest.mark.anyio


def messages(e):
    return [p.message for p in e.value.problems]


async def test_edit_budgets(ctx, seeded):
    await config.edit_budgets(ctx, "12", "8", "3")
    s = load_snapshot()
    assert (s.global_budget, s.team_budgets) == (usd(12), {"production": usd(8), "experiments": usd(3)})


async def test_edit_budgets_rule_8(ctx, seeded):  # the fake key's limit is $35
    with pytest.raises(Refused) as e:
        await config.edit_budgets(ctx, "36", "6", "2")
    assert messages(e) == ["The global budget is above the inference key's limit of $35."]


async def test_edit_budgets_limit_unreadable_is_allowed(ctx, seeded, fake_openrouter):
    fake_openrouter.status_for["/api/v1/keys"] = 403
    await config.edit_budgets(ctx, "36", "6", "2")
    assert load_snapshot().global_budget == usd(36)


async def test_edit_budgets_rules_9_and_10(ctx, seeded):
    with pytest.raises(Refused) as e:
        await config.edit_budgets(ctx, "7", "6", "2")
    assert messages(e) == ["The teams' budgets add up to $8, more than $7."]
    with pytest.raises(Refused) as e:
        await config.edit_budgets(ctx, "10", "1", "2")
    assert messages(e) == ["Team production's clients add up to $2, more than $1."]


async def test_edit_budgets_bad_text(ctx, seeded):
    with pytest.raises(Refused) as e:
        await config.edit_budgets(ctx, "x", "6", "-1")
    assert [p.field for p in e.value.problems] == ["global_budget", "experiments_budget"]


def settings_args(**kw):
    return dict(allowed_hosts_text="coreweave deepinfra", default_max_tokens_text="8192", retention_text="90",
                inference_key_name="rapidselector-gateway", management_key_expires_text="", metrics_enabled=False) | kw


async def test_edit_settings(ctx, seeded):
    await config.edit_settings(ctx, **settings_args(allowed_hosts_text=" deepinfra coreweave together ",
                                                    default_max_tokens_text="4096", retention_text="30",
                                                    management_key_expires_text="2027-11-07", metrics_enabled=True))
    s = load_snapshot()
    assert s.allowed_hosts == ("deepinfra", "coreweave", "together")
    assert (s.default_max_tokens, s.retention_days, s.management_key_expires, s.metrics_enabled) == (
        4096, 30, date(2027, 11, 7), True)


async def test_new_inference_key_name_rechecks_rule_8(ctx, seeded, fake_openrouter):
    fake_openrouter.key_detail["hash-other"]["limit"] = 5
    with pytest.raises(Refused) as e:
        await config.edit_settings(ctx, **settings_args(inference_key_name="other"))
    assert [(p.field, p.message) for p in e.value.problems] == [
        ("inference_key_name", "The global budget is above the inference key's limit of $5.")]
    assert load_snapshot().inference_key_name == "rapidselector-gateway"


async def test_removing_a_host_in_use(ctx, seeded):
    with pytest.raises(Refused) as e:
        await config.edit_settings(ctx, **settings_args(allowed_hosts_text="deepinfra"))
    assert messages(e) == ["Pinned to coreweave: gpt-oss-120b@coreweave."]


async def test_edit_settings_bad_values(ctx, seeded):
    with pytest.raises(Refused) as e:
        await config.edit_settings(ctx, **settings_args(allowed_hosts_text="Deep_Infra", default_max_tokens_text="0",
                                                        retention_text="x", inference_key_name=" ",
                                                        management_key_expires_text="next year"))
    assert [(p.field, p.message) for p in e.value.problems] == [
        ("allowed_hosts", "Host names: lowercase letters, digits and - only."),
        ("default_max_tokens", "A whole number above zero."),
        ("retention_days", "A whole number above zero."),
        ("inference_key_name", "The name of the gateway's key on OpenRouter."),
        ("management_key_expires", "A date as YYYY-MM-DD, or empty."),
    ]
