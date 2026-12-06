"""The page's dialogs and actions: HTML fragments for htmx. Each calls the same service function as the API.

A dialog's own route answers with the dialog (into <dialog id="dialog">). A save answers with the whole page,
retargeted to <main>, a toast and closeDialog. Refused: the dialog again, each problem under its field.
Unreachable: the dialog with a banner saying what can't be reached."""

import json
from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.auth import require_session
from app.errors import Problem, Refused, Unreachable
from app.money import format_money
from app.services import modelnames
from app.services.apply import ApplyResult
from app.services.livelist import cached_models, cached_zdr_counts, fresh_endpoints, pickable
from app.services.openrouter import LiveModel
from app.services.rules import check_max_tokens_text, check_model_host_name, check_vmodel_name
from app.services.smoke import estimate, run_smoke
from app.services.snapshot import Snapshot, load_snapshot
from app.web import view
from app.web.filters import ago
from app.web.pages import page_context
from app.web.templating import templates

router = APIRouter(prefix="/fragments", dependencies=[Depends(require_session)])
LISTED = 40  # models shown in the picker's list at once


def render(request: Request, template: str, values: dict) -> HTMLResponse:
    return templates.TemplateResponse(request, template, values)


def page(request: Request, message: str, kind: str = "success") -> HTMLResponse:
    """The whole page, swapped into <main>, with a toast; the dialog closes."""
    r = render(request, "configuration.html", page_context(request))
    r.headers.update({"HX-Retarget": "main", "HX-Reselect": "main", "HX-Reswap": "outerHTML",
                      "HX-Trigger": json.dumps({"toast": {"message": message, "kind": kind}, "closeDialog": True})})
    return r


def saved(request: Request, message: str, result: ApplyResult | None) -> HTMLResponse:
    if result and result.missing:
        return page(request, f"{message} Not everything reached the gateway: see the warnings.", "warning")
    return page(request, message)


def by_field(problems: list[Problem]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for p in problems:
        out.setdefault(p.field, []).append(p.message)
    return out


# Add model and Change model: one dialog, rendered again on every pick.

@dataclass
class AddForm:
    q: str = ""
    model_id: str = ""
    tag: str = ""
    use_as: str = "experiment"
    name: str = ""
    max_tokens: str = ""
    effort: str = ""
    vmodel: str = ""  # set when opened by Change model
    problems: dict = field(default_factory=dict)

    @classmethod
    def read(cls, data) -> "AddForm":
        f = cls(**{k: str(data.get(k) or "") for k in ("q", "model_id", "tag", "use_as", "name", "max_tokens",
                                                         "effort", "vmodel")})
        f.use_as = f.use_as or "experiment"
        return f


def _short(name: str) -> str:
    return name.split(": ", 1)[-1]


def _search(models: list[LiveModel], q: str) -> list[LiveModel]:
    q = q.strip().lower()
    hits = [m for m in models if not m.id.endswith(":free") and (q in m.id.lower() or q in m.name.lower())]
    return sorted(hits, key=lambda m: _short(m.name).lower())


def _effort_options(levels, default: str | None) -> list[tuple[str, str]]:
    return [("", "The model's default" + (f" ({default})" if default else ""))] + [(lv, lv) for lv in levels]


async def _add_values(request: Request, f: AddForm, regenerate: bool) -> dict:
    """Everything the Add model dialog shows. regenerate: fill Name, Max tokens and effort in from the pick."""
    ctx, s = request.app.state.ctx, load_snapshot()
    vmodels = [m for m in s.models if m.kind == "vmodel"]
    if f.vmodel and not f.use_as.startswith("vmodel-"):
        f.use_as = f.vmodel
    current = next((m for m in vmodels if m.name == f.use_as), None)
    values = {"f": f, "s": s, "vmodels": vmodels, "error": None, "listed": [], "more": 0, "sel": None}
    try:
        models, fetched = await cached_models(ctx.openrouter, ctx.clock)
        counts = await cached_zdr_counts(ctx.openrouter, ctx.clock)
        hits = _search(models, f.q)
        values |= {"fetched": ago(fetched, ctx.clock()), "listed": hits[:LISTED], "more": max(0, len(hits) - LISTED),
                   "counts": counts, "short": _short}
        if not f.model_id and current:
            f.model_id = current.openrouter_id
        model = next((m for m in models if m.id == f.model_id), None)
        if model:
            eps = await fresh_endpoints(ctx.openrouter, model.id)
            rows = [(ep, *pickable(ep, s.allowed_hosts)) for ep in eps]
            ok_tags = [ep.tag for ep, ok, _ in rows if ok]
            if f.tag not in ok_tags:
                f.tag = (current.endpoint if current and current.endpoint in ok_tags else (ok_tags or [""])[0])
            ep = next((e for e, _, _ in rows if e.tag == f.tag), None)
            values["sel"] = {"model": model, "rows": rows, "ep": ep}
            if regenerate and ep:
                if f.use_as == "experiment":
                    f.name = f"{model.id.split('/')[-1]}@{ep.host}"
                elif f.use_as != "new-vmodel":
                    f.name = f.use_as
                base = current.max_tokens if current else s.default_max_tokens
                f.max_tokens = str(min(base, ep.max_output) if ep.max_output else base)
                keep = current.reasoning_effort if current else None
                f.effort = keep if keep in ep.effort_levels else ""
    except Unreachable as e:
        values["error"] = f"OpenRouter's live list can't be reached: {e.detail or e}. Try again in a moment."
    sel = values["sel"]
    ep = sel["ep"] if sel else None
    values |= {"efforts": _effort_options(ep.effort_levels, ep.default_effort) if ep and ep.effort_levels else [],
               "action": "/fragments/models/add" if f.use_as in ("experiment", "new-vmodel")
               else "/fragments/models/change/preview",
               "rate": view.rate}
    return values


@router.get("/models/add")
async def add_dialog(request: Request) -> HTMLResponse:
    f = AddForm.read(request.query_params)
    f.vmodel = request.query_params.get("vmodel", "")
    return render(request, "dialogs/add_model.html", await _add_values(request, f, regenerate=True))


@router.get("/models/search")
async def search(request: Request) -> HTMLResponse:
    values = await _add_values(request, AddForm.read(request.query_params), regenerate=False)
    return render(request, "dialogs/model_list.html", values)


@router.get("/models/endpoints")
async def endpoints(request: Request) -> HTMLResponse:
    f = AddForm.read(request.query_params)
    return render(request, "dialogs/add_model.html", await _add_values(request, f, regenerate=True))


async def _refused_add(request: Request, f: AddForm, problems: list[Problem]) -> HTMLResponse:
    f.problems = by_field(problems)
    return render(request, "dialogs/add_model.html", await _add_values(request, f, regenerate=False))


def _max_tokens(f: AddForm) -> tuple[int | None, list[Problem]]:
    return check_max_tokens_text(f.max_tokens, None)


@router.post("/models/add")
async def add(request: Request) -> HTMLResponse:
    f = AddForm.read(await request.form())
    max_tokens, problems = _max_tokens(f)
    if problems:
        return await _refused_add(request, f, problems)
    name = ("vmodel-" + f.name) if f.use_as == "new-vmodel" else f.name
    try:
        result = await modelnames.add_model(request.app.state.ctx, model_id=f.model_id, tag=f.tag, use_as=f.use_as,
                                            name=f.name, max_tokens=max_tokens, effort=f.effort or None)
    except Refused as e:
        return await _refused_add(request, f, e.problems)
    except Unreachable as e:
        return await _refused_add(request, f, [Problem("", f"OpenRouter can't be reached: {e.detail or e}.")])
    return saved(request, f"{name} added.", result)


@router.post("/models/change/preview")
async def change_preview(request: Request) -> HTMLResponse:
    f = AddForm.read(await request.form())
    max_tokens, problems = _max_tokens(f)
    if problems:
        return await _refused_add(request, f, problems)
    try:
        preview = await modelnames.preview_change(request.app.state.ctx, f.use_as, f.model_id, f.tag, max_tokens,
                                                  f.effort or None)
    except Refused as e:
        return await _refused_add(request, f, e.problems)
    except Unreachable as e:
        return await _refused_add(request, f, [Problem("", f"OpenRouter can't be reached: {e.detail or e}.")])
    target = f"{f.model_id.split('/')[-1]}@{f.tag.split('/')[0]}"
    return render(request, "dialogs/change_confirm.html", {"f": f, "p": preview, "target": target})


@router.post("/models/change")
async def change(request: Request) -> HTMLResponse:
    f = AddForm.read(await request.form())
    max_tokens, problems = _max_tokens(f)
    try:
        if problems:
            raise Refused(problems)
        result = await modelnames.change_model(request.app.state.ctx, f.use_as, f.model_id, f.tag, max_tokens,
                                               f.effort or None)
    except Refused as e:
        return await _refused_add(request, f, e.problems)
    except Unreachable as e:
        return await _refused_add(request, f, [Problem("", f"OpenRouter can't be reached: {e.detail or e}.")])
    return saved(request, f"{f.use_as} now points to {f.model_id.split('/')[-1]} on {f.tag}.", result)


@router.post("/check/model/{name}")
async def check_model_field(request: Request, name: str) -> HTMLResponse:
    """The same check as saving, as the field is typed."""
    form, s = await request.form(), load_snapshot()
    if name == "name":
        use_as, value = form.get("use_as") or "experiment", str(form.get("name") or "")
        problems = (check_vmodel_name(value, s) if use_as == "new-vmodel"
                    else check_model_host_name(value, s) if use_as == "experiment" else [])
    elif name == "max_tokens":
        problems = check_max_tokens_text(str(form.get("max_tokens") or ""), None)[1]
    else:
        return HTMLResponse(status_code=404)
    return render(request, "dialogs/errors.html", {"messages": [p.message for p in problems]})


# Edit, Remove, Update price.

def _model(s: Snapshot, name: str):
    return next((m for m in s.models if m.name == name), None)


async def _edit_values(request: Request, name: str, max_tokens: str | None = None, effort: str | None = None,
                       problems: list[Problem] = ()) -> dict | None:
    ctx, s = request.app.state.ctx, load_snapshot()
    m = _model(s, name)
    if m is None:
        return None
    default, error = None, None
    try:
        m = await modelnames.filled(ctx, m)
        models, _ = await cached_models(ctx.openrouter, ctx.clock)
        default = next((x.default_effort for x in models if x.id == m.openrouter_id), None)
    except Unreachable as e:  # the levels of a name from the seed can't be read yet; the default needs no name
        error = f"OpenRouter's live list can't be reached: {e.detail or e}. Try again in a moment."
    return {"m": m, "error": error, "max_tokens": str(m.max_tokens) if max_tokens is None else max_tokens,
            "effort": (m.reasoning_effort or "") if effort is None else effort,
            "efforts": _effort_options(m.effort_levels, default) if m.reasoning else [],
            "problems": by_field(list(problems)), "rate": view.rate}


@router.get("/models/{name}/edit")
async def edit_dialog(request: Request, name: str) -> Response:
    values = await _edit_values(request, name)
    return render(request, "dialogs/edit_model.html", values) if values else Response(status_code=404)


@router.post("/models/{name}/edit")
async def edit(request: Request, name: str) -> Response:
    form = await request.form()
    max_tokens, effort = str(form.get("max_tokens") or ""), str(form.get("effort") or "")
    if _model(load_snapshot(), name) is None:
        return Response(status_code=404)
    try:
        result = await modelnames.edit_model(request.app.state.ctx, name, max_tokens_text=max_tokens,
                                             effort=effort or None)
    except Refused as e:
        values = await _edit_values(request, name, max_tokens, effort, e.problems)
        return render(request, "dialogs/edit_model.html", values)
    return saved(request, f"{name} saved.", result)


@router.get("/models/{name}/remove")
def remove_dialog(request: Request, name: str) -> Response:
    if _model(load_snapshot(), name) is None:
        return Response(status_code=404)
    return render(request, "dialogs/confirm.html", {
        "title": f"Remove {name}?", "action": f"/fragments/models/{name}/remove", "button": "Remove",
        "text": "It goes from the gateway's configuration, and no client can call it once the gateway restarts.",
        "help": "The gateway reads its configuration at start, so a restart banner will show after removing."})


def _error(request: Request, verb: str, e: Exception) -> HTMLResponse:
    text = "; ".join(p.message for p in e.problems) if isinstance(e, Refused) else f"{e}."
    return page(request, f"{verb}: {text}", "error")


@router.post("/models/{name}/remove")
async def remove(request: Request, name: str) -> HTMLResponse:
    try:
        result = await modelnames.remove_model(request.app.state.ctx, name)
    except (Refused, Unreachable) as e:
        return _error(request, f"{name} not removed", e)
    return saved(request, f"{name} removed.", result)


@router.post("/models/{name}/update-price")
async def update_price(request: Request, name: str) -> HTMLResponse:
    try:
        result = await modelnames.update_price(request.app.state.ctx, name)
    except (Refused, Unreachable) as e:
        return _error(request, f"Price of {name} not updated", e)
    return saved(request, f"Price of {name} updated.", result)


@router.post("/apply")
async def apply(request: Request) -> HTMLResponse:
    try:
        result = await modelnames.apply_now(request.app.state.ctx)
    except (Refused, Unreachable) as e:
        return _error(request, "Not applied", e)
    if result.missing:
        return page(request, f"Applied, but {len(result.missing)} step{'s' if len(result.missing) != 1 else ''} "
                             "not applied: see the warnings.", "warning")
    return page(request, "Applied.")


# The smoke test: costs money, so it always asks first, with the estimate.

def _smoke_names(s: Snapshot, names: list[str]):
    picked = [m for m in s.models if m.name in names] if names else [m for m in s.models if m.kind == "vmodel"]
    return picked


@router.get("/smoke")
def smoke_dialog(request: Request) -> HTMLResponse:
    asked = request.query_params.getlist("names")
    names = _smoke_names(load_snapshot(), asked)
    title = f"Test {names[0].name}?" if asked and len(names) == 1 else f"Test all {len(names)} virtual models?"
    return render(request, "dialogs/smoke.html", {"names": names, "title": title, "cost": format_money(estimate(names)),
                                                  "result": None})


@router.post("/smoke")
async def smoke(request: Request) -> HTMLResponse:
    asked = (await request.form()).getlist("names")
    names = _smoke_names(load_snapshot(), [str(n) for n in asked])
    values = {"names": names, "title": "Smoke test", "cost": format_money(estimate(names)), "result": None,
              "error": None}
    try:
        values["result"] = result = await run_smoke(request.app.state.ctx, names)
    except Unreachable as e:
        values["error"] = f"The gateway can't be reached: {e.detail or e}."
        return render(request, "dialogs/smoke.html", values)
    r = render(request, "dialogs/smoke.html", values)
    message = (f"Smoke test passed: {len(names)} name{'s' if len(names) != 1 else ''}, {format_money(result.total)}."
               if result.ok else "Smoke test failed: see the dialog.")
    r.headers["HX-Trigger"] = json.dumps({"toast": {"message": message, "kind": "success" if result.ok else "error"}})
    return r
