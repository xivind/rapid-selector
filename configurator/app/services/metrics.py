"""/metrics, from stored runs only: the names, help texts and order status.sh and reconcile.sh printed with
--prometheus, so Grafana's dashboard and alerts keep working; then the price check's. A figure not known is left
out."""

from app.storage.models import CheckRun


def _key(data: dict, field: str):
    return (data.get("key") or {}).get(field)


def _disabled(data: dict):
    key = data.get("key")
    return None if not key else (1 if key["disabled"] else 0)


STATUS = [
    ("openrouter_balance_usd", "OpenRouter balance (credits minus usage), USD.", lambda d: d.get("balance_usd")),
    ("openrouter_key_limit_usd", "Credit limit of the inference key, USD.", lambda d: _key(d, "limit_usd")),
    ("openrouter_key_remaining_usd", "What is left of the inference key's limit, USD.",
     lambda d: _key(d, "remaining_usd")),
    ("openrouter_key_usage_month_usd", "Inference key usage this month (UTC), USD.",
     lambda d: _key(d, "usage_month_usd")),
    ("openrouter_key_disabled", "1 if the inference key is disabled.", _disabled),
    ("management_key_days_left", "Days until the management key expires.", lambda d: d.get("management_key_days_left")),
    ("status_warnings", "Number of warnings the status check printed.", lambda d: len(d.get("warnings") or [])),
]
RECONCILE = [
    ("reconcile_flagged_lines", "Day and model lines off by more than max($0.05, 5%).", lambda d: d.get("flagged")),
    ("reconcile_max_abs_diff_usd", "Largest difference between LiteLLM and OpenRouter on one line, USD.",
     lambda d: d.get("max_abs_diff_usd")),
    ("reconcile_window_days", "Completed UTC days compared.", lambda d: d.get("days")),
]


def _price_warnings(data: dict):
    rows = data.get("rows")  # none when OpenRouter could not be reached: unknown, not 0
    return None if rows is None else sum(1 for r in rows if r["verdict"] != "ok")


PRICES = [("price_warnings", "Names whose endpoint or prices no longer match OpenRouter's live list.", _price_warnings)]


def _lines(name: str, text: str, value) -> list[str]:
    return [f"# HELP rapidselector_{name} {text}", f"# TYPE rapidselector_{name} gauge", f"rapidselector_{name} {value}"]


def _run(run: CheckRun | None, figures, last_name: str, last_text: str) -> list[str]:
    if run is None:
        return []
    out = []
    for name, text, read in figures:
        value = read(run.data or {})
        if value is not None:
            out += _lines(name, text, value)
    return out + _lines(last_name, last_text, int(run.ran_at.timestamp()))


def render_metrics(status: CheckRun | None, prices: CheckRun | None, reconcile: CheckRun | None) -> str:
    if reconcile is not None and (reconcile.data or {}).get("not_set_up"):
        reconcile = None  # without a management key it does not run, as reconcile.sh exited 3
    lines = (_run(status, STATUS, "status_last_run_timestamp_seconds", "When the status check last ran, Unix time.")
             + _run(reconcile, RECONCILE, "reconcile_last_run_timestamp_seconds",
                    "When the reconciliation last ran, Unix time.")
             + _run(prices, PRICES, "prices_last_run_timestamp_seconds", "When the price check last ran, Unix time."))
    return "".join(line + "\n" for line in lines)
