"""What the Configuration page shows, from the configuration and the latest runs. Templates only lay it out."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from app.money import format_budget, per_million
from app.services import checks
from app.services.snapshot import Snapshot, load_snapshot
from app.storage.models import State
from app.web.filters import ago

RESTART_COMMAND = "./rapidselector.sh restart gateway"
DISPLAY = {"open-webui": "Open WebUI"}
SUBTITLE = {"open-webui": "chat", "system-tests": "smoke test"}
RULES = [
    ("One provider", "OpenRouter is the only provider, until local inference is added."),
    ("Named models only", "No wildcard names and no :free variants."),
    ("Pinned, no retention", "One host per name, fallbacks off, zero data retention."),
    ("Allowed hosts only", "A name’s host must be one of the allowed hosts."),
    ("Correct prices", "Non-zero, and matching the host on OpenRouter’s live list."),
    ("Cache prices", "A host that caches has its cache price, so cached tokens count right."),
    ("Output limit", "Every name has a max tokens value."),
    ("Global fits the key’s limit", "The global budget is no more than the OpenRouter key’s monthly limit."),
    ("Teams fit the global budget", "Team budgets add up to no more than the global budget."),
    ("Keys fit their team", "Key budgets add up to no more than their team’s budget."),
    ("Production calls virtual models", "Production clients call virtual models only."),
    ("Monthly reset", "Budgets reset on the 1st, 00:00 UTC."),
    ("No prompts stored", "The spend log never keeps prompts or responses."),
]


def display_name(client: str) -> str:
    return DISPLAY.get(client, client)


def rate(price: Decimal | None) -> str:
    """A price per million tokens as the Models table shows it: plain, every digit, '–' for none."""
    return "–" if price is None else format(per_million(price), "f")


def tokens_short(n: int) -> str:
    if n % 1_000_000 == 0:
        return f"{n // 1_000_000}M"
    if n % 1000 == 0:
        return f"{n // 1000}k"
    return f"{n:,}"


def limits_text(c) -> str:
    if c.rpm is None and c.tpm is None:
        return "none: a person types" if c.name == "open-webui" else "none"
    parts = []
    if c.rpm is not None:
        parts.append(f"{c.rpm} requests")
    if c.tpm is not None:
        parts.append(f"{tokens_short(c.tpm)} tokens")
    return " · ".join(parts)


def _split_ago(text: str) -> tuple[str, str]:
    """'4 min ago' → ('4 min', 'ago') for the tile's big figure; other texts stay whole."""
    return (text.removesuffix(" ago"), "ago") if text.endswith(" ago") else (text, "")


def _long_date(iso: str) -> str:
    return date.fromisoformat(iso[:10]).strftime("%-d %b %Y")


@dataclass
class Tile:
    state: str  # "ok", "not set up", "not available", "not run"
    data: dict


def _tiles(s: Snapshot, now: datetime) -> dict:
    status, prices, reconcile = checks.latest("status"), checks.latest("prices"), checks.latest("reconcile")
    d = (status.data or {}) if status else {}
    unreadable = {u["figure"] for u in d.get("unreadable", [])}

    def state(figure_missing: bool, figure: str) -> str:
        if not status:
            return "not run"
        if d.get("not_set_up"):
            return "not set up"
        if figure in unreadable or figure_missing:
            return "not available"
        return "ok"

    key = d.get("key")
    inference = {"name": s.inference_key_name, "state": state(key is None, "inference key"), "key": key}
    if key:
        limit = key.get("limit_usd")
        reset = key.get("limit_reset")
        limit_text = f"Monthly limit {format_budget(Decimal(limit))}" if limit is not None else "No limit"
        reset_text = "resets on the 1st" if reset == "monthly" else f"resets {reset or 'never'}"
        inference["help"] = f"The OpenRouter key the gateway calls with. {limit_text}, {reset_text}."
        inference["expiry"] = f"Expires {_long_date(key['expires_at'])}" if key.get("expires_at") else "No expiry"
    days = d.get("management_key_days_left")
    management = {"state": state(days is None and not d.get("management_key_expires"), "expiry"), "days": days,
                  "expires": _long_date(d["management_key_expires"]) if d.get("management_key_expires") else None}
    if management["state"] == "not available" and status and not d.get("not_set_up"):
        management["state"] = "ok"  # the key works; only its expiry is unknown
    status_ago = _split_ago(ago(status.ran_at, now)) if status else ("Never", "")
    return {
        "inference": inference, "management": management,
        "status": {"big": status_ago[0], "small": status_ago[1], "title": status.ran_at if status else None},
        "prices": {"text": ago(prices.ran_at, now) if prices else "never", "at": prices.ran_at if prices else None},
        "reconciled": {"text": "not set up" if reconcile and (reconcile.data or {}).get("not_set_up")
                       else (ago(reconcile.ran_at, now) if reconcile else "never"),
                       "at": reconcile.ran_at if reconcile else None},
    }


# Each warning's title, from the start of the text the checks write (status.jq's texts, kept as they are).
# tests/test_configuration_page.py runs every text the checks can write through this, so a new one can't fall
# through unnoticed.
TITLES = [
    ("balance ", "Low balance"),
    ("the inference key's limit resets ", "Key limit not monthly"),
    ("the inference key ", "Inference key disabled"),
    ("the management key exp", "Management key expiring"),
    ("The management key cannot read ", "A figure could not be read"),
    ("no key named ", "Inference key not found"),
    ("The global budget ", "Global budget and the key's limit"),
    ("Reconciliation: ", "Spend differs from OpenRouter's"),
    (checks.TITLE, "Open WebUI's title model"),
]
PRICE_ROW = re.compile(r"^\S+ \([^)]+\): ")


def warning_title(w: checks.Warning) -> str:
    action, text = w.action or "", w.text
    by_action = {"copy-restart": "Gateway restart needed", "update-price": "Price changed on a host",
                 "delete-key": "Unknown key in the gateway", "apply-again": "Not fully applied"}
    if action.split(":")[0] in by_action:
        return by_action[action.split(":")[0]]
    if " could not reach " in text:
        return "A check could not run"
    for start, title in TITLES:
        if text.startswith(start):
            return title
    if " keys named " in text:
        return "Inference key name not unique"
    if " spent (" in text:
        return "Budget nearly spent"
    if " resets on " in text:
        return "Budget resets not aligned"
    if PRICE_ROW.match(text):
        return "Name no longer matches the live list"
    return "Warning"


def _warnings(now: datetime) -> list[dict]:
    """The page's rows: a restart need is its banner only (the API, with no banners, keeps the row)."""
    rows = []
    for w in checks.warnings(now):
        if w.action == "copy-restart":
            continue
        rows.append({"title": warning_title(w), "text": w.text, "kind": w.kind, "action": w.action})
    return rows


def _banners(s: Snapshot) -> list[str]:
    status = checks.latest("status")
    d = (status.data or {}) if status else {}
    out = []
    if not State.read("applied_once", False):
        out.append("not-applied")
    written = State.read("file_written_at")
    if d.get("restart_needed") or (written and (not status or status.ran_at < datetime.fromisoformat(written))):
        out.append("restart")  # the file changed after the last status check: it can't have been restarted yet
    if "gateway" in d.get("unreachable", []):
        out.append("gateway-down")
    return out


def _grid(s: Snapshot) -> dict:
    prod = [c for c in s.clients if c.team == "production"]
    exp = [c for c in s.clients if c.team == "experiments"]
    cols = ([{"id": "team-production", "name": "Team production", "sub": "virtual only", "team": True, "edge": False}]
            + [{"id": c.name, "name": display_name(c.name), "sub": SUBTITLE.get(c.name, "added client"),
                "team": False, "edge": False, "client": c} for c in prod]
            + [{"id": "team-experiments", "name": "Team experiments", "sub": "all models", "team": True, "edge": True}]
            + [{"id": c.name, "name": display_name(c.name), "sub": SUBTITLE.get(c.name, "added client"),
                "team": False, "edge": False, "client": c} for c in exp])

    def on(m, col) -> bool:
        if col["id"] == "team-production":
            return m.kind == "vmodel"
        if col["id"] == "team-experiments":
            return True
        c = col["client"]
        return c.team == "experiments" or m.name in c.models

    def row(m):
        return {"name": m.name, "cells": [{"col": col["id"], "on": on(m, col), "team": col["team"],
                                           "edge": col["edge"]} for col in cols]}

    models = shown_order(s.models)
    return {"cols": cols, "vrows": [row(m) for m in models if m.kind == "vmodel"],
            "mrows": [row(m) for m in models if m.kind == "experiment"]}


# The page's order (the mockups): the chat virtual models, the agent ones and coding, then added virtual models
# and the model@host names in the order they were added.
SHOWN_FIRST = ("vmodel-simple-chat", "vmodel-advanced-chat", "vmodel-simple-agent", "vmodel-advanced-agent",
               "vmodel-coding")


def shown_order(models) -> list:
    rank = {name: i for i, name in enumerate(SHOWN_FIRST)}
    return sorted(models, key=lambda m: (m.kind != "vmodel", rank.get(m.name, len(rank))))


def _budgets(s: Snapshot) -> list[dict]:
    def bar(name, used, total, note):
        pct = 0 if not total else min(100, round(used / total * 100))
        return {"name": name, "used": format_budget(used), "total": format_budget(total), "pct": f"{pct}%",
                "note": note}

    teams = sum(s.team_budgets.values(), Decimal(0))
    out = [bar("Global", teams, s.global_budget, "Given out to the two teams. Changing it needs a gateway restart.")]
    for team in ("production", "experiments"):
        members = [c for c in s.clients if c.team == team]
        used = sum((c.budget for c in members), Decimal(0))
        note = ", ".join(f"{display_name(c.name)} {format_budget(c.budget)}" for c in members) + "." if members \
            else "No clients yet."
        out.append(bar(f"Team {team}", used, s.team_budgets[team], note))
    return out


def configuration(now: datetime) -> dict:
    s = load_snapshot()
    return {
        "s": s, "banners": _banners(s), "restart_command": RESTART_COMMAND, "tiles": _tiles(s, now),
        "warnings": _warnings(now), "grid": _grid(s),
        "clients": [{"name": c.name, "display": display_name(c.name), "team": c.team, "key": f"key-{c.name}",
                     "budget": format_budget(c.budget), "limits": limits_text(c), "builtin": c.builtin}
                    for c in s.clients],
        "models": [{"name": m.name, "virtual": m.kind == "vmodel", "default": m.default, "model": m.openrouter_id,
                    "endpoint": m.endpoint, "max": m.max_tokens,
                    "effort": f"effort: {m.reasoning_effort or 'default'}" if m.reasoning else "",
                    "inp": rate(m.input_price), "out": rate(m.output_price), "cache": rate(m.cache_read_price)}
                   for m in shown_order(s.models)],
        "budgets": _budgets(s), "rules": RULES, "gateway_url": None,
    }
