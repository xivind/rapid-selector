"""The database connection and the field types the models share."""

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import peewee

database = peewee.DatabaseProxy()


class DecimalText(peewee.TextField):
    """A Decimal stored as its exact text, so no price or budget ever passes through a float."""

    def db_value(self, value):
        return None if value is None else str(value)

    def python_value(self, value):
        return None if value is None else Decimal(value)


class JSONText(peewee.TextField):
    def db_value(self, value):
        return json.dumps(value)

    def python_value(self, value):
        return None if value is None else json.loads(value)


class UTCDateTime(peewee.TextField):
    """An aware UTC time stored as ISO 8601 text."""

    def db_value(self, value: datetime | None):
        return None if value is None else value.astimezone(timezone.utc).isoformat()

    def python_value(self, value):
        return None if value is None else datetime.fromisoformat(value)


def open_database(path: Path) -> None:
    from app.storage.migrations import migrate

    database.initialize(peewee.SqliteDatabase(str(path), pragmas={"journal_mode": "wal", "foreign_keys": 1}))
    database.connect(reuse_if_open=True)
    migrate()
