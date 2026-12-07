import json
from decimal import Decimal

import pytest

from app.services.smoke import estimate, run_smoke
from app.services.snapshot import load_snapshot

pytestmark = pytest.mark.anyio


def sent(fake):
    return [json.loads(r.content) for r in fake.requests if r.url.path == "/v1/chat/completions"]


async def test_smoke_passes(ctx, seeded, fake_litellm, settings):
    names = list(seeded.models)
    result = await run_smoke(ctx, names)
    assert result.ok and result.failures == []
    assert [r[0] for r in result.rows] == [m.name for m in names]
    assert all(status == 200 and cost == Decimal("0.000047") for _, status, cost in result.rows)
    assert result.total == Decimal("0.000047") * len(names)
    assert result.refusals == [("openai/gpt-4o", 400, True), ("/openrouter/v1/chat/completions", 401, True)]
    first = sent(fake_litellm)[0]
    assert first == {"model": "vmodel-simple-agent", "max_tokens": 256,
                     "messages": [{"role": "user", "content": "Reply with the word ok."}]}
    assert fake_litellm.requests[0].headers["authorization"] == f"Bearer {settings.key_system_tests}"


async def test_low_effort_only_where_the_model_accepts_it(ctx, seeded, fake_litellm):
    kimi = seeded.model("kimi-k3@deepinfra").replace(effort_levels=("max", "high", "low", "none"))
    oss = seeded.model("vmodel-simple-chat").replace(reasoning=True, effort_levels=("high", "medium"))
    await run_smoke(ctx, [kimi, oss])
    bodies = sent(fake_litellm)
    assert bodies[0]["reasoning_effort"] == "low" and "reasoning_effort" not in bodies[1]


async def test_zero_cost_fails(ctx, seeded, fake_litellm):
    fake_litellm.chat_cost = "0"
    result = await run_smoke(ctx, [seeded.model("vmodel-coding")])
    assert not result.ok and result.failures == ["vmodel-coding: recorded cost is zero"]


async def test_missing_cost_header_fails(ctx, seeded, fake_litellm):
    fake_litellm.chat_cost = None
    result = await run_smoke(ctx, [seeded.model("vmodel-coding")])
    assert result.failures == ["vmodel-coding: recorded cost is zero"] and result.rows[0][2] is None


async def test_an_error_status_fails(ctx, seeded, fake_litellm):
    fake_litellm.chat_status = 500
    result = await run_smoke(ctx, [seeded.model("vmodel-coding")])
    assert result.failures == ["vmodel-coding: HTTP 500"]


async def test_refusal_not_refused_fails(ctx, seeded, fake_litellm):
    fake_litellm.refused_models = set()
    result = await run_smoke(ctx, [])
    assert result.failures == ["openai/gpt-4o was not refused: HTTP 200"]
    assert result.refusals[0] == ("openai/gpt-4o", 200, False)


async def test_pass_through_route_not_refused_fails(ctx, seeded, fake_litellm):
    fake_litellm.status_for["/openrouter/v1/chat/completions"] = 404
    result = await run_smoke(ctx, [])
    assert result.failures == ["/openrouter/v1/chat/completions was not refused: HTTP 404"]


async def test_estimate_for_the_five_defaults(seeded):
    defaults = [m for m in load_snapshot().models if m.default]
    assert len(defaults) == 5 and estimate(defaults) <= Decimal("0.01")
    assert estimate([seeded.model("kimi-k3@deepinfra")]) == Decimal("0.01")  # 0.0037905, rounded up to the cent
