"""In-process fakes of OpenRouter and LiteLLM, as httpx2 transports: known answers, failures and drift.

Shapes come from fixtures/ (saved answers; see fixtures/README.md, and the live list fetched on 2026-12-06,
docs/provider-facts.md)."""

import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs

import httpx2

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text())


class _Fake:
    base_url = ""

    def __init__(self):
        self.requests: list[httpx2.Request] = []
        self.down = False
        self.status_for: dict[str, int] = {}
        self.transport = httpx2.MockTransport(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.down:
            raise httpx2.ConnectError("connection refused", request=request)
        path = request.url.path
        if path in self.status_for:
            status = self.status_for[path]
            return httpx2.Response(status, json={"error": {"code": status, "message": f"fake refusal {status}"}})
        return self.route(request, path, {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()})

    def route(self, request, path, query):  # pragma: no cover (each fake defines it)
        raise NotImplementedError

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


class FakeOpenRouter(_Fake):
    base_url = "https://openrouter.test/api/v1"
    management_key = "sk-or-v1-management-not-real"

    def __init__(self):
        super().__init__()
        self.models = fixture("openrouter-models.json")["data"]
        self.zdr = fixture("openrouter-zdr.json")["data"]
        kimi = fixture("openrouter-endpoints-kimi-k3.json")["data"]
        self.endpoints = {kimi["id"]: kimi["endpoints"]}
        for entry in self.zdr:  # other models: their zero data retention endpoints only
            if entry["model_id"] != kimi["id"]:
                self.endpoints.setdefault(entry["model_id"], []).append(copy.deepcopy(entry))
        self.credits = fixture("openrouter-credits.json")["data"]
        self.keys = fixture("openrouter-keys.json")["data"]
        self.key_detail = {k["hash"]: k for k in self.keys}
        self.key_detail["hash-gateway"] = fixture("openrouter-key.json")["data"]
        self.activity = fixture("openrouter-activity.json")["data"]
        self.current_key = {"expires_at": "2027-11-07T00:00:00Z", "is_management_key": True}

    # Drift helpers, applied to both lists as OpenRouter would.
    def _each(self, model_id, tag):
        for entry in self.zdr + self.endpoints.get(model_id, []):
            if entry["model_id"] == model_id and entry["tag"] == tag:
                yield entry

    def drift_price(self, model_id, tag, **prices):
        for entry in self._each(model_id, tag):
            entry["pricing"].update(prices)

    def remove_endpoint(self, model_id, tag):
        self.zdr = [e for e in self.zdr if not (e["model_id"] == model_id and e["tag"] == tag)]
        self.endpoints[model_id] = [e for e in self.endpoints.get(model_id, []) if e["tag"] != tag]

    def drop_zdr(self, model_id, tag):
        self.zdr = [e for e in self.zdr if not (e["model_id"] == model_id and e["tag"] == tag)]

    def route(self, request, path, query):
        p = path.removeprefix("/api/v1")
        if p == "/models":
            return httpx2.Response(200, json={"data": self.models})
        if p == "/endpoints/zdr":
            return httpx2.Response(200, json={"data": self.zdr})
        if p.startswith("/models/") and p.endswith("/endpoints"):
            model_id = p.removeprefix("/models/").removesuffix("/endpoints")
            if model_id not in self.endpoints:
                return httpx2.Response(404, json={"error": {"code": 404, "message": "Model not found"}})
            return httpx2.Response(200, json={"data": {"id": model_id, "endpoints": self.endpoints[model_id]}})
        if request.headers.get("authorization") != f"Bearer {self.management_key}":
            return httpx2.Response(401, json={"error": {"code": 401, "message": "No auth credentials found"}})
        if p == "/credits":
            return httpx2.Response(200, json={"data": self.credits})
        if p == "/keys":
            return httpx2.Response(200, json={"data": self.keys})
        if p.startswith("/keys/"):
            return httpx2.Response(200, json={"data": self.key_detail[p.removeprefix("/keys/")]})
        if p == "/key":
            return httpx2.Response(200, json={"data": self.current_key})
        if p == "/activity":
            return httpx2.Response(200, json={"data": self.activity})
        return httpx2.Response(404, json={"error": {"code": 404, "message": "Not found"}})


class FakeLiteLLM(_Fake):
    """LiteLLM v1.110.4's admin routes as the configurator uses them (docs/provider-facts.md)."""

    base_url = "http://gateway.test:4000"
    master_key = "sk-master-not-real"

    def __init__(self):
        super().__init__()
        self.version = "1.110.4"
        self.max_budget = Decimal("10")
        self.retention = "90d"
        self.teams: dict[str, dict] = {}
        self.keys: dict[str, dict] = {}  # by hash
        self.models: list[dict] = []
        self.next_reset = "2027-01-01T00:00:00Z"  # what a budget_duration in a request sets budget_reset_at to
        self.global_row = {"spend": 1.23, "max_budget": 10.0, "budget_reset_at": "2027-01-01T00:00:00Z"}
        self.activity_pages = [fixture("gateway-daily-activity.json")]
        self.chat_cost: str | None = "0.000047"
        self.chat_status = 200
        self.refused_models = {"openai/gpt-4o"}

    def body(self, request):
        return json.loads(request.content) if request.content else {}

    def _with_reset_date(self, body):
        """LiteLLM sets a new budget_reset_at whenever budget_duration is sent, and leaves the spend as it is."""
        return body | ({"budget_reset_at": self.next_reset} if body.get("budget_duration") else {})

    def route(self, request, path, query):
        if path == "/health/readiness":
            return httpx2.Response(200, json={"status": "healthy", "litellm_version": self.version})
        if path == "/openrouter/v1/chat/completions":  # the pass-through route the keys may not use
            return httpx2.Response(401, json={"error": {"message": "route not allowed"}})
        if path in ("/v1/chat/completions", "/chat/completions") and self.body(request).get("model") in self.refused_models:
            return httpx2.Response(400, json={"error": {"message": "Invalid model name"}})
        if path in ("/v1/chat/completions", "/chat/completions", "/v1/models"):
            headers = {"x-litellm-response-cost": self.chat_cost} if self.chat_cost is not None else {}
            return httpx2.Response(self.chat_status, json={"choices": []}, headers=headers)
        if request.headers.get("authorization") != f"Bearer {self.master_key}":
            return httpx2.Response(401, json={"error": {"message": "Authentication Error"}})
        if path == "/model/info":
            return httpx2.Response(200, json={"data": self.models})
        if path == "/global/spend":
            return httpx2.Response(200, json={"spend": 1.23, "max_budget": float(self.max_budget)})
        if path == "/config/field/info":
            return httpx2.Response(200, json={"field_name": query["field_name"], "field_value": self.retention})
        if path == "/team/info":
            team = self.teams.get(query["team_id"])
            if team is None:
                return httpx2.Response(404, json={"detail": {"error": "Team not found"}})
            return httpx2.Response(200, json={"team_id": team["team_id"], "team_info": team})
        if path in ("/team/new", "/team/update"):
            b = self._with_reset_date(self.body(request))
            self.teams[b["team_id"]] = self.teams.get(b["team_id"], {}) | b
            return httpx2.Response(200, json=self.teams[b["team_id"]])
        if path == "/key/info":
            k = self.keys.get(_hash(query["key"]))
            if k is None:
                return httpx2.Response(404, json={"detail": {"error": "Key not found"}})
            return httpx2.Response(200, json={"key": k["token"], "info": k})
        if path in ("/key/generate", "/key/update"):
            b = self._with_reset_date(self.body(request))
            h = _hash(b["key"])
            if path == "/key/update" and h not in self.keys:
                return httpx2.Response(404, json={"detail": {"error": "Key not found"}})
            self.keys[h] = self.keys.get(h, {}) | {k: v for k, v in b.items() if k != "key"} | {"token": h}
            return httpx2.Response(200, json={"key_alias": b.get("key_alias")})
        if path == "/key/list":
            page, size = int(query.get("page", 1)), int(query.get("size", 10))
            rows = list(self.keys.values())
            pages = max(1, -(-len(rows) // size))
            return httpx2.Response(200, json={"keys": rows[(page - 1) * size: page * size], "total_count": len(rows),
                                              "current_page": page, "total_pages": pages})
        if path == "/key/delete":
            for h in self.body(request)["keys"]:
                self.keys.pop(h, None)
            return httpx2.Response(200, json={"deleted_keys": self.body(request)["keys"]})
        if path == "/user/info":
            return httpx2.Response(200, json={"user_id": query["user_id"], "user_info": self.global_row})
        if path == "/user/daily/activity":
            page = int(query.get("page", 1))
            return httpx2.Response(200, json=self.activity_pages[page - 1])
        return httpx2.Response(404, json={"detail": "Not Found"})


def _hash(value: str) -> str:
    """As LiteLLM's hash_token_if_needed: an sk- value is hashed, anything else is already the hash."""
    return hashlib.sha256(value.encode()).hexdigest() if value.startswith("sk-") else value
