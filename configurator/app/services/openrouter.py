"""OpenRouter's API: the public live list, and the management API with a read-only key.

Sources and shapes: docs/provider-facts.md, "OpenRouter's live list for the configurator" and
"Scoped management keys" (2026-12-06)."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

import httpx2

from app.errors import InferenceKeyProblem, ManagementMissing, NotPermitted, Unreachable

ALL_EFFORTS = ("max", "xhigh", "high", "medium", "low", "minimal", "none")
# Price parts LiteLLM cannot record, as it records per-token input, output and cache-read prices only.
UNRECORDABLE = ("request", "input_cache_write", "input_cache_write_1h", "internal_reasoning", "overrides", "image",
                "image_token", "image_output", "audio", "input_audio_cache")


@dataclass(frozen=True)
class LiveModel:
    id: str
    name: str
    reasoning: bool
    effort_levels: tuple[str, ...]  # highest first; empty when the model doesn't reason
    default_effort: str | None


@dataclass(frozen=True)
class LiveEndpoint:
    model_id: str
    tag: str
    host: str
    prompt: Decimal | None
    completion: Decimal | None
    cache_read: Decimal | None
    caches: bool
    zdr: bool
    flex: bool
    safety_retention: bool
    max_output: int | None
    effort_levels: tuple[str, ...]
    default_effort: str | None
    unrecordable: tuple[str, ...]  # price parts the gateway cannot record
    unreadable: str | None  # the field OpenRouter's list lacks, if any


@dataclass(frozen=True)
class Credits:
    total: Decimal
    usage: Decimal


@dataclass(frozen=True)
class KeyInfo:
    hash: str
    name: str
    disabled: bool
    limit: Decimal | None
    remaining: Decimal | None
    usage_daily: Decimal
    usage_weekly: Decimal
    usage_monthly: Decimal
    limit_reset: str | None
    expires_at: str | None


def _decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _nonzero(value) -> bool:
    if isinstance(value, (list, dict)):
        return bool(value)
    d = _decimal(value)
    return d is not None and d != 0


def _model(raw: dict) -> LiveModel:
    r = raw.get("reasoning")
    if not r:
        return LiveModel(raw["id"], raw.get("name", raw["id"]), False, (), None)
    levels = tuple(r.get("supported_efforts") or ALL_EFFORTS)
    if r.get("mandatory"):
        levels = tuple(level for level in levels if level != "none")
    return LiveModel(raw["id"], raw.get("name", raw["id"]), True, levels, r.get("default_effort"))


def _endpoint(raw: dict, model: LiveModel | None, zdr_entry: dict | None) -> LiveEndpoint:
    pricing = raw.get("pricing") or {}
    unreadable = None
    prices = {}
    for part in ("prompt", "completion"):
        prices[part] = _decimal(pricing.get(part))
        if prices[part] is None and unreadable is None:
            unreadable = f"pricing.{part}"
    completion = prices["completion"]
    unrecordable = tuple(
        part for part in UNRECORDABLE
        if _nonzero(pricing.get(part))
        and not (part == "internal_reasoning" and _decimal(pricing.get(part)) == completion))
    source = zdr_entry or raw
    tag = raw["tag"]
    return LiveEndpoint(
        model_id=raw.get("model_id") or (model.id if model else ""), tag=tag, host=tag.split("/")[0],
        prompt=prices["prompt"], completion=completion, cache_read=_decimal(pricing.get("input_cache_read")),
        caches=bool(raw.get("supports_implicit_caching")), zdr=zdr_entry is not None,
        flex=source.get("service_tier") == "flex", safety_retention=bool(source.get("safety_retention")),
        max_output=raw.get("max_completion_tokens"),
        effort_levels=model.effort_levels if model else (), default_effort=model.default_effort if model else None,
        unrecordable=unrecordable, unreadable=unreadable)


class OpenRouterClient:
    FIGURES = {"/credits": "balance", "/keys": "inference key", "/activity": "activity", "/key": "expiry"}

    def __init__(self, base_url: str, management_key: str | None, transport: httpx2.BaseTransport | None = None,
                 timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.management_key = management_key
        self.transport = transport
        self.timeout = timeout

    async def _get(self, path: str, *, params: dict | None = None, management: bool = False,
                   gone_if_404: bool = False):
        headers = {}
        if management:
            if not self.management_key:
                raise ManagementMissing()
            headers["Authorization"] = f"Bearer {self.management_key}"
        source = "management" if management else "openrouter"
        try:
            async with httpx2.AsyncClient(transport=self.transport, timeout=self.timeout) as client:
                response = await client.get(self.base_url + path, params=params, headers=headers)
        except httpx2.HTTPError as e:
            raise Unreachable(source, type(e).__name__) from None
        if management and response.status_code in (401, 403):
            figure = next((f for p, f in self.FIGURES.items() if path.startswith(p)), path)
            raise NotPermitted(figure, _message(response))
        if gone_if_404 and response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise Unreachable(source, f"HTTP {response.status_code}: {_message(response)}")
        return json.loads(response.text, parse_float=Decimal)["data"]

    # The public live list.
    async def live_models(self) -> list[LiveModel]:
        return [_model(raw) for raw in await self._get("/models")]

    async def zdr_index(self) -> dict[tuple[str, str], dict]:
        return {(e["model_id"], e["tag"]): e for e in await self._get("/endpoints/zdr")}

    async def endpoints(self, model: LiveModel, zdr: Mapping | None = None) -> list[LiveEndpoint]:
        """Every endpoint of one model, zero data retention or not; none for a model OpenRouter no longer has."""
        zdr = await self.zdr_index() if zdr is None else zdr
        data = await self._get(f"/models/{model.id}/endpoints", gone_if_404=True)
        if data is None:
            return []
        return [_endpoint(dict(raw, model_id=model.id), model, zdr.get((model.id, raw["tag"])))
                for raw in data["endpoints"]]

    async def zdr_endpoints(self, models: Mapping[str, LiveModel]) -> list[LiveEndpoint]:
        """Every zero data retention endpoint, for the price check."""
        return [_endpoint(raw, models.get(raw["model_id"]), raw) for raw in await self._get("/endpoints/zdr")]

    # The management API.
    async def credits(self) -> Credits:
        data = await self._get("/credits", management=True)
        return Credits(total=_decimal(data["total_credits"]), usage=_decimal(data["total_usage"]))

    async def inference_key(self, name: str) -> KeyInfo:
        keys = await self._get("/keys", params={"include_disabled": "true"}, management=True)
        hashes = [k["hash"] for k in keys if k.get("name") == name]
        if not hashes:
            raise InferenceKeyProblem(f"no key named {name} in OpenRouter's key list")
        if len(hashes) > 1:
            raise InferenceKeyProblem(
                f"{len(hashes)} keys named {name} in OpenRouter's key list: give the gateway's key a name of its own")
        k = await self._get(f"/keys/{hashes[0]}", management=True)
        return KeyInfo(hash=k["hash"], name=k.get("name", name), disabled=bool(k.get("disabled")),
                       limit=_decimal(k.get("limit")), remaining=_decimal(k.get("limit_remaining")),
                       usage_daily=_decimal(k.get("usage_daily")) or Decimal(0),
                       usage_weekly=_decimal(k.get("usage_weekly")) or Decimal(0),
                       usage_monthly=_decimal(k.get("usage_monthly")) or Decimal(0),
                       limit_reset=k.get("limit_reset"), expires_at=k.get("expires_at"))

    async def activity(self, key_hash: str) -> list[dict]:
        return await self._get("/activity", params={"api_key_hash": key_hash}, management=True)

    async def management_key_expiry(self) -> datetime | None:
        """The calling management key's expiry, if OpenRouter tells it (docs/provider-facts.md)."""
        try:
            data = await self._get("/key", management=True)
        except (NotPermitted, Unreachable):
            return None
        expires = data.get("expires_at")
        return datetime.fromisoformat(expires.replace("Z", "+00:00")) if expires else None


def _message(response: httpx2.Response) -> str:
    try:
        return str(response.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return response.text[:200]
