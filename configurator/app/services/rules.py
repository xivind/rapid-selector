"""The rules checked on every change, and the checks behind each form field. Pure functions over a Snapshot:
each returns the problems it finds, and an empty list passes. Rule numbers as the spec's rules tiles."""

import re
from decimal import Decimal

from app.errors import Problem
from app.money import format_budget
from app.services.seed import DEFAULT_VMODELS
from app.services.snapshot import Snapshot

BUILTIN_CLIENTS = ("open-webui", "system-tests")
_WORD = re.compile(r"[a-z0-9-]+")
_VMODEL = re.compile(r"vmodel-[a-z0-9-]+")
_MODEL_HOST = re.compile(r"[a-z0-9.-]+@[a-z0-9-]+")  # model ids carry dots: v4.1, llama-3.1
_AMOUNT = re.compile(r"\d+(\.\d+)?")
_WHOLE = re.compile(r"\d+")

TAKEN = "That name is taken."
WORD = "Lowercase letters, digits and - only."
WHOLE = "A whole number above zero."


def _sum(values) -> Decimal:
    return sum(values, Decimal(0))


def _well_formed(m) -> bool:
    if m.kind == "vmodel":
        return bool(_VMODEL.fullmatch(m.name))
    return bool(_MODEL_HOST.fullmatch(m.name)) and not m.name.startswith("vmodel-")


def check_snapshot(s: Snapshot) -> list[Problem]:
    problems: list[Problem] = []
    add = lambda message: problems.append(Problem("", message))  # noqa: E731

    names = [m.name for m in s.models]
    for name in DEFAULT_VMODELS:
        if name not in names:
            add(f"The default virtual model {name} is missing.")
    seen, by_endpoint = set(), {}
    for m in s.models:
        if m.name in seen:
            add(f"{m.name} is there twice.")
        seen.add(m.name)
        if not _well_formed(m):
            add(f"{m.name} is not a well-formed name.")
        if m.kind == "experiment":
            by_endpoint.setdefault((m.openrouter_id, m.endpoint), []).append(m.name)
        if m.host not in s.allowed_hosts:  # rule 4
            add(f"Host {m.host} is not an allowed host.")
        prices = (m.input_price, m.output_price) + ((m.cache_read_price,) if m.cache_read_price is not None else ())
        if any(p <= 0 for p in prices):  # rule 5
            add(f"{m.name}: prices must be above zero.")
        if not isinstance(m.max_tokens, int) or m.max_tokens <= 0:  # rule 7
            add(f"{m.name}: max tokens must be a whole number above zero.")
    for (model_id, endpoint), dup in by_endpoint.items():
        if len(dup) > 1:
            add(f"{model_id} on {endpoint} has two names: {', '.join(dup)}.")

    teams = _sum(s.team_budgets.values())
    if teams > s.global_budget:  # rule 9
        add(f"The teams' budgets add up to {format_budget(teams)}, more than {format_budget(s.global_budget)}.")
    for team, budget in s.team_budgets.items():  # rule 10
        total = _sum(c.budget for c in s.clients if c.team == team)
        if total > budget:
            add(f"Team {team}'s clients add up to {format_budget(total)}, more than {format_budget(budget)}.")

    kinds = {m.name: m.kind for m in s.models}
    for c in s.clients:
        for name in sorted(c.models):
            if name not in kinds:
                add(f"{c.name}: {name} is not a name.")
        if c.team == "production":  # rule 11
            if not c.models:
                add("Pick at least one virtual model.")
            elif any(kinds.get(name) == "experiment" for name in c.models):
                add(f"{c.name}: production clients call virtual models only.")
    return problems


def rule_global_fits_key_limit(global_budget: Decimal, key_limit: Decimal | None) -> list[Problem]:
    """Rule 8. Without a readable limit it passes here; the checks show the warning."""
    if key_limit is None or global_budget <= key_limit:
        return []
    return [Problem("global_budget", f"The global budget is above the inference key's limit of {format_budget(key_limit)}.")]


# Field checks: one form field each, used by saving and by the page's check as you type.

def _taken(name: str, s: Snapshot) -> bool:
    return any(m.name == name for m in s.models)


def check_vmodel_name(rest: str, s: Snapshot) -> list[Problem]:
    """The part typed after the fixed vmodel- prefix."""
    if not _WORD.fullmatch(rest):
        return [Problem("name", WORD)]
    if _taken("vmodel-" + rest, s):
        return [Problem("name", TAKEN)]
    return []


def check_model_host_name(name: str, s: Snapshot) -> list[Problem]:
    if name.startswith("vmodel-"):
        return [Problem("name", "Only virtual models start with vmodel-.")]
    if not _MODEL_HOST.fullmatch(name):
        return [Problem("name", "Lowercase letters, digits, . and -, and one @, as model@host.")]
    if _taken(name, s):
        return [Problem("name", TAKEN)]
    return []


def check_model_endpoint_free(openrouter_id: str, endpoint: str, s: Snapshot) -> list[Problem]:
    for m in s.models:
        if m.kind == "experiment" and (m.openrouter_id, m.endpoint) == (openrouter_id, endpoint):
            return [Problem("endpoint", f"{openrouter_id} on {endpoint} already has a name: {m.name}.")]
    return []


def check_client_name(name: str, s: Snapshot) -> list[Problem]:
    if not _WORD.fullmatch(name):
        return [Problem("name", WORD)]
    if name in BUILTIN_CLIENTS:
        return [Problem("name", "That is a built-in client's name.")]
    if any(c.name == name for c in s.clients):
        return [Problem("name", TAKEN)]
    return []


def check_budget_text(text: str, field: str = "budget") -> tuple[Decimal | None, list[Problem]]:
    text = text.strip()
    if not _AMOUNT.fullmatch(text):
        return None, [Problem(field, "A number of USD, at least 0.")]
    return Decimal(text), []


def _whole(text: str) -> int | None:
    text = text.strip()
    return int(text) if _WHOLE.fullmatch(text) and int(text) > 0 else None


def check_limit_text(text: str, required: bool, field: str = "limit") -> tuple[int | None, list[Problem]]:
    if not text.strip():
        return None, ([Problem(field, "Required for added clients.")] if required else [])
    value = _whole(text)
    return (value, []) if value is not None else (None, [Problem(field, WHOLE)])


def check_max_tokens_text(text: str, max_output: int | None) -> tuple[int | None, list[Problem]]:
    value = _whole(text)
    if value is None:
        return None, [Problem("max_tokens", WHOLE)]
    if max_output is not None and value > max_output:
        return None, [Problem("max_tokens", f"At most {max_output}, this endpoint's output limit.")]
    return value, []


def check_effort(value: str | None, levels: tuple[str, ...], reasons: bool) -> list[Problem]:
    """None or empty is the model's default."""
    if not value:
        return []
    if not reasons:
        return [Problem("effort", "This model doesn't reason.")]
    if value not in levels:
        return [Problem("effort", "Not a level this model accepts.")]
    return []


def check_team_budget(team: str, budget: Decimal, s: Snapshot) -> list[Problem]:
    others = _sum(b for t, b in s.team_budgets.items() if t != team)
    left = s.global_budget - others
    if budget > left:
        return [Problem("budget", f"The global budget has {format_budget(left)} left of {format_budget(s.global_budget)}.")]
    return []


def check_client_budget(team: str, budget: Decimal, s: Snapshot, editing: str | None = None) -> list[Problem]:
    team_budget = s.team_budgets[team]
    left = team_budget - _sum(c.budget for c in s.clients if c.team == team and c.name != editing)
    if budget > left:
        return [Problem("budget", f"Team {team} has {format_budget(left)} left of {format_budget(team_budget)}.")]
    return []


def check_remove_host(host: str, s: Snapshot) -> list[Problem]:
    pinned = [m.name for m in s.models if m.host == host]
    return [Problem("allowed_hosts", f"Pinned to {host}: {', '.join(pinned)}.")] if pinned else []


def check_remove_model(name: str, s: Snapshot) -> list[Problem]:
    m = s.model(name)
    if m.default:
        return [Problem("", "A default virtual model cannot be removed.")]
    callers = [c.name for c in s.clients if name in c.models]
    return [Problem("", f"Still called by {', '.join(callers)}.")] if callers else []


def check_delete_client(name: str, s: Snapshot) -> list[Problem]:
    return [Problem("", "A built-in client cannot be deleted.")] if s.client(name).builtin else []
