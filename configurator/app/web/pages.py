"""Routes for the page. /metrics needs no password: Prometheus scrapes it on the LAN."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from app.auth import require_session

from app.services.checks import latest
from app.services.metrics import render_metrics
from app.storage.models import Setting
from app.web.templating import shell, templates

router = APIRouter()


@router.get("/metrics")
def metrics() -> Response:
    if not Setting.get().metrics_enabled:
        return Response(status_code=404)
    return PlainTextResponse(render_metrics(latest("status"), latest("reconcile")),
                             media_type="text/plain; version=0.0.4")


@router.get("/", dependencies=[Depends(require_session)])
def configuration(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "configuration.html", shell(request, "Configuration"))
