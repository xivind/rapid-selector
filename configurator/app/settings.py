"""Start-up settings and secrets, from the environment only (rapidselector.sh loads them from .env or a secret store)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED = ("CONFIGURATOR_PASSWORD", "CONFIGURATOR_SECRET_KEY", "LITELLM_MASTER_KEY", "KEY_OPEN_WEBUI", "KEY_SYSTEM_TESTS")


class StartupError(Exception):
    """A setting the configurator cannot start without is missing."""


def _secret():
    # Secrets are left out of repr, so a logged Settings never shows one.
    return field(repr=False)


@dataclass(frozen=True)
class Settings:
    password: str = _secret()
    secret_key: str = _secret()
    master_key: str = _secret()
    key_open_webui: str = _secret()
    key_system_tests: str = _secret()
    management_key: str | None = _secret()
    gateway_url: str = "http://gateway:4000"
    openrouter_url: str = "https://openrouter.ai/api/v1"
    config_dir: Path = Path("/config")
    provider_facts: Path = Path("/docs/provider-facts.md")
    docs_dir: Path = Path("/docs")
    data_dir: Path = Path("/data")
    commit: str = "unknown"
    lan_address: str | None = None
    gateway_port: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        missing = [name for name in REQUIRED if not env.get(name)]
        if missing:
            raise StartupError("missing in the environment (.env or the secret store): " + ", ".join(missing))
        defaults = cls.__dataclass_fields__
        return cls(
            password=env["CONFIGURATOR_PASSWORD"],
            secret_key=env["CONFIGURATOR_SECRET_KEY"],
            master_key=env["LITELLM_MASTER_KEY"],
            key_open_webui=env["KEY_OPEN_WEBUI"],
            key_system_tests=env["KEY_SYSTEM_TESTS"],
            management_key=env.get("OPENROUTER_MANAGEMENT_KEY") or None,
            gateway_url=env.get("CONFIGURATOR_GATEWAY_URL") or defaults["gateway_url"].default,
            openrouter_url=env.get("CONFIGURATOR_OPENROUTER_URL") or defaults["openrouter_url"].default,
            config_dir=Path(env.get("CONFIGURATOR_CONFIG_DIR") or defaults["config_dir"].default),
            provider_facts=Path(env.get("CONFIGURATOR_PROVIDER_FACTS") or defaults["provider_facts"].default),
            docs_dir=Path(env.get("CONFIGURATOR_DOCS_DIR") or defaults["docs_dir"].default),
            data_dir=Path(env.get("CONFIGURATOR_DATA_DIR") or defaults["data_dir"].default),
            commit=env.get("RAPIDSELECTOR_COMMIT") or "unknown",
            lan_address=env.get("RAPIDSELECTOR_LAN_ADDRESS") or None,
            gateway_port=env.get("GATEWAY_PORT") or None,
        )
