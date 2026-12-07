"""The FastAPI app: create_app() for tests, app_from_env() for uvicorn --factory."""

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import auth
from app.clock import Clock, utcnow
from app.logging_setup import configure_logging
from app.scheduler import _job, build_scheduler
from app.services.context import CheckContext
from app.services.litellm import LiteLLMClient
from app.services.openrouter import OpenRouterClient
from app.services.seed import seed_if_empty
from app.settings import Settings
from app.storage.db import database, open_database
from app.api import routes as api
from app.web import fragments, pages
from app.web.templating import STATIC


def create_app(settings: Settings, *, clock: Clock = utcnow, openrouter: OpenRouterClient | None = None,
               litellm: LiteLLMClient | None = None, start_scheduler: bool = True) -> FastAPI:
    ctx = CheckContext(
        settings=settings, clock=clock,
        openrouter=openrouter or OpenRouterClient(settings.openrouter_url, settings.management_key),
        litellm=litellm or LiteLLMClient(settings.gateway_url, settings.master_key))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        open_database(settings.data_dir / "configurator.sqlite")
        seed_if_empty(settings.config_dir / "gateway.example.yaml", settings)
        scheduler = None
        if start_scheduler:
            scheduler = build_scheduler(ctx)
            scheduler.start()
            # A first look at once, so the page has figures before the first interval passes.
            app.state.first_runs = [asyncio.create_task(_job(ctx, name)()) for name in ("status", "prices")]
        try:
            yield
        finally:
            if scheduler:
                scheduler.shutdown(wait=False)
            database.close()

    app = FastAPI(title="rapidselector-configurator", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None)  # /docs is the Docs tab
    app.state.settings = settings
    app.state.clock = clock
    app.state.ctx = ctx

    auth.install(app, settings)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    app.include_router(pages.router)
    app.include_router(fragments.router)
    api.install(app)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


def app_from_env() -> FastAPI:
    configure_logging()
    return create_app(Settings.from_env(os.environ))
