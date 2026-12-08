"""OpenRouter's live list as the rules use it: which endpoints can be picked, and whether a name still matches.

The verdict texts are the former check-prices.sh's (part 2), so the warnings read as they did."""

import dataclasses
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal

from app.clock import Clock
from app.errors import Problem
from app.services.openrouter import LiveEndpoint, LiveModel, OpenRouterClient
from app.services.snapshot import ModelName
from app.storage.models import LiveListCache

CACHE_FOR = timedelta(minutes=60)


def pickable(ep: LiveEndpoint, allowed_hosts) -> tuple[bool, str]:
    """Whether Add model and Change model may offer the endpoint, and the reason shown in the picker."""
    if ep.model_id.endswith(":free"):
        reason = "Free variant"  # rule 2
    elif ep.unreadable:
        reason = f"OpenRouter's list lacks {ep.unreadable}"
    elif ep.host not in allowed_hosts:
        reason = "Host not allowed"  # rule 4
    elif not ep.zdr:
        reason = "No zero retention"  # rule 3
    elif ep.safety_retention:
        reason = "Safety retention"
    elif ep.flex:
        reason = "Flex tier"
    elif ep.unrecordable:
        reason = "Prices the gateway can't record"  # rule 5
    elif ep.caches and ep.cache_read is None:
        reason = "No cache price"  # rule 6: cached input would be recorded at the full input price
    elif ep.prompt <= 0 or ep.completion <= 0 or (ep.cache_read is not None and ep.cache_read <= 0):
        reason = "Price is zero"  # rule 5
    else:
        return True, "Yes"
    return False, reason


def _plain(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _verdict(m: ModelName, ep: LiveEndpoint) -> str | None:
    if ep.flex:
        return "flex tier"
    if ep.safety_retention:
        return "uses Safety Retention, not zero data retention"
    if ep.unreadable:
        return f"OpenRouter's list lacks {ep.unreadable}"
    if ep.unrecordable:
        return f"the endpoint has prices the gateway can't record: {', '.join(ep.unrecordable)}"
    if ep.prompt != m.input_price or ep.completion != m.output_price:
        return (f"price is now {_plain(ep.prompt)} / {_plain(ep.completion)} per token, "
                f"configured {_plain(m.input_price)} / {_plain(m.output_price)}")
    if m.cache_read_price is None:
        if ep.caches and ep.cache_read is None:
            return "the endpoint caches but lists no cache price"
        if ep.caches:
            return (f"the endpoint caches at {_plain(ep.cache_read)} per token, "
                    "and no cache_read_input_token_cost is configured")
        return None
    if ep.cache_read is None:
        return f"the endpoint lists no cache price, configured {_plain(m.cache_read_price)}"
    if ep.cache_read != m.cache_read_price:
        return f"cache price is now {_plain(ep.cache_read)} per token, configured {_plain(m.cache_read_price)}"
    return None


def check_against_live(m: ModelName, ep: LiveEndpoint | None) -> list[Problem]:
    """Rules 5 and 6 against the live list. ep is the name's endpoint there, or None when it is gone."""
    if ep is None or not ep.zdr:
        return [Problem("", f"no zero data retention endpoint {m.endpoint} for {m.openrouter_id}")]
    verdict = _verdict(m, ep)
    return [Problem("", verdict)] if verdict else []


async def cached_models(orc: OpenRouterClient, clock: Clock) -> tuple[list[LiveModel], datetime]:
    """The model list for the picker, fetched at most once an hour."""
    now = clock()
    row = LiveListCache.select().order_by(LiveListCache.id.desc()).first()
    if row and now - row.fetched_at < CACHE_FOR:
        return [LiveModel(**(d | {"effort_levels": tuple(d["effort_levels"])})) for d in row.data], row.fetched_at
    models = await orc.live_models()
    store_models(models, now)
    return models, now


def store_models(models: list[LiveModel], now: datetime) -> None:
    LiveListCache.delete().execute()
    LiveListCache.create(fetched_at=now, data=[dataclasses.asdict(m) for m in models])


async def fresh_endpoints(orc: OpenRouterClient, model_id: str) -> list[LiveEndpoint]:
    """One model's endpoints, always live: what a save checks against."""
    models = {m.id: m for m in await orc.live_models()}
    model = models.get(model_id) or LiveModel(model_id, model_id, False, (), None)
    return await orc.endpoints(model)


_zdr_list: tuple[datetime, list[LiveEndpoint]] | None = None


async def cached_zdr_endpoints(orc: OpenRouterClient, clock: Clock) -> list[LiveEndpoint]:
    """Every zero data retention endpoint, for the picker's list and its counts: one call, kept an hour."""
    global _zdr_list
    now = clock()
    if _zdr_list is None or now - _zdr_list[0] >= CACHE_FOR:
        _zdr_list = (now, await orc.zdr_endpoints({}))
    return _zdr_list[1]


async def cached_pickable_counts(orc: OpenRouterClient, clock: Clock, allowed_hosts) -> Counter:
    """How many endpoints of each model can be picked. Only zero data retention endpoints can be."""
    return Counter(ep.model_id for ep in await cached_zdr_endpoints(orc, clock) if pickable(ep, allowed_hosts)[0])
