"""The Jinja2 templates, shared by every route, and what every page shows (the footer)."""

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.web.filters import FILTERS

ROOT = Path(__file__).resolve().parents[2]
templates = Jinja2Templates(directory=ROOT / "templates")
templates.env.filters.update(FILTERS)
templates.env.globals["display_name"] = lambda name: {"open-webui": "Open WebUI"}.get(name, name)
STATIC = ROOT / "static"


def shell(request: Request, active: str) -> dict:
    """The page shell's values: the active tab, the time, and the footer's commit and LiteLLM version."""
    from app.services.checks import latest

    status = latest("status")
    version = ((status.data or {}).get("running") or {}).get("version") if status else None
    return {"active": active, "now": request.app.state.clock(), "commit": request.app.state.settings.commit,
            "litellm_version": f"v{version}" if version else "unknown"}
