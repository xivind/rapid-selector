import hashlib
import json
import logging
from datetime import date
from decimal import Decimal

import pytest

from app.errors import GatewayRefused, Unreachable
from app.services.litellm import ALLOWED_ROUTES, key_hash

pytestmark = pytest.mark.anyio
KEY = "sk-opencode-not-real"


def _sent(fake, path):
    return [json.loads(r.content) for r in fake.requests if r.url.path == path]


def test_key_hash_is_sha256_hex():
    # echo -n sk-1234 | sha256sum
    assert key_hash("sk-1234") == hashlib.sha256(b"sk-1234").hexdigest()
    assert len(key_hash("sk-1234")) == 64


async def test_ensure_team_creates_then_updates(litellm, fake_litellm):
    await litellm.ensure_team("team-production", Decimal(6), ["vmodel-coding"])
    await litellm.ensure_team("team-production", Decimal("6.5"), ["vmodel-coding"])
    expected = {"team_id": "team-production", "team_alias": "team-production", "models": ["vmodel-coding"],
                "max_budget": 6, "budget_duration": "30d"}
    assert _sent(fake_litellm, "/team/new") == [expected]
    [update] = _sent(fake_litellm, "/team/update")
    assert update["max_budget"] == 6.5 and update["models"] == ["vmodel-coding"]


# A save between 00:00 UTC on the 1st and LiteLLM's reset job (every 10 minutes) moved the date a month on, so the
# job found nothing due and last month's spend stayed (2027-01-01).
async def test_changing_a_team_budget_keeps_its_reset_date(litellm, fake_litellm):
    await litellm.ensure_team("team-production", Decimal(6), [])
    fake_litellm.next_reset = "2027-02-01T00:00:00Z"
    await litellm.ensure_team("team-production", Decimal(7), [])
    team = fake_litellm.teams["team-production"]
    assert (team["max_budget"], team["budget_reset_at"]) == (7, "2027-01-01T00:00:00Z")


async def test_changing_a_key_budget_keeps_its_reset_date(litellm, fake_litellm):
    for budget in (Decimal(10), Decimal(12)):
        await litellm.ensure_key("key-opencode", key_value=KEY, key_hash=key_hash(KEY), team_id="team-production",
                                 budget=budget, models=[], rpm=None, tpm=None)
        fake_litellm.next_reset = "2027-02-01T00:00:00Z"
    key = fake_litellm.keys[key_hash(KEY)]
    assert (key["max_budget"], key["budget_reset_at"]) == (12, "2027-01-01T00:00:00Z")


@pytest.mark.parametrize("changed", [{"budget_duration": "1m"}, {"budget_reset_at": None}])
async def test_a_wrong_budget_period_or_no_reset_date_is_put_right(litellm, fake_litellm, changed):
    for _ in range(2):
        await litellm.ensure_team("team-production", Decimal(6), [])
        await litellm.ensure_key("key-opencode", key_value=KEY, key_hash=key_hash(KEY), team_id="team-production",
                                 budget=Decimal(2), models=[], rpm=None, tpm=None)
        rows = (fake_litellm.teams["team-production"], fake_litellm.keys[key_hash(KEY)])
        assert [(r["budget_duration"], r["budget_reset_at"]) for r in rows] == [("30d", "2027-01-01T00:00:00Z")] * 2
        for row in rows:
            row.update(changed)


async def test_ensure_key_creates_with_the_scripts_payload(litellm, fake_litellm):
    assert await litellm.ensure_key("key-opencode", key_value=KEY, key_hash=key_hash(KEY), team_id="team-production",
                                    budget=Decimal(2), models=["vmodel-coding"], rpm=None, tpm=None) == "created"
    assert _sent(fake_litellm, "/key/generate") == [{
        "key": KEY, "key_alias": "key-opencode", "team_id": "team-production", "models": ["vmodel-coding"],
        "max_budget": 2, "budget_duration": "30d", "rpm_limit": None, "tpm_limit": None,
        "allowed_routes": ["/v1/chat/completions", "/chat/completions", "/v1/models", "/models"]}]


async def test_ensure_key_updates_by_hash(litellm, fake_litellm):
    await litellm.ensure_key("key-opencode", key_value=KEY, key_hash=key_hash(KEY), team_id="team-production",
                             budget=Decimal(2), models=["vmodel-coding"], rpm=None, tpm=None)
    assert await litellm.ensure_key("key-opencode", key_value=None, key_hash=key_hash(KEY), team_id="team-production",
                                    budget=Decimal("2.5"), models=["vmodel-coding"], rpm=30, tpm=100000) == "updated"
    [update] = _sent(fake_litellm, "/key/update")
    assert update["key"] == key_hash(KEY) and update["rpm_limit"] == 30 and update["tpm_limit"] == 100000
    assert update["max_budget"] == 2.5 and update["allowed_routes"] == ALLOWED_ROUTES


async def test_ensure_key_without_value_on_an_absent_key_is_missing(litellm, fake_litellm):
    assert await litellm.ensure_key("key-opencode", key_value=None, key_hash=key_hash(KEY), team_id="team-production",
                                    budget=Decimal(2), models=[], rpm=None, tpm=None) == "missing"
    assert fake_litellm.paths() == ["/key/info"]


async def test_no_key_value_in_any_log_line(litellm, caplog):
    caplog.set_level(logging.DEBUG)
    await litellm.ensure_key("key-opencode", key_value=KEY, key_hash=key_hash(KEY), team_id="team-production",
                             budget=Decimal(2), models=[], rpm=None, tpm=None)
    assert KEY not in caplog.text
    assert "sk-master-not-real" not in caplog.text


async def test_list_keys_follows_pages(litellm, fake_litellm):
    for i in range(205):
        fake_litellm.keys[f"h{i}"] = {"token": f"h{i}", "key_alias": f"key-{i}"}
    keys = await litellm.list_keys()
    assert len(keys) == 205
    assert [r.url.params["page"] for r in fake_litellm.requests] == ["1", "2", "3"]
    assert {r.url.params["size"] for r in fake_litellm.requests} == {"100"}


async def test_delete_key(litellm, fake_litellm):
    fake_litellm.keys["h1"] = {"token": "h1"}
    await litellm.delete_key("h1")
    assert fake_litellm.keys == {} and _sent(fake_litellm, "/key/delete") == [{"keys": ["h1"]}]


async def test_running_settings(litellm, fake_litellm):
    s = await litellm.running_settings()
    assert (s.global_budget, s.retention_days, s.version) == (Decimal(10), 90, "1.110.4")


async def test_running_settings_tolerates_odd_answers(litellm, fake_litellm):
    fake_litellm.retention = None
    fake_litellm.status_for["/health/readiness"] = 500
    s = await litellm.running_settings()
    assert (s.retention_days, s.version) == (None, None)


async def test_model_info_and_reads(litellm, fake_litellm):
    fake_litellm.models = [{"model_name": "vmodel-coding"}]
    fake_litellm.teams["team-x"] = {"team_id": "team-x", "spend": 1}
    assert await litellm.model_info() == [{"model_name": "vmodel-coding"}]
    assert (await litellm.team_info("team-x"))["team_info"]["spend"] == 1
    assert (await litellm.global_budget_row())["budget_reset_at"] == "2027-01-01T00:00:00Z"


async def test_daily_activity_follows_pages(litellm, fake_litellm):
    first = fake_litellm.activity_pages[0]
    page1 = dict(first, metadata=dict(first["metadata"], has_more=True))
    fake_litellm.activity_pages = [page1, json.loads(json.dumps(first))]
    rows = await litellm.daily_activity(date(2026, 11, 5), date(2026, 11, 6))
    assert len(rows) == 2 * len(first["results"])
    assert fake_litellm.requests[0].url.params["start_date"] == "2026-11-05"
    assert fake_litellm.requests[0].url.params["end_date"] == "2026-11-06"


async def test_chat_reads_the_cost_header(litellm, fake_litellm):
    assert await litellm.chat(KEY, "vmodel-coding", {"messages": []}) == (200, Decimal("0.000047"))
    req = fake_litellm.requests[-1]
    assert req.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(req.content) == {"model": "vmodel-coding", "messages": []}
    fake_litellm.chat_cost = None
    assert await litellm.chat(KEY, "vmodel-coding", {"messages": []}) == (200, None)


async def test_post_status(litellm, fake_litellm):
    fake_litellm.chat_status = 401
    assert await litellm.post_status(KEY, "/v1/chat/completions", {"model": "x"}) == 401


async def test_down_is_unreachable(litellm, fake_litellm):
    fake_litellm.down = True
    with pytest.raises(Unreachable) as e:
        await litellm.model_info()
    assert e.value.source == "gateway"
    with pytest.raises(Unreachable):
        await litellm.chat(KEY, "vmodel-coding", {})


async def test_refusal_is_gateway_refused(litellm, fake_litellm):
    fake_litellm.status_for["/team/new"] = 400
    with pytest.raises(GatewayRefused) as e:
        await litellm.ensure_team("team-x", Decimal(1), [])
    assert e.value.status == 400 and "fake refusal 400" in e.value.message


async def test_server_error_is_unreachable(litellm, fake_litellm):
    fake_litellm.status_for["/model/info"] = 503
    with pytest.raises(Unreachable, match="HTTP 503"):
        await litellm.model_info()


async def test_refusal_without_json(litellm, fake_litellm):
    import httpx2

    fake_litellm.route = lambda request, path, query: httpx2.Response(403, text="forbidden")
    with pytest.raises(GatewayRefused, match="forbidden"):
        await litellm.model_info()


async def test_refusal_with_a_detail_text(litellm, fake_litellm):
    import httpx2

    fake_litellm.route = lambda request, path, query: httpx2.Response(400, json={"detail": "bad budget"})
    with pytest.raises(GatewayRefused, match="bad budget"):
        await litellm.model_info()


async def test_unreadable_cost_header(litellm, fake_litellm):
    fake_litellm.chat_cost = "n/a"
    assert await litellm.chat(KEY, "vmodel-coding", {}) == (200, None)


async def test_unreadable_running_budget(litellm, fake_litellm):
    import httpx2

    original = fake_litellm.route

    def route(request, path, query):
        if path == "/global/spend":
            return httpx2.Response(200, json={"spend": 0, "max_budget": "unlimited"})
        return original(request, path, query)

    fake_litellm.route = route
    assert (await litellm.running_settings()).global_budget is None


async def test_daily_activity_stops_at_100_pages(litellm, fake_litellm):
    page = fake_litellm.activity_pages[0]
    more = dict(page, metadata=dict(page["metadata"], has_more=True))
    fake_litellm.activity_pages = [more] * 101
    await litellm.daily_activity(date(2026, 11, 5), date(2026, 11, 6))
    assert len(fake_litellm.requests) == 100


async def test_global_spend_and_decimal_amounts(litellm, fake_litellm):
    assert await litellm.global_spend() == {"spend": Decimal("1.23"), "max_budget": Decimal("10.0")}


def test_a_refusal_that_echoes_a_key_never_carries_it():
    # Review: LiteLLM's validation errors can echo the request; the message is stored (apply_missing) and shown.
    import httpx2

    from app.services.litellm import _message

    r = httpx2.Response(422, json={"detail": {"error": "bad body {'key': 'sk-AbC_12-xyz', 'key_alias': 'key-a'}"}})
    assert "sk-AbC_12-xyz" not in _message(r) and "sk-REDACTED" in _message(r)
    assert "sk-REDACTED" in _message(httpx2.Response(500, text="oops sk-abc123"))
