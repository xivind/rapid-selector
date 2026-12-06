"""The Jinja2 templates, shared by every route."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

ROOT = Path(__file__).resolve().parents[2]
templates = Jinja2Templates(directory=ROOT / "templates")
STATIC = ROOT / "static"
