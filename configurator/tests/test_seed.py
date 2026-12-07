from decimal import Decimal

from app.services.seed import seed_if_empty
from app.services.snapshot import load_snapshot
from app.storage.models import State


def test_seed_from_example(db, example, settings):
    assert seed_if_empty(example, settings)
    s = load_snapshot()
    assert [m.name for m in s.models if m.kind == "vmodel"] == [
        "vmodel-simple-agent", "vmodel-advanced-agent", "vmodel-simple-chat", "vmodel-advanced-chat", "vmodel-coding"]
    assert all(m.default for m in s.models if m.kind == "vmodel")
    assert {m.name for m in s.models if m.kind == "experiment"} == {"gpt-oss-120b@coreweave", "kimi-k3@deepinfra"}
    assert not any(m.default for m in s.models if m.kind == "experiment")
    kimi = s.model("kimi-k3@deepinfra")
    assert kimi.openrouter_id == "moonshotai/kimi-k3" and kimi.endpoint == "deepinfra/mxfp4"
    assert kimi.input_price == Decimal("0.00000285") and kimi.output_price == Decimal("0.00001425")
    assert kimi.cache_read_price == Decimal("0.000000285")
    assert kimi.reasoning_effort == "high" and kimi.reasoning and kimi.max_tokens == 8192
    agent = s.model("vmodel-simple-agent")
    assert agent.cache_read_price is None and not agent.reasoning and agent.max_tokens == 2048
    assert agent.reasoning_effort is None and agent.max_output is None and agent.effort_levels == ()
    assert s.global_budget == 10 and s.team_budgets == {"production": 6, "experiments": 2}
    assert [(c.name, c.team, c.budget, c.builtin) for c in s.clients] == [
        ("open-webui", "production", 2, True), ("system-tests", "experiments", 1, True)]
    assert s.client("open-webui").models == frozenset({"vmodel-simple-chat", "vmodel-advanced-chat"})
    assert s.client("system-tests").models == frozenset()
    assert (s.client("open-webui").rpm, s.client("open-webui").tpm) == (None, None)
    assert s.allowed_hosts == ("coreweave", "deepinfra")
    assert (s.default_max_tokens, s.retention_days, s.inference_key_name) == (8192, 90, "rapidselector-gateway")
    assert s.management_key_expires is None and s.metrics_enabled is False


def test_seed_only_when_empty(db, example, settings):
    assert seed_if_empty(example, settings)
    assert not seed_if_empty(example, settings)


def test_seed_writes_no_file_and_applies_nothing(db, example, settings):
    seed_if_empty(example, settings)
    assert [f.name for f in settings.config_dir.iterdir()] == ["gateway.example.yaml"]
    assert not State.get_or_none(State.key == "applied_once")
