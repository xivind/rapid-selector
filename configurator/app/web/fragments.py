"""The page's dialogs and actions: HTML fragments for htmx. Each calls the same service function as the API.

A dialog's own route answers with the dialog (into <dialog id="dialog">). A save answers with the whole page,
retargeted to <main>, a toast, and closeDialog after the swap. Refused: the dialog again, each problem under its field.
Unreachable: the dialog with a banner saying what can't be reached."""

import json
from dataclasses import dataclass, field
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.auth import require_session
from app.errors import GatewayRefused, Problem, Refused, Unreachable
from app.money import format_budget, format_money
from app.services import clients, config, modelnames
from app.services.apply import ApplyResult
from app.services.livelist import cached_models, cached_pickable_counts, fresh_endpoints, pickable
from app.services.openrouter import LiveModel
from app.services.rules import (check_budget_text, check_client_budget, check_client_name, check_limit_text,
                                check_max_tokens_text, check_model_host_name, check_remove_host, check_vmodel_name)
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
    # The dialog closes after the swap: closed before it, its Save button leaves the page and htmx cannot
    # resolve HX-Retarget from it, so nothing is swapped.
    r.headers.update({"HX-Retarget": "main", "HX-Reselect": "main", "HX-Reswap": "outerHTML",
                      "HX-Trigger": json.dumps({"toast": {"message": message, "kind": kind}}),
                      "HX-Trigger-After-Swap": json.dumps({"closeDialog": True})})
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
    vmodels = [m for m in view.shown_order(s.models) if m.kind == "vmodel"]
    if f.vmodel and not f.use_as.startswith("vmodel-"):
        f.use_as = f.vmodel
    current = next((m for m in vmodels if m.name == f.use_as), None)
    values = {"f": f, "s": s, "vmodels": vmodels, "error": None, "listed": [], "more": 0, "sel": None}
    try:
        models, fetched = await cached_models(ctx.openrouter, ctx.clock)
        counts = await cached_pickable_counts(ctx.openrouter, ctx.clock, s.allowed_hosts)
        hits = [m for m in _search(models, f.q) if counts[m.id]]  # only models with an endpoint to pick
        values |= {"fetched": ago(fetched, ctx.clock()), "listed": hits[:LISTED], "more": max(0, len(hits) - LISTED),
                   "counts": counts, "short": _short}
        if not f.model_id and current:
            f.model_id = current.openrouter_id
        model = next((m for m in models if m.id == f.model_id), None)
        if model:
            eps = await fresh_endpoints(ctx.openrouter, model.id)
            if not eps:
                f.problems.setdefault("endpoint", ["No longer on OpenRouter's live list."])
            # The ones that can be picked first (the mockup), each kind in OpenRouter's order.
            rows = sorted(((ep, *pickable(ep, s.allowed_hosts)) for ep in eps), key=lambda r: not r[1])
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
    shown = view.shown_order(s.models)
    picked = [m for m in shown if m.name in names] if names else [m for m in shown if m.kind == "vmodel"]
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


# Clients.

@dataclass
class ClientForm:
    name: str = ""
    team: str = "production"
    models: list = field(default_factory=list)
    budget: str = ""
    rpm: str = ""
    tpm: str = ""
    problems: dict = field(default_factory=dict)

    @classmethod
    def read(cls, data) -> "ClientForm":
        team = str(data.get("team") or "production")
        return cls(name=str(data.get("name") or ""), team=team, models=[str(m) for m in data.getlist("models")],
                   budget=str(data.get("budget") or ""), rpm=str(data.get("rpm") or ""), tpm=str(data.get("tpm") or ""))

    @classmethod
    def of(cls, c) -> "ClientForm":
        return cls(name=c.name, team=c.team, models=sorted(c.models), budget=format(c.budget, "f"),
                   rpm="" if c.rpm is None else str(c.rpm), tpm="" if c.tpm is None else str(c.tpm))


def _left(s: Snapshot, team: str, editing: str | None) -> str:
    total = s.team_budgets.get(team)
    if total is None:
        return ""
    left = total - sum((c.budget for c in s.clients if c.team == team and c.name != editing), Decimal(0))
    return f"Team {team} has {format_budget(left)} left of {format_budget(total)}."


def _name_help(name: str) -> str:
    return f"Lowercase letters, digits and -. The key is named after it: key-{name or '<name>'}."


def _client_values(c: ClientForm, editing=None, error: str | None = None) -> dict:
    s = load_snapshot()
    return {"c": c, "editing": editing, "error": error, "vmodels": [m.name for m in view.shown_order(s.models) if m.kind == "vmodel"],
            "budget_help": _left(s, c.team, editing.name if editing else None), "name_help": _name_help(c.name),
            "limits": view.limits_text(editing) if editing else ""}


def _client(name: str):
    return next((c for c in load_snapshot().clients if c.name == name), None)


@router.get("/clients/new")
def new_client_dialog(request: Request) -> HTMLResponse:
    return render(request, "dialogs/new_client.html", _client_values(ClientForm.read(request.query_params)))


@router.post("/clients/new")
async def new_client(request: Request) -> HTMLResponse:
    c = ClientForm.read(await request.form())
    ctx = request.app.state.ctx
    try:
        key = await clients.new_client(ctx, name=c.name, team=c.team, budget_text=c.budget, rpm_text=c.rpm,
                                       tpm_text=c.tpm, models=c.models)
    except Refused as e:
        c.problems = by_field(e.problems)
        return render(request, "dialogs/new_client.html", _client_values(c))
    except (Unreachable, GatewayRefused) as e:
        return render(request, "dialogs/new_client.html", _client_values(c, error=f"No key was made: {e}."))
    settings = ctx.settings
    base_url = (f"http://{settings.lan_address}:{settings.gateway_port}/v1"
                if settings.lan_address and settings.gateway_port else "http://[gateway address]:[port]/v1")
    model = c.models[0] if c.team == "production" and len(c.models) == 1 else (
        "one of " + ", ".join(sorted(c.models)) if c.team == "production" else "any name in the Models list")
    r = render(request, "dialogs/client_key.html", page_context(request) | {"key": key, "base_url": base_url,
                                                                            "model": model})
    r.headers["Cache-Control"] = "no-store"
    return r


@router.get("/clients/{name}/edit")
def edit_client_dialog(request: Request, name: str) -> Response:
    old = _client(name)
    if old is None:
        return Response(status_code=404)
    c = ClientForm.of(old)
    if "team" in request.query_params:  # a pill was toggled: the form as it is now
        c = ClientForm.read(request.query_params)
        c.name, c.team = old.name, old.team
    return render(request, "dialogs/new_client.html", _client_values(c, old))


@router.post("/clients/{name}/edit")
async def edit_client(request: Request, name: str) -> Response:
    old = _client(name)
    if old is None:
        return Response(status_code=404)
    c = ClientForm.read(await request.form())
    c.name, c.team = old.name, old.team
    if old.builtin:  # fixed models: the dialog shows them, edit_client keeps them
        c.models = sorted(old.models)
    try:
        result = await clients.edit_client(request.app.state.ctx, name, budget_text=c.budget, rpm_text=c.rpm,
                                           tpm_text=c.tpm, models=c.models)
    except Refused as e:
        c.problems = by_field(e.problems)
        return render(request, "dialogs/new_client.html", _client_values(c, old))
    except Unreachable as e:
        return render(request, "dialogs/new_client.html", _client_values(c, old, error=f"Nothing was saved: {e}."))
    return saved(request, f"{view.display_name(name)} saved.", result)


@router.get("/clients/{name}/delete")
def delete_client_dialog(request: Request, name: str) -> Response:
    c = _client(name)
    if c is None or c.builtin:
        return Response(status_code=404)
    return render(request, "dialogs/confirm.html", {
        "title": f"Delete {name}?", "action": f"/fragments/clients/{name}/delete", "button": "Delete",
        "text": f"Its key key-{name} is deleted in LiteLLM at once: every call with it fails from then on.",
        "help": "For a new key, create the client again: the new key is shown once."})


@router.post("/clients/{name}/delete")
async def delete_client(request: Request, name: str) -> HTMLResponse:
    try:
        await clients.delete_client(request.app.state.ctx, name)
    except (Refused, Unreachable, GatewayRefused) as e:
        return _error(request, f"{name} not deleted", e)
    return page(request, f"{name} deleted, with its key.")


def _unknown_alias(hash_: str) -> str | None:
    from app.services.checks import latest

    run = latest("status")
    for k in ((run.data or {}).get("unknown_keys") or []) if run else []:
        if k["hash"] == hash_:
            return k["alias"] or hash_[:8]
    return None


@router.get("/keys/{hash_}/delete")
def delete_key_dialog(request: Request, hash_: str) -> Response:
    alias = _unknown_alias(hash_)
    if alias is None:
        return Response(status_code=404)
    return render(request, "dialogs/confirm.html", {
        "title": f"Delete {alias}?", "action": f"/fragments/keys/{hash_}/delete", "button": "Delete key",
        "text": f"{alias} is in LiteLLM but not in this configuration, and can spend from its team. Deleting it "
                "makes every call with it fail.",
        "help": "Only keys the last status check found unknown can be deleted here."})


@router.post("/keys/{hash_}/delete")
async def delete_key(request: Request, hash_: str) -> HTMLResponse:
    alias = _unknown_alias(hash_) or hash_[:8]
    try:
        await clients.delete_unknown_key(request.app.state.ctx, hash_)
    except (Refused, Unreachable, GatewayRefused) as e:
        return _error(request, f"{alias} not deleted", e)
    return page(request, f"{alias} deleted.")


# Budgets and settings.

BUDGET_FIELDS = ["global_budget", "production_budget", "experiments_budget"]


def _budget_values(s: Snapshot, values: dict | None = None, problems: list[Problem] = ()) -> dict:
    given = {t: sum((c.budget for c in s.clients if c.team == t), Decimal(0)) for t in ("production", "experiments")}
    fields = [("global_budget", "Global",
               f"Given out to the teams: {format_budget(sum(s.team_budgets.values(), Decimal(0)))}."),
              ("production_budget", "Team production", f"Given out to its clients: {format_budget(given['production'])}."),
              ("experiments_budget", "Team experiments",
               f"Given out to its clients: {format_budget(given['experiments'])}.")]
    def placed(p: Problem) -> Problem:  # rules 9 and 10 come from the whole check: put them under their field
        for prefix, f in (("The teams' budgets", "global_budget"), ("Team production's", "production_budget"),
                          ("Team experiments'", "experiments_budget")):
            if not p.field and p.message.startswith(prefix):
                return Problem(f, p.message)
        return p

    found = by_field([placed(p) for p in problems])
    return {"fields": fields, "problems": found,
            "other": [m for f, ms in found.items() if f not in BUDGET_FIELDS for m in ms],
            "values": values or {"global_budget": format(s.global_budget, "f"),
                                 "production_budget": format(s.team_budgets["production"], "f"),
                                 "experiments_budget": format(s.team_budgets["experiments"], "f")}}


@router.get("/budgets")
def budgets_dialog(request: Request) -> HTMLResponse:
    return render(request, "dialogs/edit_budgets.html", _budget_values(load_snapshot()))


@router.post("/budgets")
async def budgets(request: Request) -> HTMLResponse:
    form = await request.form()
    values = {k: str(form.get(k) or "") for k in BUDGET_FIELDS}
    try:
        result = await config.edit_budgets(request.app.state.ctx, values["global_budget"], values["production_budget"],
                                           values["experiments_budget"])
    except Refused as e:
        return render(request, "dialogs/edit_budgets.html", _budget_values(load_snapshot(), values, e.problems))
    except Unreachable as e:
        return render(request, "dialogs/edit_budgets.html",
                      _budget_values(load_snapshot(), values, [Problem("", f"Nothing was saved: {e}.")]))
    return saved(request, "Budgets saved.", result)


SETTING_FIELDS = [
    ("allowed_hosts", "Allowed hosts", "Hosts a name may be pinned to, separated by spaces. Must match the allowed "
                                       "providers in your OpenRouter account."),
    ("default_max_tokens", "Default max tokens", "Output limit for a call that sets none."),
    ("retention_days", "Spend log retention, days", "How long LiteLLM keeps each call in its spend log."),
    ("inference_key_name", "Inference key name", "The OpenRouter key the gateway uses, as OpenRouter names it."),
    ("management_key_expires", "Management key expires",
     "YYYY-MM-DD, or empty. Only needed when OpenRouter doesn't report the key's expiry."),
]


def _settings_values(request: Request, values: dict | None = None, problems: list[Problem] = ()) -> dict:
    s = load_snapshot()
    found = by_field(list(problems))
    ids = [f for f, _, _ in SETTING_FIELDS]
    return page_context(request) | {
        "editing_settings": True, "settings_fields": SETTING_FIELDS, "settings_problems": found,
        "settings_other": [m for f, ms in found.items() if f not in ids for m in ms],
        "settings_values": values or {
            "allowed_hosts": " ".join(s.allowed_hosts), "default_max_tokens": str(s.default_max_tokens),
            "retention_days": str(s.retention_days), "inference_key_name": s.inference_key_name,
            "management_key_expires": s.management_key_expires.isoformat() if s.management_key_expires else ""}}


@router.get("/settings")
def settings_form(request: Request) -> HTMLResponse:
    return render(request, "partials/settings.html", _settings_values(request))


@router.post("/settings")
async def settings(request: Request) -> HTMLResponse:
    form = await request.form()
    values = {f: str(form.get(f) or "") for f, _, _ in SETTING_FIELDS}
    try:
        result = await config.edit_settings(
            request.app.state.ctx, allowed_hosts_text=values["allowed_hosts"],
            default_max_tokens_text=values["default_max_tokens"], retention_text=values["retention_days"],
            inference_key_name=values["inference_key_name"],
            management_key_expires_text=values["management_key_expires"],
            metrics_enabled=load_snapshot().metrics_enabled)
    except Refused as e:
        return render(request, "partials/settings.html", _settings_values(request, values, e.problems))
    return saved(request, "Settings saved.", result)


# The field checks: the same rules as saving, as the field is typed.

def _client_check(name: str, form, s: Snapshot) -> tuple[list[Problem], str] | None:
    editing = form.get("editing") or None
    if name == "name":
        value = str(form.get("name") or "")
        return check_client_name(value, s), _name_help(value)
    team = str(form.get("team") or "production")
    if name == "budget":
        budget, problems = check_budget_text(str(form.get("budget") or ""))
        if budget is not None and team in s.team_budgets:
            problems = check_client_budget(team, budget, s, editing=editing)
        return problems, _left(s, team, editing)
    if name in ("rpm", "tpm"):
        return check_limit_text(str(form.get(name) or ""), True, field=name)[1], ""
    return None


def _settings_check(name: str, form, s: Snapshot) -> list[Problem] | None:
    value = str(form.get(name) or "")
    if name == "allowed_hosts":
        hosts = value.split()
        if not hosts or not all(config._HOST.fullmatch(h) for h in hosts):
            return [Problem(name, "Host names: lowercase letters, digits and - only.")]
        return [p for host in s.allowed_hosts if host not in hosts for p in check_remove_host(host, s)]
    if name in ("default_max_tokens", "retention_days"):
        return config._whole(value, name)[1]
    if name in ("inference_key_name", "management_key_expires"):
        return []  # checked on save: empty name, or a date that doesn't parse
    return None


@router.post("/check/{group}/{name}")
async def check_field(request: Request, group: str, name: str) -> Response:
    if group == "model":
        return await check_model_field(request, name)
    form, s = await request.form(), load_snapshot()
    found, help_text = None, ""
    if group == "client":
        checked = _client_check(name, form, s)
        if checked is not None:
            found, help_text = checked
    elif group == "budgets" and name in BUDGET_FIELDS:
        found = check_budget_text(str(form.get(name) or ""), field=name)[1]
    elif group == "settings":
        found = _settings_check(name, form, s)
        help_text = next((h for f, _, h in SETTING_FIELDS if f == name), "")
    if found is None:
        return HTMLResponse(status_code=404)
    return render(request, "dialogs/errors.html", {"messages": [p.message for p in found], "help": help_text})
