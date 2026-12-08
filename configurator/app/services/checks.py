"""The checks on a timer, as scripts/status.sh, check-prices.sh and reconcile.sh did (their jq programs' figures,
thresholds and texts), and the warnings list built from their latest runs."""

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.errors import GatewayRefused, InferenceKeyProblem, NotPermitted, Unreachable
from app.money import format_money
from app.services.context import CheckContext
from app.services.livelist import check_against_live, store_models
from app.services.rules import rule_global_fits_key_limit
from app.services.litellm import key_hash
from app.services.snapshot import Snapshot, load_snapshot
from app.storage.models import CheckRun, ModelRow, Setting, State

LOW_BALANCE = Decimal(10)
BUDGET_WARN_SHARE = Decimal("0.8")
KEY_EXPIRY_WARN_DAYS = 30
FLAG_FLOOR = Decimal("0.05")
FLAG_SHARE = Decimal("0.05")
RESTART = "Restart needed: the gateway runs an older configuration."
TITLE = ("vmodel-simple-chat is dearer than vmodel-advanced-chat: Open WebUI's titles no longer use the cheaper "
         "model.")
SOURCES = {"gateway": "the gateway", "openrouter": "OpenRouter", "management": "OpenRouter's management API"}
LABELS = {"status": "The status check", "prices": "The price check", "reconcile": "The reconciliation"}
FIXABLE = ("price is now", "cache price is now", "the endpoint caches at", "the endpoint lists no cache price")


@dataclass(frozen=True)
class Warning:
    kind: str  # "error" (red) or "due" (amber, doesn't block)
    text: str
    action: str | None = None  # "copy-restart", "update-price:<name>", "delete-key:<hash>", "apply-again"


def _plain(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _json(value):
    """Decimals as exact text, so a stored figure never passes through a float."""
    if isinstance(value, Decimal):
        return _plain(value)
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    return value


def _dec(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _epoch(text: str | None) -> datetime | None:
    """As common.jq's epoch: a date or a time, fractions and offsets dropped."""
    if not text:
        return None
    text = text + "T00:00:00" if len(text) == 10 else text[:19]
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


KEEP_RUNS = 100  # per check: only the latest is read, the rest is a day's history for a look by hand


def _store(check: str, now: datetime, data: dict, ok: bool, error: str | None = None) -> CheckRun:
    run = CheckRun.create(check=check, ran_at=now, ok=ok, data=_json(data), error=error)
    newest = CheckRun.select(CheckRun.id).where(CheckRun.check == check).order_by(CheckRun.id.desc()).limit(KEEP_RUNS)
    CheckRun.delete().where((CheckRun.check == check) & CheckRun.id.not_in(newest)).execute()
    return run


def _error_text(unreachable: dict[str, str]) -> str | None:
    return "; ".join(f"{src} unreachable: {detail}" for src, detail in unreachable.items()) or None


# Status.

def _running_differs(s: Snapshot, models: list[dict], running) -> bool:
    def wanted(m):
        return (m.name, f"openrouter/{m.openrouter_id}", m.endpoint, m.input_price, m.output_price,
                m.cache_read_price, m.max_tokens, m.reasoning_effort)

    def runs(entry):
        p = entry.get("litellm_params") or {}
        order = (((p.get("extra_body") or {}).get("provider") or {}).get("order") or [None])[0]
        return (entry.get("model_name"), p.get("model"), order, _dec(p.get("input_cost_per_token")),
                _dec(p.get("output_cost_per_token")), _dec(p.get("cache_read_input_token_cost")), p.get("max_tokens"),
                p.get("reasoning_effort"))

    if sorted(map(wanted, s.models), key=str) != sorted(map(runs, models), key=str):
        return True
    return running.global_budget != s.global_budget or running.retention_days != s.retention_days


async def _management_part(ctx: CheckContext, s: Snapshot, d: dict) -> str | None:
    """The OpenRouter figures. Returns why rule 8 could not be checked, if it could not."""
    orc, rule_8 = ctx.openrouter, None
    try:
        credits = await orc.credits()
        d["balance_usd"] = credits.total - credits.usage
    except NotPermitted as e:
        d["unreadable"].append({"figure": e.figure, "detail": e.detail})
    try:
        k = await orc.inference_key(s.inference_key_name)
        d["key"] = {"name": s.inference_key_name, "disabled": k.disabled, "limit_usd": k.limit,
                    "remaining_usd": k.remaining, "usage_day_usd": k.usage_daily, "usage_week_usd": k.usage_weekly,
                    "usage_month_usd": k.usage_monthly, "limit_reset": k.limit_reset, "expires_at": k.expires_at}
    except NotPermitted as e:
        d["unreadable"].append({"figure": e.figure, "detail": e.detail})
        rule_8 = e.detail
    except InferenceKeyProblem as e:
        d["key_problem"] = str(e)
        rule_8 = str(e)
    expires = await orc.management_key_expiry()
    if expires is None and s.management_key_expires:
        expires = datetime.combine(s.management_key_expires, datetime.min.time(), timezone.utc)
    d["management_key_expires"] = expires.date().isoformat() if expires else None
    return rule_8


async def _gateway_part(ctx: CheckContext, s: Snapshot, d: dict) -> None:
    gw = ctx.litellm
    row = await gw.global_budget_row()
    spend = await gw.global_spend()
    d["gateway"] = {"spend_usd": _dec(row.get("spend")), "budget_usd": _dec(row.get("max_budget")),
                    "reset_at": row.get("budget_reset_at"), "spend_30d_usd": _dec(spend.get("spend")) or Decimal(0)}
    for team in ("team-production", "team-experiments"):
        try:
            t = (await gw.team_info(team))["team_info"]
        except GatewayRefused as e:
            if e.status == 404:  # not applied yet: the "Not applied yet" banner says so
                continue
            raise
        d["teams"].append({"id": t["team_id"], "spend_usd": _dec(t.get("spend")), "budget_usd": _dec(t.get("max_budget")),
                           "reset_at": t.get("budget_reset_at")})
    # Known by hash, not by name: an old key named like a client must still show, to be deleted.
    known = {c.key_hash for c in s.clients if c.key_hash} | {
        key_hash(ctx.settings.key_open_webui), key_hash(ctx.settings.key_system_tests)}
    d["unknown_keys"] = [{"hash": k["token"], "alias": k.get("key_alias"), "team_id": k.get("team_id")}
                         for k in await gw.list_keys() if k.get("token") not in known]
    running = await gw.running_settings()
    d["running"] = {"global_budget": running.global_budget, "retention_days": running.retention_days,
                    "version": running.version}
    if State.read("applied_once", False):
        d["restart_needed"] = _running_differs(s, await gw.model_info(), running)


async def run_status(ctx: CheckContext) -> CheckRun:
    now = ctx.clock()
    s = load_snapshot()
    not_set_up = not ctx.openrouter.management_key
    d = {"not_set_up": not_set_up, "balance_usd": None, "key": None, "forecast_month_usd": None, "gateway": None,
         "teams": [], "management_key_days_left": None, "unknown_keys": [], "restart_needed": False, "running": None,
         "unreadable": [], "unreachable": [], "warnings": [], "kinds": []}
    unreachable: dict[str, str] = {}

    def warn(kind, text):
        d["warnings"].append(text)
        d["kinds"].append(kind)

    rule_8 = None
    if not not_set_up:
        try:
            rule_8 = await _management_part(ctx, s, d)
        except Unreachable as e:
            unreachable["management"] = e.detail
    try:
        await _gateway_part(ctx, s, d)
    except Unreachable as e:
        unreachable["gateway"] = e.detail
        d["teams"], d["unknown_keys"] = [], []
    except GatewayRefused as e:  # a wrong master key, say: the figures are as unknown as when it is down
        unreachable["gateway"] = str(e)
        d["teams"], d["unknown_keys"] = [], []

    # status.jq's figures and warnings, in its order.
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    days_in_month = Decimal((next_month - month_start).days)
    days_elapsed = max(Decimal(str((now - month_start).total_seconds())) / 86400, Decimal(1))
    k = d["key"]
    if k:
        d["forecast_month_usd"] = k["usage_month_usd"] / days_elapsed * days_in_month
    expires = _epoch(d.get("management_key_expires"))
    if expires:
        d["management_key_days_left"] = math.floor((expires - now).total_seconds() / 86400)
    budgets = []
    if d["gateway"]:
        g = d["gateway"]
        budgets = [{"name": "the global budget", "spend": g["spend_usd"], "budget": g["budget_usd"],
                    "reset_at": g["reset_at"]}]
        budgets += [{"name": f"{t['id']}'s budget", "spend": t["spend_usd"], "budget": t["budget_usd"],
                     "reset_at": t["reset_at"]} for t in d["teams"]]

    if d["balance_usd"] is not None and d["balance_usd"] < LOW_BALANCE:
        warn("due", f"balance {format_money(d['balance_usd'])} is below {format_money(LOW_BALANCE)}: OpenRouter adds "
                    "billing checks, so calls get slower and speed comparisons are unreliable")
    if k and k["disabled"]:
        warn("error", f"the inference key {k['name']} is disabled: every model call fails")
    for b in budgets:
        if b["budget"] and b["budget"] > 0 and b["spend"] is not None and b["spend"] > BUDGET_WARN_SHARE * b["budget"]:
            share = math.floor(b["spend"] / b["budget"] * 100)
            warn("due", f"{b['name']} is {share}% spent ({format_money(b['spend'])} of {format_money(b['budget'])})")
    if k and k["limit_reset"] != "monthly":
        warn("due", f"the inference key's limit resets {k['limit_reset'] or 'never'}, not monthly like the gateway's "
                    "budgets")
    else:
        for b in budgets:
            if b["budget"] is not None and _epoch(b["reset_at"]) != next_month:
                warn("due", f"{b['name']} resets on {b['reset_at'] or 'no date'}, OpenRouter's key limit on "
                            f"{next_month.date().isoformat()}")
    days_left = d["management_key_days_left"]
    if days_left is not None and days_left < 0:
        warn("error", f"the management key expired on {d['management_key_expires']}: make a new one in OpenRouter's "
                      "dashboard")
    elif days_left is not None and days_left < KEY_EXPIRY_WARN_DAYS:
        warn("due", f"the management key expires in {days_left} days ({d['management_key_expires']}): make a new "
                    "one in OpenRouter's dashboard")

    for u in d["unreadable"]:
        warn("error", f"The management key cannot read the {u['figure']}: {u['detail']}")
    if d.get("key_problem"):
        warn("error", d["key_problem"])
    if rule_8:
        warn("due", f"The global budget could not be checked against the inference key's limit: {rule_8}")
    elif k:
        for p in rule_global_fits_key_limit(s.global_budget, k["limit_usd"]):
            warn("error", p.message)
    if d["restart_needed"]:
        warn("due", RESTART)
    for u in d["unknown_keys"]:
        warn("error", _unknown_key_warning(u))

    d["unreachable"] = list(unreachable)
    return _store("status", now, d, ok=_status_ok(d), error=_error_text(unreachable))


def _unknown_key_warning(u: dict) -> str:
    return f"Unknown key {u['alias'] or u['hash'][:8]} in LiteLLM."


def _status_ok(d: dict) -> bool:
    return not d.get("warnings") and not d.get("unreachable")


def forget_unknown_key(hash_: str) -> None:
    """A deleted unknown key leaves the last status check at once, with its warning: else the page and the API
    showed it until the next run, up to 15 minutes later."""
    run = latest("status")
    d = dict(run.data or {}) if run else {}
    gone = [u for u in d.get("unknown_keys") or [] if u["hash"] == hash_]
    if not gone:
        return
    kept = [(w, k) for w, k in zip(d["warnings"], d["kinds"]) if w != _unknown_key_warning(gone[0])]
    d["unknown_keys"] = [u for u in d["unknown_keys"] if u["hash"] != hash_]
    d["warnings"], d["kinds"] = [w for w, _ in kept], [k for _, k in kept]
    run.data, run.ok = d, _status_ok(d)
    run.save()


# Prices.

async def run_prices(ctx: CheckContext) -> CheckRun:
    now = ctx.clock()
    s = load_snapshot()
    try:
        live_models = await ctx.openrouter.live_models()
        live = {(e.model_id, e.tag): e for e in
                await ctx.openrouter.zdr_endpoints({m.id: m for m in live_models})}
    except Unreachable as e:
        return _store("prices", now, {"unreachable": [e.source]}, ok=False, error=str(e))
    store_models(live_models, now)
    rows = []
    for m in s.models:
        ep = live.get((m.openrouter_id, m.endpoint))
        problems = check_against_live(m, ep)
        rows.append({"name": m.name, "endpoint": m.endpoint, "verdict": problems[0].message if problems else "ok"})
        # Not prices, so no warning: the output limit and accepted levels follow the live list. Only these two
        # columns, so a change saved while the list was fetched is never undone.
        if ep and (ep.max_output, ep.effort_levels) != (m.max_output, m.effort_levels):
            ModelRow.update(max_output=ep.max_output, effort_levels=" ".join(ep.effort_levels)).where(
                ModelRow.name == m.name, ModelRow.openrouter_id == m.openrouter_id,
                ModelRow.endpoint == m.endpoint).execute()
    return _store("prices", now, {"rows": rows}, ok=all(r["verdict"] == "ok" for r in rows))


# Reconciliation.

def _flagged(g: Decimal, o: Decimal) -> bool:
    return abs(g - o) > max(FLAG_FLOOR, FLAG_SHARE * o)


def _reconcile(gateway_rows: list[dict], activity: list[dict], first: str, last: str) -> dict:
    """reconcile.jq: per UTC day and OpenRouter model id, what LiteLLM recorded against what OpenRouter charged."""
    gw, orr = {}, {}
    for r in gateway_rows:
        day = r["date"][:10]
        if first <= day <= last:
            for model, v in (r.get("breakdown", {}).get("models") or {}).items():
                key = (day, model.removeprefix("openrouter/"))
                gw[key] = gw.get(key, Decimal(0)) + (_dec((v.get("metrics") or {}).get("spend")) or Decimal(0))
    for r in activity:
        day = r["date"][:10]
        if first <= day <= last:
            key = (day, r["model"])
            orr[key] = orr.get(key, Decimal(0)) + (_dec(r.get("usage")) or Decimal(0))
    keys = sorted(set(gw) | set(orr), key=lambda k: (k[0], k[1]))
    keys.sort(key=lambda k: k[0], reverse=True)  # newest day first, then by model
    lines = []
    for day, model in keys:
        g, o = gw.get((day, model), Decimal(0)), orr.get((day, model), Decimal(0))
        lines.append({"day": day, "model": model, "gateway_usd": g, "openrouter_usd": o, "diff_usd": g - o,
                      "flagged": _flagged(g, o)})
    totals = []
    for day in dict.fromkeys(line["day"] for line in lines):
        same = [x for x in lines if x["day"] == day]
        g, o = sum((x["gateway_usd"] for x in same), Decimal(0)), sum((x["openrouter_usd"] for x in same), Decimal(0))
        totals.append({"day": day, "gateway_usd": g, "openrouter_usd": o, "diff_usd": g - o,
                       "flagged": any(x["flagged"] for x in same)})
    return {"lines": lines, "day_totals": totals, "flagged": sum(1 for x in lines if x["flagged"]),
            "max_abs_diff_usd": max((abs(x["diff_usd"]) for x in lines), default=Decimal(0))}


async def run_reconcile(ctx: CheckContext, days: int = 7) -> CheckRun:
    """The completed UTC days before today."""
    now = ctx.clock()
    if not ctx.openrouter.management_key:
        return _store("reconcile", now, {"not_set_up": True}, ok=True)
    s = load_snapshot()
    today = now.date()
    first, last = (today - timedelta(days=days)).isoformat(), (today - timedelta(days=1)).isoformat()
    window = {"days": days, "first": first, "last": last}
    try:
        key = await ctx.openrouter.inference_key(s.inference_key_name)
        activity = await ctx.openrouter.activity(key.hash)
        gateway_rows = await ctx.litellm.daily_activity(date.fromisoformat(first), date.fromisoformat(last))
    except Unreachable as e:
        return _store("reconcile", now, window | {"unreachable": [e.source]}, ok=False, error=str(e))
    except NotPermitted as e:
        text = f"The management key cannot read the {e.figure}: {e.detail}"
        return _store("reconcile", now, window | {"warnings": [text], "kinds": ["error"]}, ok=False,
                      error=str(e))
    except InferenceKeyProblem as e:
        return _store("reconcile", now, window | {"warnings": [str(e)], "kinds": ["error"]}, ok=False, error=str(e))
    d = window | _reconcile(gateway_rows, activity, first, last)
    n = d["flagged"]
    d["warnings"], d["kinds"] = [], []
    if n:
        d["warnings"].append(
            f"Reconciliation: {n} line{'s' if n != 1 else ''} differ{'' if n != 1 else 's'} between the gateway and "
            f"OpenRouter by more than $0.05 or 5%, the largest by {format_money(d['max_abs_diff_usd'])}.")
        d["kinds"].append("due")
    return _store("reconcile", now, d, ok=n == 0)


# The warnings list.

def latest(check: str) -> CheckRun | None:
    return CheckRun.select().where(CheckRun.check == check).order_by(CheckRun.ran_at.desc(), CheckRun.id.desc()).first()


def _run_warnings(check: str, run: CheckRun) -> list[Warning]:
    data = run.data or {}
    out = [Warning("error", f"{LABELS[check]} could not reach {SOURCES[src]} at "
                            f"{run.ran_at.strftime('%Y-%m-%d %H:%M')} UTC.")
           for src in data.get("unreachable", [])]
    if check == "prices":
        for r in data.get("rows", []):
            if r["verdict"] != "ok":
                fix = f"update-price:{r['name']}" if r["verdict"].startswith(FIXABLE) else None
                out.append(Warning("error", f"{r['name']} ({r['endpoint']}): {r['verdict']}", fix))
        return out
    labels = {(u["alias"] or u["hash"][:8]): u["hash"] for u in data.get("unknown_keys", [])}
    for text, kind in zip(data.get("warnings", []), data.get("kinds", [])):
        action = None
        if text == RESTART:
            action = "copy-restart"
        elif text.startswith("Unknown key ") and text.endswith(" in LiteLLM."):
            action = f"delete-key:{labels[text.removeprefix('Unknown key ').removesuffix(' in LiteLLM.')]}"
        out.append(Warning(kind, text, action))
    return out


def warnings(now: datetime) -> list[Warning]:
    """Every row of the warnings list. "Not applied yet" is a banner, not a row."""
    out = []
    missing = State.read("apply_missing") or []
    if missing:
        out.append(Warning("error", "Not fully applied: " + "; ".join(missing), "apply-again"))
    runs = [(check, run) for check in ("status", "prices", "reconcile") if (run := latest(check))]
    for check, run in sorted(runs, key=lambda cr: cr[1].ran_at, reverse=True):  # newest first
        out += _run_warnings(check, run)
    if Setting.select().exists():
        names = {m.name: m for m in load_snapshot().models}
        simple, advanced = names.get("vmodel-simple-chat"), names.get("vmodel-advanced-chat")
        if simple and advanced and (simple.input_price > advanced.input_price
                                    or simple.output_price > advanced.output_price):
            out.append(Warning("due", TITLE))
    return out
