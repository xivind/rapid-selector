"""Fake OpenAI-compatible upstream standing in for OpenRouter in level 1 tests.

Standard library only. Records every request it receives and can be switched
between success, OpenRouter's refusals and 5xx, with configurable token counts and cost.

Also fakes OpenRouter's management API under /api/v1 (keys, credits, activity, the zero
data retention endpoint list), with shapes from docs/provider-facts.md (2026-11-05), and the public
model list and one model's endpoints (for the configurator), built from the same config entries.
POST /_openrouter resets that state to its defaults plus the fields given.
"""

import copy
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

DEFAULT_MODE = {
    "status": 200,
    "cost": None,
    "delay_ms": 0,
    "prompt_tokens": 100,
    "completion_tokens": 50,
    # Cached prompt tokens, part of prompt_tokens, in OpenRouter's usage format.
    "cached_tokens": None,
    "fail_after": None,
    "refusal": None,
    "refuse_first": None,
    "refuse_above_tokens": None,
}

# OpenRouter's documented refusals (https://openrouter.ai/docs/api-reference/limits, 2026-11-04).
REFUSALS = {
    None: (402, {"message": "Insufficient credits"}),
    "in_flight": (402, {
        "message": "This request would exceed your available credits given your current in-flight requests.",
        "metadata": {"reason": "in_flight_budget_exhausted", "limit_source": "openrouter_in_flight_budget"},
    }),
    "weight": (402, {
        "message": "This request is too expensive for your in-flight budget.",
        "metadata": {"reason": "weight_exceeds_budget", "limit_source": "openrouter_credits"},
    }),
    "key_limit_402": (402, {
        "message": "Key limit exceeded.",
        "metadata": {"limit_source": "openrouter_key_limit"},
    }),
    "key_limit_403": (403, {
        "message": "Key limit exceeded.",
        "metadata": {"limit_source": "openrouter_key_limit", "scope": "key_limit"},
    }),
}

MANAGEMENT_KEY = os.environ.get("FAKE_MANAGEMENT_KEY", "test-management-key")
INFERENCE_KEY_NAME = os.environ.get("FAKE_INFERENCE_KEY_NAME", "rapidselector-gateway")
GATEWAY_CONFIG = os.environ.get("FAKE_GATEWAY_CONFIG", "/config/config.yaml")
INFERENCE_KEY_HASH = "f01d52606dc8f0a8303a7b5cc3fa07109c2e346cec7c0a16b40de462992ce943"
# OpenRouter's documented 401 for a disabled or invalid key (https://openrouter.ai/docs/api-reference/errors,
# 2026-11-06); the exact message for a disabled key is not documented.
DISABLED_KEY_ERROR = {"code": 401, "message": "Invalid credentials", "metadata": {"error_type": "authentication"}}


def zdr_from_config(path):
    """One endpoint per gateway config entry, at the config's price, as tests/checks.bats builds it."""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return []
    out, entry = [], None
    for line in lines + ["  - model_name: end"]:
        if re.match(r"\s*- model_name:", line):
            if entry and entry.get("model_id"):
                pricing = {"prompt": entry.get("prompt"), "completion": entry.get("completion")}
                if entry.get("cache_read"):
                    pricing["input_cache_read"] = entry["cache_read"]
                out.append({"model_id": entry["model_id"], "tag": entry.get("tag"), "service_tier": None,
                            "safety_retention": False, "pricing": pricing,
                            "reasoning": entry.get("reasoning", False)})
            entry = {}
            continue
        field = re.match(r"\s*(model|input_cost_per_token|output_cost_per_token|cache_read_input_token_cost|order"
                         r"|reasoning):\s*(.*)", line)
        if entry is None or not field:
            continue
        name, value = field.groups()
        if name == "model" and value.startswith("openrouter/"):
            entry["model_id"] = value.removeprefix("openrouter/")
        elif name == "input_cost_per_token":
            entry["prompt"] = repr(float(value))
        elif name == "output_cost_per_token":
            entry["completion"] = repr(float(value))
        elif name == "cache_read_input_token_cost":
            entry["cache_read"] = repr(float(value))
        elif name == "order":
            entry["tag"] = json.loads(value)[0]
        elif name == "reasoning":
            entry["reasoning"] = value.strip() == "true"
    return out


def live_models():
    """GET /api/v1/models: each model of the zero data retention list once; reasoning ones take every effort."""
    models = {}
    for e in ZDR:
        models.setdefault(e["model_id"], {"id": e["model_id"], "name": e["model_id"],
                                          "reasoning": {"supported_efforts": ["high", "medium", "low"]}
                                          if e["reasoning"] else None})
    return list(models.values())


def model_endpoints(model_id):
    """GET /api/v1/models/<id>/endpoints: that model's endpoints from the same list, or None."""
    eps = {e["tag"]: {"tag": e["tag"], "pricing": e["pricing"], "max_completion_tokens": 32768,
                      "supports_implicit_caching": "input_cache_read" in e["pricing"]}
           for e in ZDR if e["model_id"] == model_id}
    return {"id": model_id, "endpoints": list(eps.values())} if eps else None


def default_openrouter():
    return {
        "keys": [{
            "hash": INFERENCE_KEY_HASH, "name": INFERENCE_KEY_NAME, "label": "sk-or-v1-0e6...1c96",
            "disabled": False, "limit": 20, "limit_remaining": 20, "limit_reset": "monthly",
            "include_byok_in_limit": False, "usage": 0, "usage_daily": 0, "usage_weekly": 0, "usage_monthly": 0,
            "byok_usage": 0, "byok_usage_daily": 0, "byok_usage_weekly": 0, "byok_usage_monthly": 0,
            "created_at": "2026-11-01T00:00:00Z", "updated_at": None, "last_used_at": None, "expires_at": None,
        }],
        "credits": {"total_credits": 20, "total_usage": 0},
        "activity": [],
        "zdr": copy.deepcopy(ZDR),
        "fail": None,  # "keys" | "key" | "credits" | "activity" | "zdr" | "patch": that route answers 500
    }


def next_month_start():
    t = time.gmtime()
    year, month = (t.tm_year + 1, 1) if t.tm_mon == 12 else (t.tm_year, t.tm_mon + 1)
    return f"{year:04d}-{month:02d}-01T00:00:00Z"


def default_gateway():
    """The gateway's read routes the operator scripts use, for tests that need large or odd
    answers without the real gateway (tests/ops-wiring.bats). Set with POST /_gateway."""
    return {
        "pages": [],  # GET /user/daily/activity?page=N answers pages[N-1], has_more while more follow
        "global": {"spend": 0, "max_budget": 32},
        # GET /user/info?user_id=litellm-proxy-budget: the global budget's row, reset on the 1st;
        # null answers 404, as with no max_budget in litellm_settings
        "budget": {"spend": 0, "max_budget": 32},
        "teams": {"team-production": 8, "team-experiments": 24},  # team id: max_budget
        "team_keys": 0,  # how many key rows each /team/info answer carries in .keys, as the real one does
    }


ZDR = zdr_from_config(GATEWAY_CONFIG)
lock = threading.Lock()
state = {"mode": dict(DEFAULT_MODE), "calls_since_mode": 0, "requests": [], "next_id": 1,
         "openrouter": default_openrouter(), "or_requests": [], "gateway": default_gateway()}


def refused(mode, call_number, body):
    """Whether this call gets the mode's refusal."""
    return (
        mode["status"] == 402
        or (mode["fail_after"] is not None and call_number > mode["fail_after"])
        or (mode["refuse_first"] is not None and call_number <= mode["refuse_first"])
        or (mode["refuse_above_tokens"] is not None and body.get("max_tokens", 0) > mode["refuse_above_tokens"])
    )


def usage_for(mode):
    usage = {
        "prompt_tokens": mode["prompt_tokens"],
        "completion_tokens": mode["completion_tokens"],
        "total_tokens": mode["prompt_tokens"] + mode["completion_tokens"],
    }
    if mode["cached_tokens"] is not None:
        usage["prompt_tokens_details"] = {"cached_tokens": mode["cached_tokens"]}
    if mode["cost"] is not None:
        usage["cost"] = mode["cost"]
    return usage


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            return json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return {"_raw": raw.decode("utf-8", "replace")}

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _management(self, method, body=None):
        """OpenRouter's management API. Returns False when the path is not one of its routes."""
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        path = url.path.removeprefix("/api/v1")
        routes = {"/keys": "keys", "/credits": "credits", "/activity": "activity", "/endpoints/zdr": "zdr"}
        if not url.path.startswith("/api/v1/"):
            return False
        # The public model list: no key, not recorded.
        if method == "GET" and path == "/models":
            self._send_json(200, {"data": live_models()})
            return True
        one = re.fullmatch(r"/models/(.+)/endpoints", path)
        if method == "GET" and one:
            data = model_endpoints(one.group(1))
            self._send_json(200 if data else 404, {"data": data} if data else {"error": {"code": 404, "message": "Not found"}})
            return True
        if method == "GET" and path in routes:
            route = routes[path]
        elif re.fullmatch(r"/keys/[^/]+", path):
            route = "patch" if method == "PATCH" else "key"
        else:
            return False
        authorised = self.headers.get("Authorization") == f"Bearer {MANAGEMENT_KEY}"
        with lock:
            state["or_requests"].append({"method": method, "path": url.path, "authorised": authorised,
                                         "body": body, "at": time.time()})
            orstate = state["openrouter"]
            if route != "zdr" and not authorised:
                self._send_json(401, {"error": {"code": 401, "message": "Invalid credentials"}})
                return True
            if orstate["fail"] == route:
                self._send_json(500, {"error": {"code": 500, "message": "Fake OpenRouter error"}})
                return True
            if route == "keys":
                keys = orstate["keys"]
                if query.get("include_disabled", ["false"])[0] != "true":
                    keys = [k for k in keys if not k.get("disabled")]
                self._send_json(200, {"data": keys})
            elif route in ("key", "patch"):
                key = next((k for k in orstate["keys"] if k["hash"] == path.removeprefix("/keys/")), None)
                if key is None:
                    self._send_json(404, {"error": {"code": 404, "message": "Not found"}})
                    return True
                if route == "patch" and "disabled" in (body or {}):
                    key["disabled"] = bool(body["disabled"])
                    key["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self._send_json(200, {"data": key})
            elif route == "credits":
                self._send_json(200, {"data": orstate["credits"]})
            elif route == "activity":
                self._send_json(200, {"data": orstate["activity"]})
            else:
                self._send_json(200, {"data": orstate["zdr"]})
        return True

    def do_PATCH(self):
        if not self._management("PATCH", self._read_json()):
            self._send_json(404, {"error": "not found"})

    def _gateway_read(self):
        """The gateway's read routes (default_gateway). Returns False for any other path."""
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        with lock:
            gw = state["gateway"]
            if url.path == "/user/daily/activity":
                pages = gw["pages"]
                n = int(query.get("page", ["1"])[0])
                page = copy.deepcopy(pages[n - 1]) if 0 < n <= len(pages) else {"results": [], "metadata": {}}
                page.setdefault("metadata", {}).update({"page": n, "has_more": n < len(pages)})
                self._send_json(200, page)
            elif url.path == "/global/spend":
                self._send_json(200, gw["global"])
            elif url.path == "/user/info":
                user = query.get("user_id", [""])[0]
                if user != "litellm-proxy-budget" or gw["budget"] is None:
                    self._send_json(404, {"error": {"message": f"User {user} not found", "code": "404"}})
                else:
                    self._send_json(200, {"user_id": user, "keys": [], "teams": [], "user_info": {
                        "user_id": user, **gw["budget"], "budget_duration": "30d",
                        "budget_reset_at": next_month_start()}})
            elif url.path == "/team/info":
                team = query.get("team_id", [""])[0]
                if team not in gw["teams"]:
                    self._send_json(404, {"error": "team not found"})
                else:
                    keys = [{"token": f"{i:064x}", "key_alias": f"key-{i}", "team_id": team, "spend": 0,
                             "models": [], "metadata": {"note": "x" * 200}} for i in range(gw["team_keys"])]
                    self._send_json(200, {"team_id": team, "keys": keys, "team_info": {
                        "team_id": team, "team_alias": team, "spend": 0, "max_budget": gw["teams"][team],
                        "budget_duration": "30d", "budget_reset_at": next_month_start()}})
            else:
                return False
        return True

    def do_GET(self):
        if self._management("GET") or self._gateway_read():
            return
        if self.path == "/_openrouter/requests":
            with lock:
                self._send_json(200, state["or_requests"])
        elif self.path == "/_requests":
            with lock:
                self._send_json(200, state["requests"])
        elif self.path == "/health":
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(404, {"error": "not found"})

    def do_DELETE(self):
        if self.path == "/_requests":
            with lock:
                state["requests"].clear()
            self._send_json(200, {"cleared": True})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        body = self._read_json()
        if self.path == "/_mode":
            with lock:
                state["mode"] = {**DEFAULT_MODE, **{k: v for k, v in body.items() if k in DEFAULT_MODE}}
                state["calls_since_mode"] = 0
            self._send_json(200, state["mode"])
            return
        if self.path == "/_gateway":
            with lock:
                fresh = default_gateway()
                state["gateway"] = {**fresh, **{k: v for k, v in body.items() if k in fresh}}
            self._send_json(200, {"pages": len(state["gateway"]["pages"])})
            return
        if self.path == "/_openrouter":
            with lock:
                fresh = default_openrouter()
                state["openrouter"] = {**fresh, **{k: v for k, v in body.items() if k in fresh}}
                state["or_requests"].clear()
            self._send_json(200, {"ok": True})
            return

        with lock:
            state["requests"].append({"path": self.path, "headers": dict(self.headers), "body": body, "at": time.time()})
            mode = dict(state["mode"])
            state["calls_since_mode"] += 1
            call_number = state["calls_since_mode"]
            gen_id = f"gen-fake-{state['next_id']}"
            state["next_id"] += 1

        with lock:
            disabled = any(k.get("disabled") for k in state["openrouter"]["keys"] if k.get("name") == INFERENCE_KEY_NAME)
        if disabled:
            self._send_json(401, {"error": DISABLED_KEY_ERROR})
            return
        status = mode["status"]
        if refused(mode, call_number, body):
            code, error = REFUSALS[mode["refusal"]]
            self._send_json(code, {"error": {"code": code, **error}})
            return
        if mode["delay_ms"]:
            time.sleep(mode["delay_ms"] / 1000)
        if status != 200:
            self._send_json(status, {"error": {"code": status, "message": "Fake upstream error"}})
            return
        if not self.path.endswith("/chat/completions"):
            self._send_json(404, {"error": {"code": 404, "message": "Unknown path"}})
            return

        model = body.get("model", "")
        if body.get("stream"):
            self._stream(gen_id, model, mode)
            return
        self._send_json(200, {
            "id": gen_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "fake reply"}, "finish_reason": "stop"}],
            "usage": usage_for(mode),
        })

    def _stream(self, gen_id, model, mode):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        base = {"id": gen_id, "object": "chat.completion.chunk", "created": int(time.time()), "model": model}
        chunks = [
            {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": "fake reply"}, "finish_reason": None}]},
            {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            {**base, "choices": [], "usage": usage_for(mode)},
        ]
        for chunk in chunks:
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
