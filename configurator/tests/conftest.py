"""Shared fixtures: fake secrets, settings pointing at temporary folders, a fixed clock."""

import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

FIXED_NOW = datetime(2026, 12, 6, 19, 4, 5, tzinfo=timezone.utc)
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def env(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "data").mkdir()
    # The example is in the config folder, as ./config is mounted at /config.
    shutil.copy(REPO / "config" / "gateway.example.yaml", tmp_path / "config")
    return {
        "CONFIGURATOR_PASSWORD": "test-password-not-real",
        "CONFIGURATOR_SECRET_KEY": "test-secret-key-not-real",
        "LITELLM_MASTER_KEY": "sk-master-not-real",  # as FakeLiteLLM.master_key
        "KEY_OPEN_WEBUI": "sk-open-webui-not-real",
        "KEY_SYSTEM_TESTS": "sk-system-tests-not-real",
        "CONFIGURATOR_CONFIG_DIR": str(tmp_path / "config"),
        "CONFIGURATOR_DATA_DIR": str(tmp_path / "data"),
        "CONFIGURATOR_PROVIDER_FACTS": str(tmp_path / "provider-facts.md"),
        "CONFIGURATOR_DOCS_DIR": str(tmp_path / "docs"),
    }


@pytest.fixture
def settings(env):
    return Settings.from_env(env)


@pytest.fixture
def clock():
    return lambda: FIXED_NOW


@pytest.fixture
def client(settings, clock, openrouter, litellm):
    with TestClient(create_app(settings, clock=clock, openrouter=openrouter, litellm=litellm,
                               start_scheduler=False)) as c:
        yield c



@pytest.fixture
def example():
    """The real config/gateway.example.yaml, so the seed follows the example as it changes."""
    return REPO / "config" / "gateway.example.yaml"


@pytest.fixture
def db(tmp_path):
    from app.storage.db import database, open_database

    open_database(tmp_path / "configurator.sqlite")
    yield database
    database.close()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def fake_openrouter():
    from tests.fakes import FakeOpenRouter

    return FakeOpenRouter()


@pytest.fixture
def openrouter(fake_openrouter):
    from app.services.openrouter import OpenRouterClient

    return OpenRouterClient(fake_openrouter.base_url, fake_openrouter.management_key, transport=fake_openrouter.transport)


@pytest.fixture
def fake_litellm():
    from tests.fakes import FakeLiteLLM

    return FakeLiteLLM()


@pytest.fixture
def litellm(fake_litellm):
    from app.services.litellm import LiteLLMClient

    return LiteLLMClient(fake_litellm.base_url, fake_litellm.master_key, transport=fake_litellm.transport)


@pytest.fixture
def seeded(db, example, settings):
    """The configuration a first start gives, as a Snapshot."""
    from app.services.seed import seed_if_empty
    from app.services.snapshot import load_snapshot

    seed_if_empty(example, settings)
    return load_snapshot()


@pytest.fixture
def ctx(settings, openrouter, litellm, clock):
    from app.services.context import CheckContext

    return CheckContext(settings=settings, openrouter=openrouter, litellm=litellm, clock=clock)


@pytest.fixture(autouse=True)
def _fresh_zdr_list():
    """The picker's zero retention list is cached in memory: each test starts without it."""
    from app.services import livelist

    livelist._zdr_list = None
