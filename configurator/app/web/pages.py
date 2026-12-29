"""The page's routes. /metrics needs no password: Prometheus scrapes it on the LAN."""

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response

from app.auth import require_session
from app.errors import Refused
from app.scheduler import TRIGGERS, run_job_now
from app.services import config, docs, insights
from app.services.checks import LABELS
from app.services.checks import latest
from app.services.metrics import render_metrics
from app.storage.models import Setting
from app.web import view
from app.web.templating import shell, templates

router = APIRouter()
PARTIALS = {"tiles", "warnings", "grid", "models", "budgets", "settings", "rules", "banners"}


@router.get("/metrics")
def metrics() -> Response:
    if not Setting.get().metrics_enabled:
        return Response(status_code=404)
    return PlainTextResponse(render_metrics(latest("status"), latest("prices"), latest("reconcile")),
                             media_type="text/plain; version=0.0.4")


def page_context(request: Request) -> dict:
    return shell(request, "Configuration") | view.configuration(request.app.state.clock())


@router.get("/", dependencies=[Depends(require_session)])
def configuration(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "configuration.html", page_context(request))


@router.get("/fragments/section/{name}", dependencies=[Depends(require_session)])
def partial(request: Request, name: str) -> HTMLResponse:
    """One section, so htmx can refresh it after a change."""
    if name not in PARTIALS:
        return HTMLResponse(status_code=404)
    return templates.TemplateResponse(request, f"partials/{name}.html", page_context(request))


@router.post("/fragments/settings/metrics", dependencies=[Depends(require_session)])
async def toggle_metrics(request: Request) -> HTMLResponse:
    """The switch: no gateway file or LiteLLM change, so it saves at once and shows the new state."""
    on = await config.toggle_metrics()
    message = "Metrics endpoint on: /metrics answers." if on else "Metrics endpoint off: /metrics answers 404."
    return toast(templates.TemplateResponse(request, "partials/settings.html", page_context(request)), message)


def toast(response: Response, message: str, kind: str = "success") -> Response:
    """Shows message in the page's toast (configurator.js listens for the "toast" event)."""
    response.headers["HX-Trigger"] = json.dumps({"toast": {"message": message, "kind": kind}})
    return response


@router.post("/fragments/checks/{name}/run", dependencies=[Depends(require_session)])
async def run_check(request: Request, name: str) -> Response:
    """Run now: the whole page comes back, and the buttons swap its <main> (hx-select)."""
    if name not in TRIGGERS:
        return Response(status_code=404)
    try:
        await run_job_now(request.app.state.ctx, name)
        message, kind = f"{LABELS[name]} ran.", "success"
    except Refused as e:
        message, kind = e.problems[0].message, "error"
    return toast(templates.TemplateResponse(request, "configuration.html", page_context(request)), message, kind)


def insights_context(request: Request, editing: bool = False) -> dict:
    settings = request.app.state.settings
    text = insights.read_findings(settings.config_dir)
    facts = insights.read_facts(settings.provider_facts)
    return shell(request, "Insights") | {
        "editing_findings": editing, "findings_text": text, "findings_html": insights.render_markdown(text),
        "has_findings": insights.has_findings(settings.config_dir),
        "facts": insights.render_markdown(facts) if facts else ""}


@router.get("/insights", dependencies=[Depends(require_session)])
def insights_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "insights.html", insights_context(request))


@router.get("/docs", dependencies=[Depends(require_session)])
def docs_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "docs.html", shell(request, "Docs") | {
        "docs": docs.load_docs(request.app.state.settings.docs_dir)})


@router.get("/images/{name}", dependencies=[Depends(require_session)])
def drawing(request: Request, name: str) -> Response:
    """The documents' drawings: images/<name> leads here from /docs, and to docs/images/ on GitHub."""
    path = request.app.state.settings.docs_dir / "images" / name
    return FileResponse(path) if path.is_file() else Response(status_code=404)


@router.get("/fragments/insights/findings", dependencies=[Depends(require_session)])
def findings_card(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "partials/findings.html", insights_context(request))


@router.get("/fragments/insights/findings/edit", dependencies=[Depends(require_session)])
def findings_form(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "partials/findings.html", insights_context(request, editing=True))


@router.post("/fragments/insights/findings", dependencies=[Depends(require_session)])
async def save_findings(request: Request) -> HTMLResponse:
    text = str((await request.form()).get("text") or "")
    try:
        insights.write_findings(request.app.state.settings.config_dir, text)
    except Refused as e:
        context = insights_context(request, editing=True) | {"findings_text": text}
        return toast(templates.TemplateResponse(request, "partials/findings.html", context),
                     e.problems[0].message, "error")
    return toast(templates.TemplateResponse(request, "partials/findings.html", insights_context(request)),
                 "Findings saved.")
