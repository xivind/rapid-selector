"""The Budgets card and the Settings card."""

import re
from datetime import date

from app.errors import InferenceKeyProblem, ManagementMissing, NotPermitted, Problem, Refused, Unreachable
from app.services.apply import ApplyResult, apply_after_save, refuse_if_gateway_down
from app.services.context import CheckContext
from app.services.rules import (
    WHOLE, check_budget_text, check_remove_host, check_snapshot, rule_global_fits_key_limit,
)
from app.services.snapshot import Snapshot, load_snapshot, save_snapshot
from app.services.writelock import writes

_HOST = re.compile(r"[a-z0-9-]+")


async def _save(ctx: CheckContext, s: Snapshot, problems: list[Problem], *,
                needs_gateway: bool = False) -> ApplyResult | None:
    problems = problems + check_snapshot(s)
    if problems:
        raise Refused(problems)
    if needs_gateway:
        await refuse_if_gateway_down(ctx)
    save_snapshot(s)
    return await apply_after_save(ctx, s)


async def _key_limit(ctx: CheckContext, name: str):
    """Rule 8's limit, or None when it cannot be read (the status check warns about that)."""
    try:
        return (await ctx.openrouter.inference_key(name)).limit
    except (ManagementMissing, NotPermitted, Unreachable, InferenceKeyProblem):
        return None


@writes
async def edit_budgets(ctx: CheckContext, global_text: str, production_text: str,
                       experiments_text: str) -> ApplyResult | None:
    s = load_snapshot()
    problems, values = [], {}
    for field, text in (("global_budget", global_text), ("production_budget", production_text),
                        ("experiments_budget", experiments_text)):
        values[field], p = check_budget_text(text, field=field)
        problems += p
    if problems:
        raise Refused(problems)
    new = s.replace(global_budget=values["global_budget"],
                    team_budgets={"production": values["production_budget"],
                                  "experiments": values["experiments_budget"]})
    problems = rule_global_fits_key_limit(new.global_budget, await _key_limit(ctx, s.inference_key_name))
    return await _save(ctx, new, problems, needs_gateway=True)  # the team budgets live in LiteLLM


def _whole(text: str, field: str) -> tuple[int | None, list[Problem]]:
    text = text.strip()
    if text.isdigit() and int(text) > 0:
        return int(text), []
    return None, [Problem(field, WHOLE)]


@writes
async def edit_settings(ctx: CheckContext, *, allowed_hosts_text: str, default_max_tokens_text: str,
                        retention_text: str, inference_key_name: str, management_key_expires_text: str,
                        metrics_enabled: bool) -> ApplyResult | None:
    s = load_snapshot()
    problems = []
    hosts = tuple(dict.fromkeys(allowed_hosts_text.split()))
    if not hosts or not all(_HOST.fullmatch(h) for h in hosts):
        problems.append(Problem("allowed_hosts", "Host names: lowercase letters, digits and - only."))
    else:
        for host in s.allowed_hosts:
            if host not in hosts:
                problems += check_remove_host(host, s)
    max_tokens, p = _whole(default_max_tokens_text, "default_max_tokens")
    problems += p
    retention, p = _whole(retention_text, "retention_days")
    problems += p
    if not inference_key_name.strip():
        problems.append(Problem("inference_key_name", "The name of the gateway's key on OpenRouter."))
    expires = None
    if management_key_expires_text.strip():
        try:
            expires = date.fromisoformat(management_key_expires_text.strip())
        except ValueError:
            problems.append(Problem("management_key_expires", "A date as YYYY-MM-DD, or empty."))
    if problems:
        raise Refused(problems)
    new = s.replace(allowed_hosts=hosts, default_max_tokens=max_tokens, retention_days=retention,
                    inference_key_name=inference_key_name.strip(), management_key_expires=expires,
                    metrics_enabled=metrics_enabled)
    if new.inference_key_name != s.inference_key_name:  # rule 8, against the new key's limit
        problems = [Problem("inference_key_name", p.message) for p in rule_global_fits_key_limit(
            new.global_budget, await _key_limit(ctx, new.inference_key_name))]
    return await _save(ctx, new, problems)


@writes
async def toggle_metrics() -> bool:
    """The metrics switch: no gateway file or LiteLLM change, so it is saved at once. Returns the new state."""
    s = load_snapshot()
    save_snapshot(s.replace(metrics_enabled=not s.metrics_enabled))
    return not s.metrics_enabled
