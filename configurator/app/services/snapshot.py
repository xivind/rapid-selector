"""The configuration as plain data. Rules read only this; save_snapshot() is the only writer of configuration rows."""

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.storage.db import database
from app.storage.models import ClientModel, ClientRow, ModelRow, Setting, Team


@dataclass(frozen=True)
class ModelName:
    name: str
    kind: Literal["vmodel", "experiment"]
    default: bool  # one of the five default virtual models
    openrouter_id: str
    endpoint: str  # the tag, e.g. "deepinfra/fp8"
    input_price: Decimal
    output_price: Decimal
    cache_read_price: Decimal | None
    max_tokens: int
    reasoning: bool
    reasoning_effort: str | None = None  # None: the model's default
    max_output: int | None = None
    effort_levels: tuple[str, ...] = ()

    @property
    def host(self) -> str:
        return self.endpoint.split("/")[0]

    def replace(self, **changes) -> "ModelName":
        return dataclasses.replace(self, **changes)


@dataclass(frozen=True)
class ClientSpec:
    name: str
    team: Literal["production", "experiments"]
    budget: Decimal
    rpm: int | None
    tpm: int | None
    models: frozenset[str]  # empty for experiments: all names
    builtin: bool
    key_hash: str | None = None  # SHA-256 of the key as LiteLLM lists it; never the key

    def replace(self, **changes) -> "ClientSpec":
        return dataclasses.replace(self, **changes)


@dataclass(frozen=True)
class Snapshot:
    models: tuple[ModelName, ...]
    clients: tuple[ClientSpec, ...]
    global_budget: Decimal
    team_budgets: Mapping[str, Decimal]
    allowed_hosts: tuple[str, ...]
    default_max_tokens: int
    retention_days: int
    inference_key_name: str
    management_key_expires: date | None
    metrics_enabled: bool

    def replace(self, **changes) -> "Snapshot":
        return dataclasses.replace(self, **changes)

    def model(self, name: str) -> ModelName:
        for m in self.models:
            if m.name == name:
                return m
        raise KeyError(name)

    def client(self, name: str) -> ClientSpec:
        for c in self.clients:
            if c.name == name:
                return c
        raise KeyError(name)


def load_snapshot() -> Snapshot:
    setting = Setting.get()
    models = tuple(
        ModelName(name=r.name, kind=r.kind, default=r.is_default, openrouter_id=r.openrouter_id, endpoint=r.endpoint,
                  input_price=r.input_price, output_price=r.output_price, cache_read_price=r.cache_read_price,
                  max_tokens=r.max_tokens, reasoning=r.reasoning, reasoning_effort=r.reasoning_effort,
                  max_output=r.max_output, effort_levels=tuple(r.effort_levels.split()))
        for r in ModelRow.select().order_by(ModelRow.id))
    clients = tuple(
        ClientSpec(name=r.name, team=r.team, budget=r.budget, rpm=r.rpm, tpm=r.tpm,
                   models=frozenset(m.model_name for m in r.models), builtin=r.builtin, key_hash=r.key_hash)
        for r in ClientRow.select().order_by(ClientRow.id))
    return Snapshot(
        models=models, clients=clients, global_budget=setting.global_budget,
        team_budgets={t.id: t.budget for t in Team.select()},
        allowed_hosts=tuple(setting.allowed_hosts.split()), default_max_tokens=setting.default_max_tokens,
        retention_days=setting.retention_days, inference_key_name=setting.inference_key_name,
        management_key_expires=setting.management_key_expires, metrics_enabled=setting.metrics_enabled)


def save_snapshot(s: Snapshot) -> None:
    """Rewrites every configuration row in one transaction, keeping the snapshot's order."""
    with database.atomic():
        for table in (ClientModel, ClientRow, ModelRow, Team, Setting):
            table.delete().execute()
        Setting.create(global_budget=s.global_budget, allowed_hosts=" ".join(s.allowed_hosts),
                       default_max_tokens=s.default_max_tokens, retention_days=s.retention_days,
                       inference_key_name=s.inference_key_name, management_key_expires=s.management_key_expires,
                       metrics_enabled=s.metrics_enabled)
        for team, budget in s.team_budgets.items():
            Team.create(id=team, budget=budget)
        for m in s.models:
            ModelRow.create(name=m.name, kind=m.kind, is_default=m.default, openrouter_id=m.openrouter_id,
                            endpoint=m.endpoint, input_price=m.input_price, output_price=m.output_price,
                            cache_read_price=m.cache_read_price, max_tokens=m.max_tokens, reasoning=m.reasoning,
                            reasoning_effort=m.reasoning_effort, max_output=m.max_output,
                            effort_levels=" ".join(m.effort_levels))
        for c in s.clients:
            row = ClientRow.create(name=c.name, team=c.team, budget=c.budget, rpm=c.rpm, tpm=c.tpm,
                                   builtin=c.builtin, key_hash=c.key_hash)
            for name in sorted(c.models):
                ClientModel.create(client=row, model_name=name)
