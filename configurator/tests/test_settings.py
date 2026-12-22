from pathlib import Path

import pytest

from app.settings import Settings, StartupError

REQUIRED = ["CONFIGURATOR_PASSWORD", "CONFIGURATOR_SECRET_KEY", "LITELLM_MASTER_KEY", "KEY_OPEN_WEBUI", "KEY_SYSTEM_TESTS"]


def test_missing_settings_are_all_named():
    with pytest.raises(StartupError) as e:
        Settings.from_env({})
    for name in REQUIRED:
        assert name in str(e.value)


def test_empty_value_counts_as_missing(env):
    env["CONFIGURATOR_PASSWORD"] = ""
    with pytest.raises(StartupError, match="CONFIGURATOR_PASSWORD"):
        Settings.from_env(env)


def test_defaults(env):
    for name in ["CONFIGURATOR_CONFIG_DIR", "CONFIGURATOR_DATA_DIR", "CONFIGURATOR_PROVIDER_FACTS",
                 "CONFIGURATOR_DOCS_DIR"]:
        del env[name]
    s = Settings.from_env(env)
    assert s.gateway_url == "http://gateway:4000"
    assert s.openrouter_url == "https://openrouter.ai/api/v1"
    assert s.config_dir == Path("/config")
    assert s.data_dir == Path("/data")
    assert s.docs_dir == Path("/docs")
    assert s.provider_facts == Path("/docs/provider-facts.md")
    assert s.commit == "unknown"
    assert s.management_key is None
    assert s.lan_address is None and s.gateway_port is None


def test_optional_values(env):
    env |= {"OPENROUTER_MANAGEMENT_KEY": "sk-or-mgmt", "RAPIDSELECTOR_COMMIT": "3f2a9c1",
            "RAPIDSELECTOR_LAN_ADDRESS": "192.0.2.10", "GATEWAY_PORT": "4000"}
    s = Settings.from_env(env)
    assert (s.management_key, s.commit, s.lan_address, s.gateway_port) == ("sk-or-mgmt", "3f2a9c1", "192.0.2.10", "4000")


def test_repr_hides_every_secret(env):
    env["OPENROUTER_MANAGEMENT_KEY"] = "sk-or-mgmt-secret"
    text = repr(Settings.from_env(env)) + str(Settings.from_env(env))
    for name in REQUIRED + ["OPENROUTER_MANAGEMENT_KEY"]:
        assert env[name] not in text
