"""Review: a write that loads the configuration, waits on the network and then saves it whole must not
undo a change saved meanwhile."""

import asyncio
from decimal import Decimal

import pytest

from app.services import checks, config
from app.services.snapshot import load_snapshot

pytestmark = pytest.mark.anyio


def _slow(obj, name, gate: asyncio.Event):
    real = getattr(obj, name)

    async def slow(*args, **kwargs):
        await gate.wait()
        return await real(*args, **kwargs)

    setattr(obj, name, slow)


async def test_a_price_check_does_not_undo_a_budget_saved_while_it_fetched(ctx, seeded):
    gate = asyncio.Event()
    _slow(ctx.openrouter, "live_models", gate)
    prices = asyncio.create_task(checks.run_prices(ctx))
    await asyncio.sleep(0)
    await config.edit_budgets(ctx, "5", "3", "2")
    gate.set()
    await prices
    assert load_snapshot().global_budget == Decimal(5)


async def test_the_metrics_switch_waits_for_a_budget_edit_in_progress(ctx, seeded):
    gate = asyncio.Event()
    _slow(ctx.openrouter, "inference_key", gate)
    edit = asyncio.create_task(config.edit_budgets(ctx, "9", "6", "2"))
    await asyncio.sleep(0)
    switch = asyncio.create_task(config.toggle_metrics())
    await asyncio.sleep(0)
    gate.set()
    await asyncio.gather(edit, switch)
    s = load_snapshot()
    assert s.metrics_enabled is True and s.global_budget == Decimal(9)
