"""Clients and their keys. A new key's value is shown once and never kept: only LiteLLM's hash is stored."""

import secrets
from dataclasses import dataclass

from app.errors import GatewayRefused, Problem, Refused
from app.money import format_budget
from app.services import checks
from app.services.apply import ApplyResult, apply_after_save, refuse_if_gateway_down
from app.services.context import CheckContext
from app.services.litellm import key_hash
from app.services.rules import (
    check_budget_text, check_client_budget, check_client_name, check_delete_client, check_limit_text, check_snapshot,
)
from app.services.snapshot import ClientSpec, Snapshot, load_snapshot, save_snapshot
from app.services.writelock import writes
from app.storage.models import CheckRun, State

TEAMS = ("production", "experiments")


@dataclass(frozen=True)
class NewKey:
    name: str
    key_value: str  # shown once, never stored
    summary: str


def _summary(c: ClientSpec) -> str:
    models = ", ".join(sorted(c.models)) if c.team == "production" else "all models"
    return (f"Team {c.team} · {models} · {format_budget(c.budget)} a month · "
            f"{c.rpm:,} requests and {c.tpm:,} tokens a minute")


def _checked(s: Snapshot, *, team: str, budget_text: str, rpm_text: str, tpm_text: str, models: list[str],
             required: bool, editing: str | None = None) -> tuple[ClientSpec, list[Problem]]:
    """The client the form describes, with every field problem."""
    problems = []
    if team not in TEAMS:
        problems.append(Problem("team", "Production or experiments."))
    budget, p = check_budget_text(budget_text)
    problems += p
    rpm, p = check_limit_text(rpm_text, required, field="rpm")
    problems += p
    tpm, p = check_limit_text(tpm_text, required, field="tpm")
    problems += p
    kinds = {m.name: m.kind for m in s.models}
    picked = frozenset(models) if team == "production" else frozenset()
    if team == "production":
        if not picked:
            problems.append(Problem("models", "Pick at least one virtual model."))
        elif any(kinds.get(m) != "vmodel" for m in picked):
            problems.append(Problem("models", "Production clients call virtual models only."))
    if budget is not None and team in TEAMS:
        problems += check_client_budget(team, budget, s, editing=editing)
    spec = ClientSpec(name=editing or "", team=team, budget=budget, rpm=rpm, tpm=tpm, models=picked, builtin=False)
    return spec, problems


@writes  # two submits of one name: the second finds it taken
async def new_client(ctx: CheckContext, *, name: str, team: str, budget_text: str, rpm_text: str, tpm_text: str,
                     models: list[str]) -> NewKey:
    s = load_snapshot()
    spec, problems = _checked(s, team=team, budget_text=budget_text, rpm_text=rpm_text, tpm_text=tpm_text,
                              models=models, required=True)
    problems = check_client_name(name, s) + problems
    if problems:
        raise Refused(problems)
    if not State.read("applied_once", False):
        # The key's team must exist in LiteLLM first.
        raise Refused([Problem("", "Apply the configuration first.")])
    value = "sk-" + secrets.token_urlsafe(32)
    spec = spec.replace(name=name, key_hash=key_hash(value))
    every = [m.name for m in s.models]
    await ctx.litellm.ensure_key(f"key-{name}", key_value=value, key_hash=spec.key_hash, team_id=f"team-{team}",
                                 budget=spec.budget, models=sorted(spec.models) if team == "production" else every,
                                 rpm=spec.rpm, tpm=spec.tpm)
    # Saved only now that LiteLLM holds the key, so a key shown is always a key that works.
    save_snapshot(s.replace(clients=s.clients + (spec,)))
    return NewKey(name=name, key_value=value, summary=_summary(spec))


@writes
async def edit_client(ctx: CheckContext, name: str, *, budget_text: str, rpm_text: str, tpm_text: str,
                      models: list[str]) -> ApplyResult | None:
    s = load_snapshot()
    old = s.client(name)
    if old.builtin:  # fixed models, and no limits: a person types, or the smoke test runs
        models, rpm_text, tpm_text = sorted(old.models), "", ""
    spec, problems = _checked(s, team=old.team, budget_text=budget_text, rpm_text=rpm_text, tpm_text=tpm_text,
                              models=models, required=not old.builtin, editing=name)
    if problems:
        raise Refused(problems)
    edited = old.replace(budget=spec.budget, rpm=spec.rpm, tpm=spec.tpm, models=spec.models)
    new = s.replace(clients=tuple(edited if c.name == name else c for c in s.clients))
    problems = check_snapshot(new)
    if problems:
        raise Refused(problems)
    await refuse_if_gateway_down(ctx)
    save_snapshot(new)
    return await apply_after_save(ctx, new)


async def _delete_key(ctx: CheckContext, hash_: str) -> None:
    try:
        await ctx.litellm.delete_key(hash_)
    except GatewayRefused as e:
        if e.status != 404:  # already gone is what was wanted
            raise


@writes
async def delete_client(ctx: CheckContext, name: str) -> None:
    s = load_snapshot()
    problems = check_delete_client(name, s)
    if problems:
        raise Refused(problems)
    c = s.client(name)
    if c.key_hash:
        await _delete_key(ctx, c.key_hash)
    save_snapshot(s.replace(clients=tuple(x for x in s.clients if x.name != name)))


async def delete_unknown_key(ctx: CheckContext, hash_: str) -> None:
    """Only a key the last status check listed as unknown, so a client's key can never be deleted this way."""
    last = CheckRun.select().where(CheckRun.check == "status").order_by(CheckRun.ran_at.desc()).first()
    unknown = {k["hash"] for k in ((last.data or {}).get("unknown_keys") or [])} if last else set()
    if hash_ not in unknown:
        raise Refused([Problem("", "Not an unknown key in the last status check.")])
    await _delete_key(ctx, hash_)
    checks.forget_unknown_key(hash_)
