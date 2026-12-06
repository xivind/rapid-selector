"""In-process fakes of OpenRouter and LiteLLM, as httpx2 transports: known answers, failures and drift.

Shapes come from tests/fixtures (saved answers; see the repo's tests/fixtures/README.md, and the live list
fetched on 2026-12-06, docs/provider-facts.md)."""

import copy
import json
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
