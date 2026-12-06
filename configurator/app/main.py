"""The FastAPI app: create_app() for tests, app_from_env() for uvicorn --factory."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.clock import Clock, utcnow
from app.logging_setup import configure_logging
from app.settings import Settings


def create_app(settings: Settings, *, clock: Clock = utcnow, openrouter=None, litellm=None,
               start_scheduler: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield

    app = FastAPI(title="rapidselector-configurator", lifespan=lifespan)
    app.state.settings = settings
    app.state.clock = clock

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


def app_from_env() -> FastAPI:
    configure_logging()
    return create_app(Settings.from_env(os.environ))
