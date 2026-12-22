"""Run the configurator on this machine against the tests' fakes, to look at the pages.

    cd configurator && .venv/bin/python -m tests.devserver [port]

Serves http://127.0.0.1:8020 (127.0.0.1 only); the password is test-password-not-real. OpenRouter and
LiteLLM are the in-process fakes of the tests (tests/fakes.py), so nothing leaves the machine and nothing
costs money. Each start begins from a fresh temporary folder, as a first start does."""

import shutil
import sys
import tempfile
from pathlib import Path

import uvicorn

from app.logging_setup import configure_logging, uvicorn_log_config
from app.main import create_app
from app.services.litellm import LiteLLMClient
from app.services.openrouter import OpenRouterClient
from app.settings import Settings
from tests.fakes import FakeLiteLLM, FakeOpenRouter

REPO = Path(__file__).resolve().parents[2]


def main(port: int = 8020) -> None:
    root = Path(tempfile.mkdtemp(prefix="configurator-dev-"))
    (root / "config").mkdir()
    (root / "data").mkdir()
    for name in ("gateway.example.yaml", "model-findings.example.md"):
        shutil.copy(REPO / "config" / name, root / "config")
    shutil.copy(REPO / "docs" / "provider-facts.md", root / "provider-facts.md")
    settings = Settings.from_env({
        "CONFIGURATOR_PASSWORD": "test-password-not-real",
        "CONFIGURATOR_SECRET_KEY": "dev-secret-key-not-real",
        "LITELLM_MASTER_KEY": FakeLiteLLM.master_key,
        "KEY_OPEN_WEBUI": "sk-open-webui-not-real",
        "KEY_SYSTEM_TESTS": "sk-system-tests-not-real",
        "OPENROUTER_MANAGEMENT_KEY": FakeOpenRouter.management_key,
        "CONFIGURATOR_CONFIG_DIR": str(root / "config"),
        "CONFIGURATOR_DATA_DIR": str(root / "data"),
        "CONFIGURATOR_PROVIDER_FACTS": str(root / "provider-facts.md"),
        "CONFIGURATOR_DOCS_DIR": str(REPO / "docs"),
        "RAPIDSELECTOR_COMMIT": "devserver",
    })
    fake_or, fake_gw = FakeOpenRouter(), FakeLiteLLM()
    app = create_app(
        settings,
        openrouter=OpenRouterClient(fake_or.base_url, fake_or.management_key, transport=fake_or.transport),
        litellm=LiteLLMClient(fake_gw.base_url, fake_gw.master_key, transport=fake_gw.transport),
        start_scheduler=False)
    configure_logging()
    print(f"configurator (fakes) on http://127.0.0.1:{port}, data in {root}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_config=uvicorn_log_config())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8020)
