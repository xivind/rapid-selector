import dataclasses
from datetime import timedelta
from decimal import Decimal

import pytest

from app.errors import Problem
from app.money import usd
from app.services.livelist import cached_models, check_against_live, fresh_endpoints, pickable
from app.services.openrouter import LiveEndpoint
from tests.conftest import FIXED_NOW

HOSTS = ("coreweave", "deepinfra")


def ep(**changes):
    values = dict(model_id="moonshotai/kimi-k3", tag="deepinfra/mxfp4", host="deepinfra", prompt=usd("0.00000285"),
                  completion=usd("0.00001425"), cache_read=usd("0.000000285"), caches=True, zdr=True, flex=False,
                  safety_retention=False, max_output=943718, effort_levels=("max", "high", "low", "none"),
                  default_effort="max", unrecordable=(), unreadable=None)
    return LiveEndpoint(**(values | changes))


@pytest.mark.parametrize("changes, reason", [
    ({}, "Yes"),
    ({"host": "together", "tag": "together"}, "Host not allowed"),
    ({"zdr": False}, "No zero retention"),
    ({"flex": True}, "Flex tier"),
    ({"safety_retention": True}, "Safety retention"),
    ({"unrecordable": ("request",)}, "Prices the gateway can't record"),
    ({"model_id": "moonshotai/kimi-k3:free"}, "Free variant"),
    ({"unreadable": "pricing.prompt", "prompt": None}, "OpenRouter's list lacks pricing.prompt"),
    ({"prompt": usd(0)}, "Price is zero"),
    ({"cache_read": None}, "No cache price"),  # review: it caches, so rule 6 needs the price
    ({"cache_read": None, "caches": False}, "Yes"),
])
def test_pickable_reasons(changes, reason):
    assert pickable(ep(**changes), HOSTS) == (reason == "Yes", reason)


@pytest.fixture
def kimi(seeded):
    return seeded.model("kimi-k3@deepinfra")


def test_live_matches(kimi):
    assert check_against_live(kimi, ep()) == []


def test_exact_decimal_comparison(kimi):
    m = kimi.replace(input_price=usd("0.00000014"))
    assert check_against_live(m, ep(prompt=Decimal("1.4E-7"))) == []


def test_endpoint_gone_is_a_problem_not_an_exception(kimi):  # Review Focus 3
    assert check_against_live(kimi, None) == [
        Problem("", "no zero data retention endpoint deepinfra/mxfp4 for moonshotai/kimi-k3")]


def test_endpoint_without_zdr(kimi):
    assert check_against_live(kimi, ep(zdr=False)) == [
        Problem("", "no zero data retention endpoint deepinfra/mxfp4 for moonshotai/kimi-k3")]


@pytest.mark.parametrize("changes, verdict", [
    ({"flex": True}, "flex tier"),
    ({"safety_retention": True}, "uses Safety Retention, not zero data retention"),
    ({"unreadable": "pricing.completion", "completion": None}, "OpenRouter's list lacks pricing.completion"),
    ({"unrecordable": ("request", "image")}, "the endpoint has prices the gateway can't record: request, image"),
    ({"prompt": usd("0.000003")},
     "price is now 0.000003 / 0.00001425 per token, configured 0.00000285 / 0.00001425"),
    ({"prompt": usd("0")}, "price is now 0 / 0.00001425 per token, configured 0.00000285 / 0.00001425"),
    ({"cache_read": usd("0.0000003")}, "cache price is now 0.0000003 per token, configured 0.000000285"),
    ({"cache_read": None}, "the endpoint lists no cache price, configured 0.000000285"),
])
def test_verdicts(kimi, changes, verdict):
    assert check_against_live(kimi, ep(**changes)) == [Problem("", verdict)]


def test_caches_without_a_configured_cache_price(kimi):
    m = kimi.replace(cache_read_price=None)
    assert check_against_live(m, ep()) == [Problem(
        "", "the endpoint caches at 0.000000285 per token, and no cache_read_input_token_cost is configured")]
    assert check_against_live(m, ep(cache_read=None)) == [
        Problem("", "the endpoint caches but lists no cache price")]
    assert check_against_live(m, ep(caches=False, cache_read=None)) == []


def test_price_in_exponent_shown_plain(kimi):
    m = kimi.replace(input_price=usd("1E-7"))
    [p] = check_against_live(m, ep())
    assert "configured 0.0000001 / " in p.message



@pytest.mark.anyio
async def test_cache_reused_within_60_minutes(db, openrouter, fake_openrouter):
    now = [FIXED_NOW]
    models, fetched = await cached_models(openrouter, lambda: now[0])
    assert fetched == FIXED_NOW and {m.id for m in models} >= {"moonshotai/kimi-k3"}
    calls = len(fake_openrouter.requests)
    now[0] = FIXED_NOW + timedelta(minutes=59)
    again, fetched = await cached_models(openrouter, lambda: now[0])
    assert again == models and fetched == FIXED_NOW and len(fake_openrouter.requests) == calls
    now[0] = FIXED_NOW + timedelta(minutes=61)
    _, fetched = await cached_models(openrouter, lambda: now[0])
    assert fetched == now[0] and len(fake_openrouter.requests) == calls + 1


@pytest.mark.anyio
async def test_cache_keeps_reasoning_levels(db, openrouter):
    first, _ = await cached_models(openrouter, lambda: FIXED_NOW)
    again, _ = await cached_models(openrouter, lambda: FIXED_NOW)
    kimi = {m.id: m for m in again}["moonshotai/kimi-k3"]
    assert kimi.effort_levels == ("max", "high", "low", "none") and dataclasses.astuple(kimi)


@pytest.mark.anyio
async def test_fresh_endpoints_always_live(db, openrouter, fake_openrouter):
    first = await fresh_endpoints(openrouter, "moonshotai/kimi-k3")
    fake_openrouter.drift_price("moonshotai/kimi-k3", "deepinfra/mxfp4", prompt="0.000003")
    again = {e.tag: e for e in await fresh_endpoints(openrouter, "moonshotai/kimi-k3")}
    assert len(first) == 4 and again["deepinfra/mxfp4"].prompt == Decimal("0.000003")
