import asyncio
import logging
from datetime import datetime, timezone

import pytest

from app.errors import Refused, Unreachable
from app.money import usd
from app.services import clients
from app.services.apply import apply
from app.services.litellm import key_hash
from app.services.snapshot import load_snapshot
from app.storage.models import CheckRun, ClientRow, State

pytestmark = pytest.mark.anyio


def messages(e):
    return [p.message for p in e.value.problems]


@pytest.fixture
async def applied(ctx, seeded):
    await apply(ctx, seeded)
    return load_snapshot()


async def new(ctx, name="home-assistant", **kw):
    args = dict(name=name, team="production", budget_text="1", rpm_text="30", tpm_text="100000",
                models=["vmodel-simple-agent"]) | kw
    return await clients.new_client(ctx, **args)


async def test_new_client(ctx, applied, fake_litellm):
    key = await new(ctx)
    assert key.name == "home-assistant" and key.key_value.startswith("sk-") and len(key.key_value) > 40
    assert key.summary == "Team production · vmodel-simple-agent · $1 a month · 30 requests and 100,000 tokens a minute"
    row = ClientRow.get(ClientRow.name == "home-assistant")
    assert row.key_hash == key_hash(key.key_value)
    assert key.key_value not in str(row.__data__)
    stored = fake_litellm.keys[key_hash(key.key_value)]
    assert stored["key_alias"] == "key-home-assistant" and stored["rpm_limit"] == 30
    c = load_snapshot().client("home-assistant")
    assert (c.budget, c.rpm, c.tpm, c.models, c.builtin) == (usd(1), 30, 100000, frozenset({"vmodel-simple-agent"}), False)


async def test_new_experiments_client_summary(ctx, applied):
    key = await new(ctx, name="bench", team="experiments", models=[])
    assert key.summary == "Team experiments · all models · $1 a month · 30 requests and 100,000 tokens a minute"


async def test_new_client_before_first_apply(ctx, seeded, fake_litellm):
    with pytest.raises(Refused) as e:
        await new(ctx)
    assert messages(e) == ["Apply the configuration first."] and fake_litellm.requests == []


async def test_gateway_down_saves_nothing(ctx, applied, fake_litellm):
    fake_litellm.down = True
    with pytest.raises(Unreachable):
        await new(ctx)
    assert not ClientRow.select().where(ClientRow.name == "home-assistant").exists()


async def test_double_submit(ctx, applied, fake_litellm):  # Review Focus 2
    before = len(fake_litellm.keys)
    results = await asyncio.gather(new(ctx), new(ctx), return_exceptions=True)
    keys = [r for r in results if isinstance(r, clients.NewKey)]
    refused = [r for r in results if isinstance(r, Refused)]
    assert len(keys) == 1 and len(refused) == 1
    assert [p.message for p in refused[0].problems] == ["That name is taken."]
    assert len(fake_litellm.keys) == before + 1


async def test_limits_required(ctx, applied):
    with pytest.raises(Refused) as e:
        await new(ctx, rpm_text="", tpm_text="")
    assert [(p.field, p.message) for p in e.value.problems] == [
        ("rpm", "Required for added clients."), ("tpm", "Required for added clients.")]


async def test_production_needs_a_virtual_model(ctx, applied):
    with pytest.raises(Refused) as e:
        await new(ctx, models=[])
    assert messages(e) == ["Pick at least one virtual model."]
    with pytest.raises(Refused) as e:
        await new(ctx, models=["kimi-k3@deepinfra"])
    assert messages(e) == ["Production clients call virtual models only."]


async def test_bad_team_and_name(ctx, applied):
    with pytest.raises(Refused) as e:
        await new(ctx, name="Home Assistant", team="staging", budget_text="x")
    assert [p.field for p in e.value.problems] == ["name", "team", "budget"]


async def test_budget_not_fitting(ctx, applied):
    await new(ctx, budget_text="3")
    with pytest.raises(Refused) as e:
        await new(ctx, name="node-red", budget_text="2")
    assert messages(e) == ["Team production has $1 left of $6."]


async def test_key_value_never_logged(ctx, applied, caplog):
    caplog.set_level(logging.DEBUG)
    key = await new(ctx)
    assert key.key_value not in caplog.text


async def test_edit_client(ctx, applied, fake_litellm):
    key = await new(ctx)
    await clients.edit_client(ctx, "home-assistant", budget_text="2", rpm_text="10", tpm_text="5000",
                              models=["vmodel-simple-agent", "vmodel-coding"])
    c = load_snapshot().client("home-assistant")
    assert (c.budget, c.rpm, c.tpm) == (usd(2), 10, 5000) and c.models == {"vmodel-simple-agent", "vmodel-coding"}
    assert fake_litellm.keys[key_hash(key.key_value)]["max_budget"] == 2


async def test_edit_builtin_keeps_fixed_models(ctx, applied):
    await clients.edit_client(ctx, "open-webui", budget_text="3", rpm_text="", tpm_text="", models=["vmodel-coding"])
    c = load_snapshot().client("open-webui")
    assert c.budget == usd(3) and c.models == {"vmodel-simple-chat", "vmodel-advanced-chat"}
    assert (c.rpm, c.tpm) == (None, None)


async def test_edit_checks_budget_without_counting_itself(ctx, applied):
    await clients.edit_client(ctx, "open-webui", budget_text="6", rpm_text="", tpm_text="", models=[])
    with pytest.raises(Refused) as e:
        await clients.edit_client(ctx, "open-webui", budget_text="7", rpm_text="", tpm_text="", models=[])
    assert messages(e) == ["Team production has $6 left of $6."]


async def test_delete_client(ctx, applied, fake_litellm):
    key = await new(ctx)
    await clients.delete_client(ctx, "home-assistant")
    assert key_hash(key.key_value) not in fake_litellm.keys
    assert "home-assistant" not in [c.name for c in load_snapshot().clients]


async def test_delete_client_whose_key_is_gone(ctx, applied, fake_litellm):
    key = await new(ctx)
    fake_litellm.keys.pop(key_hash(key.key_value))
    fake_litellm.status_for["/key/delete"] = 404
    await clients.delete_client(ctx, "home-assistant")
    assert "home-assistant" not in [c.name for c in load_snapshot().clients]


async def test_delete_builtin_refused(ctx, applied):
    with pytest.raises(Refused) as e:
        await clients.delete_client(ctx, "open-webui")
    assert messages(e) == ["A built-in client cannot be deleted."]


async def test_delete_unknown_key(ctx, applied, fake_litellm):
    fake_litellm.keys["ff" * 32] = {"token": "ff" * 32, "key_alias": "old"}
    with pytest.raises(Refused) as e:
        await clients.delete_unknown_key(ctx, "ff" * 32)
    assert messages(e) == ["Not an unknown key in the last status check."]
    CheckRun.create(check="status", ran_at=datetime(2026, 12, 6, tzinfo=timezone.utc), ok=False,
                    data={"unknown_keys": [{"hash": "ff" * 32, "alias": "old", "team_id": None}],
                          "warnings": ["Unknown key old in LiteLLM."], "kinds": ["error"]})
    await clients.delete_unknown_key(ctx, "ff" * 32)
    assert "ff" * 32 not in fake_litellm.keys


async def test_edit_refused_by_the_whole_configuration(ctx, applied):
    from app.services.snapshot import save_snapshot

    save_snapshot(applied.replace(global_budget=usd(1)))
    with pytest.raises(Refused) as e:
        await clients.edit_client(ctx, "open-webui", budget_text="2", rpm_text="", tpm_text="", models=[])
    assert messages(e) == ["The teams' budgets add up to $8, more than $1."]


async def test_delete_refused_by_the_gateway_keeps_the_client(ctx, applied, fake_litellm):
    from app.errors import GatewayRefused

    await new(ctx)
    fake_litellm.status_for["/key/delete"] = 403
    with pytest.raises(GatewayRefused):
        await clients.delete_client(ctx, "home-assistant")
    assert "home-assistant" in [c.name for c in load_snapshot().clients]


async def test_gateway_down_refuses_a_client_edit_and_saves_nothing(ctx, applied, fake_litellm):
    # The spec: with the gateway unreachable, changes that need LiteLLM (clients, budgets) are refused, so a
    # lowered limit is never held only in the database.
    before = load_snapshot()
    fake_litellm.down = True
    with pytest.raises(Unreachable):
        await clients.edit_client(ctx, "open-webui", budget_text="1", rpm_text="", tpm_text="", models=[])
    assert load_snapshot() == before


async def test_gateway_down_refuses_a_budget_edit_and_saves_nothing(ctx, applied, fake_litellm):
    from app.services import config

    before = load_snapshot()
    fake_litellm.down = True
    with pytest.raises(Unreachable):
        await config.edit_budgets(ctx, "9", "5", "2")
    assert load_snapshot() == before
