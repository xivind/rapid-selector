"""LiteLLM's admin API with the master key, and chat calls with a client's key (the smoke test).

Routes and payloads as the former scripts/setup-keys.sh used them; facts in docs/provider-facts.md,
"LiteLLM for the configurator"."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

import httpx2

from app.errors import GatewayRefused, Unreachable

ALLOWED_ROUTES = ["/v1/chat/completions", "/chat/completions", "/v1/models", "/models"]
BUDGET_DURATION = "30d"
PAGE_SIZE = 100


def key_hash(value: str) -> str:
    """The SHA-256 hex LiteLLM stores for a key."""
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class RunningSettings:
    global_budget: Decimal | None
    retention_days: int | None
    version: str | None


def _json_amount(d: Decimal):
    # JSON has no Decimal; LiteLLM reads budgets as floats anyway. Whole amounts go as integers.
    return int(d) if d == d.to_integral_value() else float(d)


def _budget_period(row: dict) -> dict:
    """The budget period to send for a team or key, only when LiteLLM's row lacks it: LiteLLM answers it by moving
    the reset date a month on without clearing the spend, which skips a reset that is due but not yet done."""
    if row.get("budget_duration") == BUDGET_DURATION and row.get("budget_reset_at"):
        return {}
    return {"budget_duration": BUDGET_DURATION}


class LiteLLMClient:
    def __init__(self, base_url: str, master_key: str, transport: httpx2.BaseTransport | None = None,
                 timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.master_key = master_key
        self.transport = transport
        self.timeout = timeout

    async def _request(self, method: str, path: str, *, key: str | None = None, params=None, body=None,
                       allow: tuple[int, ...] = ()) -> httpx2.Response:
        headers = {"Authorization": f"Bearer {key or self.master_key}"}
        try:
            async with httpx2.AsyncClient(transport=self.transport, timeout=self.timeout) as client:
                response = await client.request(method, self.base_url + path, params=params, json=body,
                                                headers=headers)
        except httpx2.HTTPError as e:
            raise Unreachable("gateway", type(e).__name__) from None
        if response.status_code >= 400 and response.status_code not in allow:
            if response.status_code >= 500:
                raise Unreachable("gateway", f"HTTP {response.status_code}")
            raise GatewayRefused(response.status_code, _message(response))
        return response

    async def _get(self, path, **params):
        # Amounts as Decimal from their text, never through a float.
        return json.loads((await self._request("GET", path, params=params or None)).text, parse_float=Decimal)

    async def _post(self, path, body):
        return (await self._request("POST", path, body=body)).json()

    async def model_info(self) -> list[dict]:
        return (await self._get("/model/info"))["data"]

    async def running_settings(self) -> RunningSettings:
        spend = await self._get("/global/spend")
        field = await self._get("/config/field/info", field_name="maximum_spend_logs_retention_period")
        value = str(field.get("field_value") or "")
        retention = int(value.removesuffix("d")) if value.removesuffix("d").isdigit() else None
        try:
            version = (await self._get("/health/readiness")).get("litellm_version")
        except (Unreachable, GatewayRefused):
            version = None
        budget = spend.get("max_budget")
        try:
            budget = None if budget is None else Decimal(str(budget))
        except InvalidOperation:
            budget = None
        return RunningSettings(global_budget=budget, retention_days=retention, version=version)

    async def check_reachable(self) -> None:
        """Unreachable when the gateway does not answer."""
        await self._get("/health/readiness")

    async def global_spend(self) -> dict:
        """The spend log's rolling 30-day sum, and the global budget the gateway runs with."""
        return await self._get("/global/spend")

    async def ensure_team(self, team_id: str, budget: Decimal, models: list[str]) -> None:
        found = await self._request("GET", "/team/info", params={"team_id": team_id}, allow=(404,))
        exists = found.status_code != 404
        payload = {"team_id": team_id, "team_alias": team_id, "models": models, "max_budget": _json_amount(budget),
                   **_budget_period(found.json()["team_info"] if exists else {})}
        await self._post("/team/update" if exists else "/team/new", payload)

    async def ensure_key(self, alias: str, *, key_value: str | None, key_hash: str, team_id: str, budget: Decimal,
                         models: list[str], rpm: int | None, tpm: int | None) -> Literal["created", "updated", "missing"]:
        found = await self._request("GET", "/key/info", params={"key": key_hash}, allow=(404,))
        exists = found.status_code != 404
        if not exists and key_value is None:
            return "missing"
        payload = {"key": key_value if not exists else key_hash, "key_alias": alias, "team_id": team_id,
                   "models": models, "max_budget": _json_amount(budget),
                   **_budget_period(found.json()["info"] if exists else {}),
                   "rpm_limit": rpm, "tpm_limit": tpm, "allowed_routes": ALLOWED_ROUTES}
        await self._post("/key/update" if exists else "/key/generate", payload)
        return "updated" if exists else "created"

    async def list_keys(self) -> list[dict]:
        keys, page = [], 1
        while True:
            data = await self._get("/key/list", page=page, size=PAGE_SIZE, return_full_object="true")
            keys += data["keys"]
            if page >= int(data.get("total_pages") or 1):
                return keys
            page += 1

    async def delete_key(self, key_hash: str) -> None:
        await self._post("/key/delete", {"keys": [key_hash]})

    async def global_budget_row(self) -> dict:
        return (await self._get("/user/info", user_id="litellm-proxy-budget"))["user_info"]

    async def team_info(self, team_id: str) -> dict:
        return await self._get("/team/info", team_id=team_id)

    async def daily_activity(self, first: date, last: date) -> list[dict]:
        rows = []
        for page in range(1, 101):
            data = await self._get("/user/daily/activity", start_date=first.isoformat(), end_date=last.isoformat(),
                                   page=page)
            rows += data["results"]
            if not data.get("metadata", {}).get("has_more"):
                break
        return rows

    async def chat(self, key: str, model: str, body: dict) -> tuple[int, Decimal | None]:
        response = await self._request("POST", "/v1/chat/completions", key=key, body={"model": model} | body,
                                       allow=tuple(range(400, 600)))
        cost = response.headers.get("x-litellm-response-cost")
        try:
            return response.status_code, None if cost is None else Decimal(cost)
        except InvalidOperation:
            return response.status_code, None

    async def post_status(self, key: str, path: str, body: dict) -> int:
        return (await self._request("POST", path, key=key, body=body, allow=tuple(range(400, 600)))).status_code


_KEY = re.compile(r"sk-[A-Za-z0-9_-]+")


def _message(response: httpx2.Response) -> str:
    """LiteLLM's reason, short, with anything shaped like a key replaced: it is stored and shown."""
    try:
        data = response.json()
    except json.JSONDecodeError:
        return _KEY.sub("sk-REDACTED", response.text)[:200]
    error = data.get("error") or data.get("detail") or data
    if isinstance(error, dict):
        error = error.get("message") or error.get("error") or json.dumps(error)
    return _KEY.sub("sk-REDACTED", str(error))[:300]
