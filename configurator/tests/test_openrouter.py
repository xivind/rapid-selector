import logging
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.errors import InferenceKeyProblem, ManagementMissing, NotPermitted, Unreachable
from app.services.openrouter import OpenRouterClient

pytestmark = pytest.mark.anyio


async def _model(openrouter, model_id):
    return {m.id: m for m in await openrouter.live_models()}[model_id]


async def test_live_models_with_reasoning(openrouter):
    models = {m.id: m for m in await openrouter.live_models()}
    kimi = models["moonshotai/kimi-k3"]
    assert kimi.name == "MoonshotAI: Kimi K3"
    assert kimi.reasoning and kimi.effort_levels == ("max", "high", "low", "none") and kimi.default_effort == "max"
    oss = models["openai/gpt-oss-120b"]
    assert oss.effort_levels == ("high", "medium", "low")  # mandatory: "none" is not offered
    llama = models["meta-llama/llama-3.1-8b-instruct"]
    assert not llama.reasoning and llama.effort_levels == () and llama.default_effort is None


async def test_no_allowlist_means_every_level(openrouter, fake_openrouter):
    fake_openrouter.models[0]["reasoning"] = {"mandatory": True, "supported_efforts": None, "default_effort": "high"}
    m = (await openrouter.live_models())[0]
    assert m.effort_levels == ("max", "xhigh", "high", "medium", "low", "minimal")


async def test_mandatory_drops_none_from_a_list(openrouter, fake_openrouter):
    fake_openrouter.models[0]["reasoning"] = {"mandatory": True, "supported_efforts": ["high", "none"]}
    assert (await openrouter.live_models())[0].effort_levels == ("high",)


async def test_endpoints_parsed_with_decimal_prices(openrouter):
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    eps = {e.tag: e for e in await openrouter.endpoints(kimi)}
    di = eps["deepinfra/mxfp4"]
    assert (di.model_id, di.host) == ("moonshotai/kimi-k3", "deepinfra")
    assert (di.prompt, di.completion, di.cache_read) == (Decimal("0.00000285"), Decimal("0.00001425"), Decimal("0.000000285"))
    assert di.zdr and di.caches and not di.flex and not di.safety_retention
    assert di.max_output == 943718 and di.effort_levels == ("max", "high", "low", "none") and di.default_effort == "max"
    assert di.unrecordable == () and di.unreadable is None


async def test_a_model_gone_from_openrouter_has_no_endpoints(openrouter, fake_openrouter):
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    del fake_openrouter.endpoints["moonshotai/kimi-k3"]
    assert await openrouter.endpoints(kimi) == []


async def test_endpoint_not_on_the_zdr_list(openrouter):
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    eps = {e.tag: e for e in await openrouter.endpoints(kimi)}
    assert not eps["together"].zdr


async def test_zero_price_is_parsed_not_refused(openrouter, fake_openrouter):
    fake_openrouter.drift_price("moonshotai/kimi-k3", "deepinfra/mxfp4", prompt="0")
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    eps = {e.tag: e for e in await openrouter.endpoints(kimi)}
    assert eps["deepinfra/mxfp4"].prompt == Decimal("0")


async def test_missing_cache_price_and_output_limit(openrouter, fake_openrouter):
    for e in fake_openrouter._each("moonshotai/kimi-k3", "deepinfra/mxfp4"):
        del e["pricing"]["input_cache_read"]
        e["max_completion_tokens"] = None
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    di = {e.tag: e for e in await openrouter.endpoints(kimi)}["deepinfra/mxfp4"]
    assert di.cache_read is None and di.max_output is None


async def test_unreadable_price(openrouter, fake_openrouter):
    for e in fake_openrouter._each("moonshotai/kimi-k3", "deepinfra/mxfp4"):
        e["pricing"]["completion"] = "n/a"
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    di = {e.tag: e for e in await openrouter.endpoints(kimi)}["deepinfra/mxfp4"]
    assert di.unreadable == "pricing.completion" and di.completion is None


@pytest.mark.parametrize("part, value", [
    ("request", "0.001"), ("input_cache_write", "0.000001"), ("input_cache_write_1h", "0.000002"),
    ("internal_reasoning", "0.00003"), ("image", "0.0001"), ("audio", "0.00002"),
    ("overrides", [{"min_prompt_tokens": 272000, "prompt": "0.000004"}]),
])
async def test_prices_the_gateway_cannot_record(openrouter, fake_openrouter, part, value):
    fake_openrouter.drift_price("moonshotai/kimi-k3", "deepinfra/mxfp4", **{part: value})
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    assert {e.tag: e for e in await openrouter.endpoints(kimi)}["deepinfra/mxfp4"].unrecordable == (part,)


async def test_harmless_price_parts(openrouter, fake_openrouter):
    # zero values, a reasoning price equal to output, web search and a discount are all recordable
    fake_openrouter.drift_price("moonshotai/kimi-k3", "deepinfra/mxfp4", request="0", internal_reasoning="0.00001425",
                              web_search="0.014", discount=0.3, overrides=[])
    kimi = await _model(openrouter, "moonshotai/kimi-k3")
    assert {e.tag: e for e in await openrouter.endpoints(kimi)}["deepinfra/mxfp4"].unrecordable == ()


async def test_zdr_endpoints_carry_safety_and_tier(openrouter, fake_openrouter):
    for e in fake_openrouter._each("openai/gpt-oss-120b", "coreweave/fp4"):
        e["service_tier"] = "flex"
        e["safety_retention"] = True
    models = {m.id: m for m in await openrouter.live_models()}
    eps = {(e.model_id, e.tag): e for e in await openrouter.zdr_endpoints(models)}
    oss = eps[("openai/gpt-oss-120b", "coreweave/fp4")]
    assert oss.zdr and oss.flex and oss.safety_retention and oss.effort_levels == ("high", "medium", "low")
    assert len(eps) == 5


async def test_live_list_down(openrouter, fake_openrouter):
    fake_openrouter.down = True
    with pytest.raises(Unreachable) as e:
        await openrouter.live_models()
    assert e.value.source == "openrouter"


async def test_live_list_error_status(openrouter, fake_openrouter):
    fake_openrouter.status_for["/api/v1/endpoints/zdr"] = 503
    with pytest.raises(Unreachable):
        await openrouter.zdr_endpoints({})


async def test_no_management_key():
    client = OpenRouterClient("https://openrouter.test/api/v1", None)
    with pytest.raises(ManagementMissing):
        await client.credits()


async def test_credits(openrouter):
    c = await openrouter.credits()
    assert (c.total, c.usage) == (Decimal("42.25"), Decimal("7.44"))


async def test_not_permitted_names_the_figure(openrouter, fake_openrouter):
    fake_openrouter.status_for["/api/v1/credits"] = 403
    with pytest.raises(NotPermitted) as e:
        await openrouter.credits()
    assert e.value.figure == "balance" and "fake refusal 403" in e.value.detail


async def test_management_down(openrouter, fake_openrouter):
    fake_openrouter.down = True
    with pytest.raises(Unreachable) as e:
        await openrouter.credits()
    assert e.value.source == "management"


async def test_inference_key(openrouter):
    k = await openrouter.inference_key("rapidselector-gateway")
    assert (k.hash, k.disabled, k.limit, k.remaining, k.limit_reset) == ("hash-gateway", False, Decimal(35), Decimal(28), "monthly")
    assert (k.usage_daily, k.usage_weekly, k.usage_monthly, k.expires_at) == (Decimal("0.0012"), Decimal("1.2"), Decimal(7), None)


async def test_inference_key_not_found(openrouter):
    with pytest.raises(InferenceKeyProblem, match="no key named missing-key in OpenRouter's key list"):
        await openrouter.inference_key("missing-key")


async def test_inference_key_twice(openrouter, fake_openrouter):
    fake_openrouter.keys.append(dict(fake_openrouter.keys[1], hash="hash-copy"))
    with pytest.raises(InferenceKeyProblem, match="2 keys named rapidselector-gateway in OpenRouter's key list: give the gateway's key a name of its own"):
        await openrouter.inference_key("rapidselector-gateway")


async def test_activity(openrouter, fake_openrouter):
    rows = await openrouter.activity("hash-gateway")
    assert rows[0]["model"] == "openai/gpt-oss-120b" and rows[0]["usage"] == Decimal("0.000830")
    assert "api_key_hash=hash-gateway" in str(fake_openrouter.requests[-1].url)


async def test_management_key_expiry(openrouter, fake_openrouter):
    assert await openrouter.management_key_expiry() == datetime(2027, 11, 7, tzinfo=timezone.utc)
    fake_openrouter.current_key["expires_at"] = None
    assert await openrouter.management_key_expiry() is None
    fake_openrouter.status_for["/api/v1/key"] = 403
    assert await openrouter.management_key_expiry() is None


async def test_management_key_sent_as_bearer_and_never_logged(openrouter, fake_openrouter, caplog):
    caplog.set_level(logging.DEBUG)
    await openrouter.credits()
    fake_openrouter.status_for["/api/v1/credits"] = 403
    with pytest.raises(NotPermitted):
        await openrouter.credits()
    assert fake_openrouter.requests[0].headers["authorization"] == f"Bearer {fake_openrouter.management_key}"
    assert fake_openrouter.management_key not in caplog.text


async def test_public_calls_send_no_key(openrouter, fake_openrouter):
    await openrouter.live_models()
    assert "authorization" not in fake_openrouter.requests[0].headers
