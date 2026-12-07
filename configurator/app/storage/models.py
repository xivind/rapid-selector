"""The tables. Services read and write them through these models only."""

import peewee

from app.storage.db import DecimalText, JSONText, UTCDateTime, database


class Base(peewee.Model):
    class Meta:
        database = database


class Setting(Base):
    """One row: the global budget and the settings shown on the page."""

    global_budget = DecimalText()
    allowed_hosts = peewee.TextField()  # space-separated
    default_max_tokens = peewee.IntegerField()
    retention_days = peewee.IntegerField()
    inference_key_name = peewee.TextField()
    management_key_expires = peewee.DateField(null=True)
    metrics_enabled = peewee.BooleanField()


class Team(Base):
    id = peewee.TextField(primary_key=True)  # "production" or "experiments"
    budget = DecimalText()


class ModelRow(Base):
    name = peewee.TextField(unique=True)
    kind = peewee.TextField()  # "vmodel" or "experiment"
    is_default = peewee.BooleanField()  # one of the five default virtual models
    openrouter_id = peewee.TextField()
    endpoint = peewee.TextField()  # the tag, e.g. "deepinfra/fp8"
    input_price = DecimalText()
    output_price = DecimalText()
    cache_read_price = DecimalText(null=True)
    max_tokens = peewee.IntegerField()
    reasoning = peewee.BooleanField()
    reasoning_effort = peewee.TextField(null=True)  # None: the model's default
    max_output = peewee.IntegerField(null=True)
    effort_levels = peewee.TextField(default="")  # space-separated, highest first


class ClientRow(Base):
    name = peewee.TextField(unique=True)
    team = peewee.TextField()
    budget = DecimalText()
    rpm = peewee.IntegerField(null=True)
    tpm = peewee.IntegerField(null=True)
    builtin = peewee.BooleanField()
    key_hash = peewee.TextField(null=True)  # SHA-256 of the key, as LiteLLM lists it; never the key


class ClientModel(Base):
    client = peewee.ForeignKeyField(ClientRow, backref="models", on_delete="CASCADE")
    model_name = peewee.TextField()

    class Meta:
        indexes = ((("client", "model_name"), True),)


class CheckRun(Base):
    check = peewee.TextField()  # "status", "prices" or "reconcile"
    ran_at = UTCDateTime()
    ok = peewee.BooleanField()
    data = JSONText(null=True)
    error = peewee.TextField(null=True)


class LiveListCache(Base):
    fetched_at = UTCDateTime()
    data = JSONText()


class State(Base):
    key = peewee.TextField(unique=True)
    value = JSONText(null=True)

    @classmethod
    def put(cls, key: str, value) -> None:
        cls.insert(key=key, value=value).on_conflict(conflict_target=[cls.key], update={cls.value: value}).execute()

    @classmethod
    def read(cls, key: str, default=None):
        row = cls.get_or_none(cls.key == key)
        return default if row is None else row.value


TABLES = [Setting, Team, ModelRow, ClientRow, ClientModel, CheckRun, LiveListCache, State]
