"""Apply: make the gateway file and LiteLLM's teams and keys match the configuration. Safe to run any number of
times (principle 12); what could not be done is recorded, never half-hidden."""

from dataclasses import dataclass

from app.errors import GatewayRefused, Refused, Unreachable
from app.services.context import CheckContext
from app.services.gatewayfile import render, write_atomic
from app.services.litellm import key_hash
from app.services.rules import check_snapshot
from app.services.snapshot import Snapshot
from app.storage.models import State


@dataclass(frozen=True)
class ApplyResult:
    file_changed: bool
    missing: list[str]


def _key_value(ctx: CheckContext, name: str) -> str | None:
    """Built-in clients use their start-up secret; added clients' values are never kept."""
    return {"open-webui": ctx.settings.key_open_webui, "system-tests": ctx.settings.key_system_tests}.get(name)


async def apply(ctx: CheckContext, s: Snapshot) -> ApplyResult:
    problems = check_snapshot(s)
    if problems:
        raise Refused(problems)
    missing: list[str] = []

    file_changed = False
    try:
        file_changed = write_atomic(ctx.settings.config_dir / "gateway.yaml", render(s))
    except OSError as e:
        missing.append(f"cannot write config/gateway.yaml ({e.strerror})")
    if file_changed:
        State.put("file_written_at", ctx.clock().isoformat())

    vmodels = [m.name for m in s.models if m.kind == "vmodel"]
    every = [m.name for m in s.models]
    steps = [(f"team-{team}", None) for team in ("production", "experiments")] + [(f"key-{c.name}", c) for c in s.clients]
    for i, (alias, c) in enumerate(steps):
        try:
            if c is None:
                team = alias.removeprefix("team-")
                await ctx.litellm.ensure_team(alias, s.team_budgets[team], vmodels if team == "production" else every)
                continue
            value = _key_value(ctx, c.name)
            outcome = await ctx.litellm.ensure_key(
                alias, key_value=value, key_hash=key_hash(value) if value else c.key_hash, team_id=f"team-{c.team}",
                budget=c.budget, models=sorted(c.models) if c.team == "production" else every, rpm=c.rpm, tpm=c.tpm)
            if outcome == "missing":
                missing.append(f"{alias} is missing in LiteLLM: delete the client and create it again")
        except Unreachable as e:
            # Nothing more can reach the gateway: everything from here on is not done.
            missing += [f"{a} not applied: gateway unreachable: {e.detail}" for a, _ in steps[i:]]
            break
        except GatewayRefused as e:
            missing.append(f"{alias} not applied: {e}")

    State.put("applied_once", True)
    State.put("apply_missing", missing)
    return ApplyResult(file_changed=file_changed, missing=missing)


async def refuse_if_gateway_down(ctx: CheckContext) -> None:
    """Before saving a change that needs LiteLLM (clients, budgets): with the gateway unreachable it is refused
    (Unreachable), so a lowered limit is never held only in the database. Before the first Apply nothing goes
    to LiteLLM, so nothing is asked."""
    if State.read("applied_once", False):
        await ctx.litellm.check_reachable()


async def apply_after_save(ctx: CheckContext, s: Snapshot) -> ApplyResult | None:
    """A saved change goes out at once, but only once the owner has pressed Apply the first time."""
    if not State.read("applied_once", False):
        return None
    return await apply(ctx, s)
