import io
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import peewee
import pytest

from app.money import usd
from app.storage import backup
from app.storage.db import database, open_database
from app.storage.models import CheckRun, ClientModel, ClientRow, ModelRow, Setting, State, Team


@pytest.fixture
def db_file(tmp_path):
    path = tmp_path / "configurator.sqlite"
    open_database(path)
    yield path
    database.close()


def _model(**changes):
    values = dict(name="kimi-k3@deepinfra", kind="experiment", is_default=False, openrouter_id="moonshotai/kimi-k3",
                  endpoint="deepinfra/mxfp4", input_price=usd("0.00000285"), output_price=usd("0.00001425"),
                  cache_read_price=usd("0.000000285"), max_tokens=8192, reasoning=True, reasoning_effort="high",
                  max_output=943718, effort_levels="max high low none")
    return ModelRow.create(**(values | changes))


def test_empty_file_migrates(db_file):
    assert State.get(key="schema_version").value == 1
    for table in (Setting, Team, ModelRow, ClientRow, ClientModel, CheckRun, State):
        assert table.table_exists()


def test_migrate_twice_is_harmless(db_file):
    State.create(key="applied_once", value=True)
    database.close()
    open_database(db_file)
    assert State.get(key="applied_once").value is True
    assert State.select().where(State.key == "schema_version").count() == 1


def test_decimal_round_trip_is_exact(db_file):
    _model(cache_read_price=usd("0.0000000042"))
    assert ModelRow.get().cache_read_price == Decimal("0.0000000042")
    assert isinstance(ModelRow.get().input_price, Decimal)


def test_null_decimal(db_file):
    _model(cache_read_price=None)
    assert ModelRow.get().cache_read_price is None


def test_model_name_unique(db_file):
    _model()
    with pytest.raises(peewee.IntegrityError):
        _model()


def test_client_name_unique(db_file):
    ClientRow.create(name="opencode", team="production", budget=usd(2), builtin=False)
    with pytest.raises(peewee.IntegrityError):
        ClientRow.create(name="opencode", team="production", budget=usd(1), builtin=False)


def test_client_models_go_with_the_client(db_file):
    c = ClientRow.create(name="opencode", team="production", budget=usd(2), builtin=False)
    ClientModel.create(client=c, model_name="vmodel-coding")
    c.delete_instance()
    assert ClientModel.select().count() == 0


def test_json_state_and_time_round_trip(db_file):
    when = datetime(2026, 12, 6, 19, 4, 5, tzinfo=timezone.utc)
    State.create(key="apply_missing", value=["key-opencode"])
    CheckRun.create(check="status", ran_at=when, ok=True, data={"balance_usd": "12.5"})
    assert State.get(key="apply_missing").value == ["key-opencode"]
    run = CheckRun.get()
    assert run.ran_at == when and run.data == {"balance_usd": "12.5"} and run.error is None


def test_backup_streams_a_consistent_copy(db_file, tmp_path):
    _model()
    out = io.BytesIO()
    backup.main([str(db_file)], out=out)
    copy = tmp_path / "copy.sqlite"
    copy.write_bytes(out.getvalue())
    with sqlite3.connect(copy) as c:
        assert c.execute("select name from modelrow").fetchall() == [("kimi-k3@deepinfra",)]


def test_backup_never_writes(db_file):
    _model()
    database.close()
    before = (db_file.read_bytes(), db_file.stat().st_mtime_ns)
    backup.main([str(db_file)], out=io.BytesIO())
    assert (db_file.read_bytes(), db_file.stat().st_mtime_ns) == before


def test_backup_default_path(monkeypatch):
    assert backup.DEFAULT_PATH.as_posix() == "/data/configurator.sqlite"


def test_later_version_runs_its_step(db_file, monkeypatch):
    from playhouse.migrate import migrate as run

    from app.storage import migrations

    ran = []

    def step(migrator):
        ran.append(2)
        run(migrator.add_column("state", "note", peewee.TextField(null=True)))

    database.close()
    monkeypatch.setattr(migrations, "SCHEMA_VERSION", 2)
    monkeypatch.setitem(migrations.STEPS, 2, step)
    open_database(db_file)
    assert ran == [2]
    assert State.get(key="schema_version").value == 2
    assert "note" in [c.name for c in database.get_columns("state")]
