from datetime import date
from decimal import Decimal

import pytest

from app.money import usd
from app.services.seed import seed_if_empty
from app.services.snapshot import ClientSpec, load_snapshot, save_snapshot


@pytest.fixture
def seeded(db, example, settings):
    seed_if_empty(example, settings)
    return load_snapshot()


def test_save_load_round_trip(seeded):
    s2 = seeded.replace(global_budget=usd(12), management_key_expires=date(2027, 11, 7), metrics_enabled=True)
    save_snapshot(s2)
    assert load_snapshot() == s2


def test_save_keeps_order_and_client_models(seeded):
    new = ClientSpec(name="opencode", team="production", budget=usd(2), rpm=30, tpm=100000,
                     models=frozenset({"vmodel-coding"}), builtin=False, key_hash="ab" * 32)
    save_snapshot(seeded.replace(clients=seeded.clients + (new,)))
    loaded = load_snapshot()
    assert [c.name for c in loaded.clients] == ["open-webui", "system-tests", "opencode"]
    assert loaded.client("opencode") == new


def test_removing_a_client_removes_it(seeded):
    save_snapshot(seeded.replace(clients=seeded.clients[:1]))
    assert [c.name for c in load_snapshot().clients] == ["open-webui"]


def test_model_and_client_lookup(seeded):
    assert seeded.model("vmodel-coding").endpoint == "deepinfra/fp8"
    assert seeded.model("vmodel-coding").host == "deepinfra"
    assert seeded.client("system-tests").team == "experiments"
    with pytest.raises(KeyError):
        seeded.model("nope")
    with pytest.raises(KeyError):
        seeded.client("nope")


def test_host_is_the_tags_first_part(seeded):
    m = seeded.model("kimi-k3@deepinfra")
    assert m.replace(endpoint="inference-net/us/fast").host == "inference-net"
    assert m.replace(endpoint="together").host == "together"


def test_prices_are_decimal(seeded):
    assert seeded.model("vmodel-simple-chat").cache_read_price == Decimal("0.0000000185")
