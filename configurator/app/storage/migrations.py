"""Schema versions. An empty file gets every table at the current version; later versions add steps here."""

from playhouse.migrate import SqliteMigrator

from app.storage.db import database
from app.storage.models import TABLES, State

SCHEMA_VERSION = 1

# STEPS[n] takes the schema from version n - 1 to n, with playhouse.migrate operations.
STEPS: dict = {}


def migrate() -> None:
    with database.atomic():
        if not State.table_exists():
            database.create_tables(TABLES)
            State.create(key="schema_version", value=SCHEMA_VERSION)
            return
        row = State.get(key="schema_version")
        migrator = SqliteMigrator(database.obj)
        for version in range(row.value + 1, SCHEMA_VERSION + 1):
            STEPS[version](migrator)
            row.value = version
            row.save()
