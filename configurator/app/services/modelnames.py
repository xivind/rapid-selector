"""Adding, changing, editing and removing model names. Prices, cache price, output limit and effort levels come
from OpenRouter's live list at save time, never from what was typed."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.errors import Problem, Refused
from app.money import format_budget, format_price
from app.services.apply import ApplyResult, apply, apply_after_save
from app.services.context import CheckContext
from app.services.livelist import check_against_live, fresh_endpoints, pickable
from app.services.openrouter import LiveEndpoint
from app.services.rules import (
    check_effort, check_max_tokens_text, check_model_endpoint_free, check_model_host_name, check_remove_model,
    check_snapshot, check_vmodel_name, _MODEL_HOST,
)
from app.services.snapshot import ModelName, Snapshot, load_snapshot, save_snapshot
from app.services.writelock import writes

RULES_PASSED = ["Host allowed", "Zero data retention", "Prices match the live list", "Cache price recorded",
                "Fallbacks off"]
TITLE_WARNING = ("vmodel-simple-chat would be dearer than vmodel-advanced-chat: Open WebUI's titles would no longer "
                 "use the cheaper model.")


@dataclass(frozen=True)
class ChangePreview:
    rows: list[tuple[str, str, str, str]]  # what, now, after, factor
    dearer: bool
    factor_range: str
    budget_note: str | None
    callers: list[tuple[str, str, str]]  # client, team, budget
    rules_passed: list[str]
    title_warning: str | None


async def _endpoint(ctx: CheckContext, s: Snapshot, model_id: str, tag: str) -> LiveEndpoint:
    """The endpoint from the live list, refused unless it can be picked."""
    ep = next((e for e in await fresh_endpoints(ctx.openrouter, model_id) if e.tag == tag), None)
    if ep is None:
        raise Refused([Problem("endpoint", "No longer on OpenRouter's live list.")])
    ok, reason = pickable(ep, s.allowed_hosts)
    if not ok:
        raise Refused([Problem("endpoint", reason)])
    return ep


def _settings_problems(ep: LiveEndpoint, max_tokens: int, effort: str | None) -> list[Problem]:
    return (check_max_tokens_text(str(max_tokens), ep.max_output)[1]
            + check_effort(effort, ep.effort_levels, bool(ep.effort_levels)))


def _pointed(m: ModelName, ep: LiveEndpoint, max_tokens: int, effort: str | None) -> ModelName:
    return m.replace(openrouter_id=ep.model_id, endpoint=ep.tag, input_price=ep.prompt, output_price=ep.completion,
                     cache_read_price=ep.cache_read if ep.caches else None, max_tokens=max_tokens,
                     reasoning=bool(ep.effort_levels), reasoning_effort=effort or None, max_output=ep.max_output,
                     effort_levels=ep.effort_levels)


async def _save(ctx: CheckContext, s: Snapshot) -> ApplyResult | None:
    problems = check_snapshot(s)
    if problems:
        raise Refused(problems)
    save_snapshot(s)
    return await apply_after_save(ctx, s)


@writes
async def add_model(ctx: CheckContext, *, model_id: str, tag: str, use_as: str, name: str, max_tokens: int,
                    effort: str | None) -> ApplyResult | None:
    """use_as: "experiment", "new-vmodel" (name is the part after vmodel-), or a virtual model to point here."""
    s = load_snapshot()
    if use_as not in ("experiment", "new-vmodel"):
        return await _change_model(ctx, use_as, model_id, tag, max_tokens, effort)
    if use_as == "new-vmodel":
        problems, full, kind = check_vmodel_name(name, s), "vmodel-" + name, "vmodel"
    else:
        problems = check_model_host_name(name, s) + check_model_endpoint_free(model_id, tag, s)
        full, kind = name, "experiment"
    if problems:
        raise Refused(problems)
    ep = await _endpoint(ctx, s, model_id, tag)
    problems = _settings_problems(ep, max_tokens, effort)
    if problems:
        raise Refused(problems)
    blank = ModelName(name=full, kind=kind, default=False, openrouter_id="", endpoint="", input_price=Decimal(0),
                      output_price=Decimal(0), cache_read_price=None, max_tokens=0, reasoning=False)
    return await _save(ctx, s.replace(models=s.models + (_pointed(blank, ep, max_tokens, effort),)))


def _vmodel(s: Snapshot, name: str) -> ModelName:
    m = next((m for m in s.models if m.name == name), None)
    if m is None or m.kind != "vmodel":
        raise Refused([Problem("use_as", f"{name} is not a virtual model.")])
    return m


def _old_target_name(old: ModelName, s: Snapshot) -> str | None:
    """The name the model a virtual model pointed to keeps, or None when it has one already or none fits."""
    if any(m.kind == "experiment" and (m.openrouter_id, m.endpoint) == (old.openrouter_id, old.endpoint)
           for m in s.models):
        return None
    name = f"{old.openrouter_id.split('/')[-1]}@{old.host}"
    if not _MODEL_HOST.fullmatch(name) or any(m.name == name for m in s.models):
        return None
    return name


async def _change_model(ctx: CheckContext, vmodel: str, model_id: str, tag: str, max_tokens: int,
                       effort: str | None) -> ApplyResult | None:
    s = load_snapshot()
    old = _vmodel(s, vmodel)
    ep = await _endpoint(ctx, s, model_id, tag)
    problems = _settings_problems(ep, max_tokens, effort)
    if problems:
        raise Refused(problems)
    models = tuple(_pointed(m, ep, max_tokens, effort) if m.name == vmodel else m for m in s.models)
    kept = _old_target_name(old, s)
    if kept:
        models += (old.replace(name=kept, kind="experiment", default=False),)
    return await _save(ctx, s.replace(models=models))


change_model = writes(_change_model)  # add_model calls the unlocked one, as it holds the lock already


def _factor(now: Decimal | None, after: Decimal | None) -> Decimal | None:
    if not now or after is None:
        return None
    return after / now


def _factor_text(f: Decimal | None) -> str:
    if f is None:
        return ""
    if f == 1:
        return "same"
    places = Decimal("0.1") if f >= Decimal("0.1") else Decimal("0.01")
    return f"×{f.quantize(places, ROUND_HALF_UP)}"


_ORDINALS = {2: "half", 3: "third", 4: "quarter", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth",
             10: "tenth", 11: "eleventh", 12: "twelfth", 13: "thirteenth", 14: "fourteenth", 15: "fifteenth",
             16: "sixteenth", 17: "seventeenth", 18: "eighteenth", 19: "nineteenth"}
_TENS = {2: "twent", 3: "thirt", 4: "fort", 5: "fift", 6: "sixt", 7: "sevent", 8: "eight", 9: "ninet"}
_UNITS = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth",
          9: "ninth"}


def _fraction(n: int) -> str:
    """'a twentieth', 'a third', 'a forty-second'; '1/150' beyond 99."""
    if n in _ORDINALS:
        return f"a {_ORDINALS[n]}"
    if n > 99:
        return f"1/{n}"
    tens, units = divmod(n, 10)
    if units == 0:
        return f"a {_TENS[tens]}ieth"
    return f"a {_TENS[tens]}y-{_UNITS[units]}"


def _share(factor: Decimal) -> str:
    """How much of today's input a budget still covers: 'a twentieth', or '83%' below twice as dear."""
    n = int(factor.quantize(Decimal(1), ROUND_HALF_UP))
    if n < 2:
        return f"{int((Decimal(100) / factor).quantize(Decimal(1), ROUND_HALF_UP))}%"
    return _fraction(n)


def _effort_text(effort: str | None) -> str:
    return effort or "default"


async def preview_change(ctx: CheckContext, vmodel: str, model_id: str, tag: str, max_tokens: int | None = None,
                         effort: str | None = None) -> ChangePreview:
    s = load_snapshot()
    now = _vmodel(s, vmodel)
    ep = await _endpoint(ctx, s, model_id, tag)
    after = _pointed(now, ep, max_tokens or now.max_tokens, effort)
    prices = [("Input", now.input_price, after.input_price), ("Output", now.output_price, after.output_price),
              ("Cached input", now.cache_read_price, after.cache_read_price)]
    rows = [("Model", now.openrouter_id, after.openrouter_id, ""), ("Endpoint", now.endpoint, after.endpoint, "")]
    factors = []
    for what, a, b in prices:
        f = _factor(a, b)
        factors.append(f)
        rows.append((what, format_price(a) if a is not None else "none",
                     format_price(b) if b is not None else "none", _factor_text(f)))
    rows.append(("Max tokens", str(now.max_tokens), str(after.max_tokens),
                 "same" if now.max_tokens == after.max_tokens else ""))
    rows.append(("Reasoning effort", _effort_text(now.reasoning_effort), _effort_text(after.reasoning_effort), ""))

    up = [f for f in factors if f is not None and f > 1]
    dearer = bool(up)
    if dearer:
        lo, hi = (int(min(up).quantize(Decimal(1), ROUND_HALF_UP)), int(max(up).quantize(Decimal(1), ROUND_HALF_UP)))
        factor_range = f"About {hi} times dearer per token" if lo == hi else f"About {lo} to {hi} times dearer per token"
    else:
        factor_range = "Not dearer per token"

    callers = ([c for c in s.clients if c.team == "production" and vmodel in c.models]
               + [c for c in s.clients if c.team == "experiments"])
    budget_note = None
    input_factor = factors[0]
    if dearer and callers and input_factor is not None and input_factor > 1:
        first = callers[0]
        share = _share(input_factor)
        budget_note = (f"Budgets stay as they are, so they now buy fewer tokens: {first.name}'s "
                       f"{format_budget(first.budget)} a month covers about {share} of the input it does today.")

    models = {m.name: (after if m.name == vmodel else m) for m in s.models}
    simple, advanced = models.get("vmodel-simple-chat"), models.get("vmodel-advanced-chat")
    title = None
    if simple and advanced and (simple.input_price > advanced.input_price or simple.output_price > advanced.output_price):
        title = TITLE_WARNING
    return ChangePreview(rows=rows, dearer=dearer, factor_range=factor_range, budget_note=budget_note,
                         callers=[(c.name, c.team, format_budget(c.budget)) for c in callers],
                         rules_passed=list(RULES_PASSED), title_warning=title)


async def filled(ctx: CheckContext, m: ModelName) -> ModelName:
    """m with its endpoint's output limit and the model's levels. Stored when a name is added or changed; a name
    from the seed has neither, so they are read from the live list once (Unreachable if it can't be read)."""
    if m.max_output is not None and (m.effort_levels or not m.reasoning):
        return m
    ep = next((e for e in await fresh_endpoints(ctx.openrouter, m.openrouter_id) if e.tag == m.endpoint), None)
    if ep is None:
        return m
    return m.replace(max_output=ep.max_output, effort_levels=ep.effort_levels or m.effort_levels)


@writes
async def edit_model(ctx: CheckContext, name: str, *, max_tokens_text: str, effort: str | None) -> ApplyResult | None:
    """Max tokens and reasoning effort, checked against what was stored at add time: no live call, unless the name
    came from the seed and has never been checked (filled)."""
    s = load_snapshot()
    m = await filled(ctx, s.model(name))
    max_tokens, problems = check_max_tokens_text(max_tokens_text, m.max_output)
    problems += check_effort(effort, m.effort_levels, m.reasoning)
    if problems:
        raise Refused(problems)
    edited = m.replace(max_tokens=max_tokens, reasoning_effort=effort or None)
    return await _save(ctx, s.replace(models=tuple(edited if x.name == name else x for x in s.models)))


@writes
async def remove_model(ctx: CheckContext, name: str) -> ApplyResult | None:
    s = load_snapshot()
    problems = check_remove_model(name, s)
    if problems:
        raise Refused(problems)
    return await _save(ctx, s.replace(models=tuple(m for m in s.models if m.name != name)))


@writes
async def update_price(ctx: CheckContext, name: str) -> ApplyResult | None:
    s = load_snapshot()
    m = s.model(name)
    ep = await _endpoint(ctx, s, m.openrouter_id, m.endpoint)
    updated = m.replace(input_price=ep.prompt, output_price=ep.completion,
                        cache_read_price=ep.cache_read if (ep.caches or m.cache_read_price is not None) else None)
    return await _save(ctx, s.replace(models=tuple(updated if x.name == name else x for x in s.models)))


@writes
async def apply_now(ctx: CheckContext) -> ApplyResult:
    """The Apply button: every name against the live list first, then apply."""
    s = load_snapshot()
    models = {m.id: m for m in await ctx.openrouter.live_models()}
    live = {(e.model_id, e.tag): e for e in await ctx.openrouter.zdr_endpoints(models)}
    problems = [Problem("", f"{m.name}: {p.message}")
                for m in s.models for p in check_against_live(m, live.get((m.openrouter_id, m.endpoint)))]
    if problems:
        raise Refused(problems)
    return await apply(ctx, s)
