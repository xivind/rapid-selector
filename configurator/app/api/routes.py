"""The JSON API: one route per page action, calling the same service functions, for agents and scripts.

Bearer only (the configurator's password). Money is exact text, never a float. Refused → 422 with the problems;
Unreachable → 503; the gateway refusing → 502. The reference is /api/openapi.json (no HTML page: FastAPI's loads
its scripts from a CDN, and the page loads nothing from the internet)."""

from collections import Counter
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_bearer
from app.errors import GatewayRefused, Problem, Refused, Unreachable
from app.scheduler import TRIGGERS, run_job_now
from app.services import checks, clients, config, insights, modelnames
from app.services.apply import ApplyResult
from app.services.livelist import cached_models, cached_zdr_endpoints, fresh_endpoints, pickable
from app.services.smoke import estimate, run_smoke
from app.services.snapshot import load_snapshot
from app.storage.models import State
from app.web.view import warning_title

router = APIRouter(prefix="/api", dependencies=[Depends(require_bearer)], tags=["configurator"])


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NotFound(Exception):
    pass


def _text(d: Decimal | None) -> str | None:
    return None if d is None else format(d, "f")


def _iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def _applied(result: ApplyResult | None) -> dict:
    """What a save did: None until the first Apply, else whether the file changed and what didn't reach LiteLLM."""
    return {"applied": None if result is None else {"file_changed": result.file_changed, "missing": result.missing}}


def _run(run) -> dict | None:
    return None if run is None else {"check": run.check, "ran_at": _iso(run.ran_at), "ok": run.ok, "data": run.data}


def _known_model(name: str):
    if not any(m.name == name for m in load_snapshot().models):
        raise NotFound(name)


def _known_client(name: str):
    if not any(c.name == name for c in load_snapshot().clients):
        raise NotFound(name)


@router.get("/configuration")
def configuration(request: Request) -> dict:
    s = load_snapshot()
    now = request.app.state.clock()
    return {
        "applied": bool(State.read("applied_once", False)),
        "models": [{"name": m.name, "kind": m.kind, "default": m.default, "openrouter_id": m.openrouter_id,
                    "endpoint": m.endpoint, "input_price": _text(m.input_price), "output_price": _text(m.output_price),
                    "cache_read_price": _text(m.cache_read_price), "max_tokens": m.max_tokens,
                    "reasoning": m.reasoning, "reasoning_effort": m.reasoning_effort, "max_output": m.max_output,
                    "effort_levels": list(m.effort_levels)} for m in s.models],
        "clients": [{"name": c.name, "team": c.team, "key": f"key-{c.name}", "budget": _text(c.budget), "rpm": c.rpm,
                     "tpm": c.tpm, "models": sorted(c.models), "builtin": c.builtin} for c in s.clients],
        "budgets": {"global": _text(s.global_budget), "production": _text(s.team_budgets["production"]),
                    "experiments": _text(s.team_budgets["experiments"])},
        "settings": {"allowed_hosts": list(s.allowed_hosts), "default_max_tokens": s.default_max_tokens,
                     "retention_days": s.retention_days, "inference_key_name": s.inference_key_name,
                     "management_key_expires": _iso(s.management_key_expires), "metrics_enabled": s.metrics_enabled},
        "warnings": [{"kind": w.kind, "title": warning_title(w), "text": w.text, "action": w.action}
                     for w in checks.warnings(now)],
        "runs": {name: _run(checks.latest(name)) for name in ("status", "prices", "reconcile")},
    }


@router.get("/live/models")
async def live_models(request: Request) -> dict:
    ctx = request.app.state.ctx
    models, fetched = await cached_models(ctx.openrouter, ctx.clock)
    counts = Counter(ep.model_id for ep in await cached_zdr_endpoints(ctx.openrouter, ctx.clock))
    return {"fetched_at": _iso(fetched),
            "models": [{"id": m.id, "name": m.name, "reasoning": m.reasoning, "effort_levels": list(m.effort_levels),
                        "default_effort": m.default_effort, "zero_retention_endpoints": counts.get(m.id, 0)}
                       for m in models]}


@router.get("/live/models/{model_id:path}/endpoints")
async def live_endpoints(request: Request, model_id: str) -> dict:
    s = load_snapshot()
    out = []
    for ep in await fresh_endpoints(request.app.state.ctx.openrouter, model_id):
        ok, reason = pickable(ep, s.allowed_hosts)
        out.append({"tag": ep.tag, "host": ep.host, "prompt": _text(ep.prompt), "completion": _text(ep.completion),
                    "cache_read": _text(ep.cache_read), "caches": ep.caches, "zdr": ep.zdr,
                    "max_output": ep.max_output, "effort_levels": list(ep.effort_levels),
                    "default_effort": ep.default_effort, "pickable": ok, "reason": None if ok else reason})
    return {"model_id": model_id, "endpoints": out}


class AddModel(Body):
    model_id: str
    tag: str
    use_as: str = "experiment"  # "experiment", "new-vmodel" (name is the part after vmodel-), or a virtual model
    name: str = ""
    max_tokens: int
    effort: str | None = None


@router.post("/models", status_code=201)
async def add_model(request: Request, body: AddModel) -> dict:
    result = await modelnames.add_model(request.app.state.ctx, model_id=body.model_id, tag=body.tag,
                                        use_as=body.use_as, name=body.name, max_tokens=body.max_tokens,
                                        effort=body.effort)
    name = "vmodel-" + body.name if body.use_as == "new-vmodel" else (
        body.name if body.use_as == "experiment" else body.use_as)
    return {"name": name} | _applied(result)


class Change(Body):
    model_id: str
    tag: str
    max_tokens: int | None = None
    effort: str | None = None


@router.post("/models/{vmodel}/change/preview")
async def change_preview(request: Request, vmodel: str, body: Change) -> dict:
    p = await modelnames.preview_change(request.app.state.ctx, vmodel, body.model_id, body.tag, body.max_tokens,
                                        body.effort)
    return {"rows": [list(r) for r in p.rows], "dearer": p.dearer, "factor_range": p.factor_range,
            "budget_note": p.budget_note,
            "callers": [{"client": c, "team": t, "budget": b} for c, t, b in p.callers],
            "rules_passed": p.rules_passed, "title_warning": p.title_warning}


@router.post("/models/{vmodel}/change")
async def change(request: Request, vmodel: str, body: Change) -> dict:
    _known_model(vmodel)
    max_tokens = body.max_tokens or load_snapshot().model(vmodel).max_tokens
    result = await modelnames.change_model(request.app.state.ctx, vmodel, body.model_id, body.tag, max_tokens,
                                           body.effort)
    return {"name": vmodel} | _applied(result)


class EditModel(Body):
    max_tokens: int | None = None
    effort: str | None = None  # null: the model's default; left out: unchanged


@router.patch("/models/{name}")
async def edit_model(request: Request, name: str, body: EditModel) -> dict:
    _known_model(name)
    m = load_snapshot().model(name)
    max_tokens = body.max_tokens if body.max_tokens is not None else m.max_tokens
    effort = body.effort if "effort" in body.model_fields_set else m.reasoning_effort
    result = await modelnames.edit_model(request.app.state.ctx, name, max_tokens_text=str(max_tokens), effort=effort)
    return {"name": name} | _applied(result)


@router.delete("/models/{name}")
async def remove_model(request: Request, name: str) -> dict:
    _known_model(name)
    return {"name": name} | _applied(await modelnames.remove_model(request.app.state.ctx, name))


@router.post("/models/{name}/update-price")
async def update_price(request: Request, name: str) -> dict:
    _known_model(name)
    return {"name": name} | _applied(await modelnames.update_price(request.app.state.ctx, name))


@router.post("/apply")
async def apply(request: Request) -> dict:
    result = await modelnames.apply_now(request.app.state.ctx)
    return {"file_changed": result.file_changed, "missing": result.missing}


class NewClient(Body):
    name: str
    team: str
    budget: str
    rpm: int | None = None
    tpm: int | None = None
    models: list[str] = []


def _limit(v: int | None) -> str:
    return "" if v is None else str(v)


@router.post("/clients", status_code=201)
async def new_client(request: Request, body: NewClient) -> JSONResponse:
    key = await clients.new_client(request.app.state.ctx, name=body.name, team=body.team, budget_text=body.budget,
                                   rpm_text=_limit(body.rpm), tpm_text=_limit(body.tpm), models=body.models)
    # The key is in this answer only: nothing keeps it.
    return JSONResponse({"name": key.name, "key_name": f"key-{key.name}", "key": key.key_value,
                         "summary": key.summary}, status_code=201, headers={"Cache-Control": "no-store"})


class EditClient(Body):
    budget: str | None = None
    rpm: int | None = None
    tpm: int | None = None
    models: list[str] | None = None


@router.patch("/clients/{name}")
async def edit_client(request: Request, name: str, body: EditClient) -> dict:
    _known_client(name)
    c = load_snapshot().client(name)
    given = body.model_fields_set
    result = await clients.edit_client(
        request.app.state.ctx, name, budget_text=body.budget if body.budget is not None else _text(c.budget),
        rpm_text=_limit(body.rpm if "rpm" in given else c.rpm), tpm_text=_limit(body.tpm if "tpm" in given else c.tpm),
        models=body.models if body.models is not None else sorted(c.models))
    return {"name": name} | _applied(result)


@router.delete("/clients/{name}")
async def delete_client(request: Request, name: str) -> dict:
    _known_client(name)
    await clients.delete_client(request.app.state.ctx, name)
    return {"name": name, "deleted": True}


@router.delete("/unknown-keys/{hash_}")
async def delete_unknown_key(request: Request, hash_: str) -> dict:
    await clients.delete_unknown_key(request.app.state.ctx, hash_)
    return {"hash": hash_, "deleted": True}


class Budgets(Body):
    global_: str = Field(alias="global")  # USD a month, as text: "10", "2.50"
    production: str
    experiments: str


@router.put("/budgets")
async def budgets(request: Request, body: Budgets) -> dict:
    result = await config.edit_budgets(request.app.state.ctx, body.global_, body.production, body.experiments)
    return {"saved": True} | _applied(result)


class Settings(Body):
    allowed_hosts: list[str]
    default_max_tokens: int
    retention_days: int
    inference_key_name: str
    management_key_expires: str | None = None
    metrics_enabled: bool = False


@router.put("/settings")
async def settings(request: Request, body: Settings) -> dict:
    result = await config.edit_settings(
        request.app.state.ctx, allowed_hosts_text=" ".join(body.allowed_hosts),
        default_max_tokens_text=str(body.default_max_tokens), retention_text=str(body.retention_days),
        inference_key_name=body.inference_key_name, management_key_expires_text=body.management_key_expires or "",
        metrics_enabled=body.metrics_enabled)
    return {"saved": True} | _applied(result)


@router.post("/checks/{name}/run")
async def run_check(request: Request, name: str) -> dict:
    if name not in TRIGGERS:
        raise NotFound(name)
    return _run(await run_job_now(request.app.state.ctx, name))


class Smoke(Body):
    names: list[str] = []  # empty: every virtual model
    confirm_cost_usd: str


@router.post("/smoke")
async def smoke(request: Request, body: Smoke) -> dict:
    """Costs real money: refused unless confirm_cost_usd is the current estimate, so a caller has seen the price."""
    s = load_snapshot()
    for n in body.names:
        _known_model(n)
    names = [m for m in s.models if m.name in body.names] if body.names else [m for m in s.models if m.kind == "vmodel"]
    cost = estimate(names)
    try:
        confirmed = Decimal(body.confirm_cost_usd) == cost
    except InvalidOperation:
        confirmed = False
    if not confirmed:
        raise Refused([Problem("confirm_cost_usd", f"Not the estimate: the test costs about {_text(cost)} USD. "
                                                   "Send that as confirm_cost_usd to run it.")])
    result = await run_smoke(request.app.state.ctx, names)
    return {"ok": result.ok, "total_usd": _text(result.total), "failures": result.failures,
            "rows": [{"name": n, "status": st, "cost_usd": _text(c)} for n, st, c in result.rows],
            "refusals": [{"what": w, "status": st, "refused": ok} for w, st, ok in result.refusals]}


class Findings(Body):
    text: str


@router.get("/insights/findings")
def get_findings(request: Request) -> dict:
    config_dir = request.app.state.settings.config_dir
    return {"text": insights.read_findings(config_dir), "saved": insights.has_findings(config_dir)}


@router.put("/insights/findings")
def put_findings(request: Request, body: Findings) -> dict:
    insights.write_findings(request.app.state.settings.config_dir, body.text)
    return {"saved": True}


@router.get("/openapi.json", include_in_schema=False)
def reference(request: Request) -> dict:
    return get_openapi(title="rapidselector-configurator API", version="1", routes=router.routes,
                       description=__doc__)


def install(app: FastAPI) -> None:
    app.include_router(router)

    @app.exception_handler(Refused)
    async def refused(request: Request, exc: Refused) -> JSONResponse:
        return JSONResponse({"problems": [{"field": p.field, "message": p.message} for p in exc.problems]},
                            status_code=422)

    @app.exception_handler(Unreachable)
    async def unreachable(request: Request, exc: Unreachable) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=503)

    @app.exception_handler(GatewayRefused)
    async def gateway_refused(request: Request, exc: GatewayRefused) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=502)

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse({"error": f"No such name: {exc}."}, status_code=404)
