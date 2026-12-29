from datetime import datetime, timezone

from app.services.metrics import render_metrics
from app.storage.models import CheckRun

AT = datetime(2026, 12, 6, 19, 0, tzinfo=timezone.utc)  # 1796583600
STATUS = {"not_set_up": False, "balance_usd": "34.81",
          "key": {"name": "rapidselector-gateway", "disabled": False, "limit_usd": "35", "remaining_usd": "28",
                  "usage_day_usd": "0.0012", "usage_week_usd": "1.2", "usage_month_usd": "7", "limit_reset": "monthly"},
          "management_key_days_left": 336, "warnings": ["the global budget is 81% spent ($26.00 of $32.00)"]}
RECONCILE = {"days": 7, "first": "2026-11-29", "last": "2026-12-05", "flagged": 1, "max_abs_diff_usd": "0.3",
             "lines": [], "day_totals": [], "warnings": [], "kinds": []}


def run(check, data):
    return CheckRun(check=check, ran_at=AT, ok=False, data=data)


def test_metrics_as_the_scripts_printed_them():
    assert render_metrics(run("status", STATUS), None, run("reconcile", RECONCILE)).splitlines() == [
        "# HELP rapidselector_openrouter_balance_usd OpenRouter balance (credits minus usage), USD.",
        "# TYPE rapidselector_openrouter_balance_usd gauge",
        "rapidselector_openrouter_balance_usd 34.81",
        "# HELP rapidselector_openrouter_key_limit_usd Credit limit of the inference key, USD.",
        "# TYPE rapidselector_openrouter_key_limit_usd gauge",
        "rapidselector_openrouter_key_limit_usd 35",
        "# HELP rapidselector_openrouter_key_remaining_usd What is left of the inference key's limit, USD.",
        "# TYPE rapidselector_openrouter_key_remaining_usd gauge",
        "rapidselector_openrouter_key_remaining_usd 28",
        "# HELP rapidselector_openrouter_key_usage_month_usd Inference key usage this month (UTC), USD.",
        "# TYPE rapidselector_openrouter_key_usage_month_usd gauge",
        "rapidselector_openrouter_key_usage_month_usd 7",
        "# HELP rapidselector_openrouter_key_disabled 1 if the inference key is disabled.",
        "# TYPE rapidselector_openrouter_key_disabled gauge",
        "rapidselector_openrouter_key_disabled 0",
        "# HELP rapidselector_management_key_days_left Days until the management key expires.",
        "# TYPE rapidselector_management_key_days_left gauge",
        "rapidselector_management_key_days_left 336",
        "# HELP rapidselector_status_warnings Number of warnings the status check printed.",
        "# TYPE rapidselector_status_warnings gauge",
        "rapidselector_status_warnings 1",
        "# HELP rapidselector_status_last_run_timestamp_seconds When the status check last ran, Unix time.",
        "# TYPE rapidselector_status_last_run_timestamp_seconds gauge",
        "rapidselector_status_last_run_timestamp_seconds 1796583600",
        "# HELP rapidselector_reconcile_flagged_lines Day and model lines off by more than max($0.05, 5%).",
        "# TYPE rapidselector_reconcile_flagged_lines gauge",
        "rapidselector_reconcile_flagged_lines 1",
        "# HELP rapidselector_reconcile_max_abs_diff_usd Largest difference between LiteLLM and OpenRouter on one "
        "line, USD.",
        "# TYPE rapidselector_reconcile_max_abs_diff_usd gauge",
        "rapidselector_reconcile_max_abs_diff_usd 0.3",
        "# HELP rapidselector_reconcile_window_days Completed UTC days compared.",
        "# TYPE rapidselector_reconcile_window_days gauge",
        "rapidselector_reconcile_window_days 7",
        "# HELP rapidselector_reconcile_last_run_timestamp_seconds When the reconciliation last ran, Unix time.",
        "# TYPE rapidselector_reconcile_last_run_timestamp_seconds gauge",
        "rapidselector_reconcile_last_run_timestamp_seconds 1796583600",
    ]


def test_disabled_key_is_1():
    data = STATUS | {"key": STATUS["key"] | {"disabled": True}}
    assert "rapidselector_openrouter_key_disabled 1" in render_metrics(run("status", data), None, None)


def test_without_a_management_key_the_openrouter_figures_are_left_out():
    data = {"not_set_up": True, "balance_usd": None, "key": None, "management_key_days_left": None, "warnings": []}
    text = render_metrics(run("status", data), None, run("reconcile", {"not_set_up": True}))
    names = [line.split()[0] for line in text.splitlines() if not line.startswith("#")]
    assert names == ["rapidselector_status_warnings", "rapidselector_status_last_run_timestamp_seconds"]


def test_a_reconciliation_that_failed_shows_only_when_it_ran():
    text = render_metrics(None, None, run("reconcile", {"days": 7, "first": "x", "last": "y", "unreachable": ["gateway"]}))
    assert [line.split()[0] for line in text.splitlines() if not line.startswith("#")] == [
        "rapidselector_reconcile_window_days", "rapidselector_reconcile_last_run_timestamp_seconds"]


def price_rows(*verdicts):
    return {"rows": [{"name": f"m{i}", "endpoint": "deepinfra/fp8", "verdict": v} for i, v in enumerate(verdicts)]}


def test_price_warnings_count_every_name_that_no_longer_matches():
    data = price_rows("ok", "cache price is now 0.0000000029 per token, configured 0.00000000294",
                      "no zero data retention endpoint deepinfra/fp8 for a/b")
    assert render_metrics(None, run("prices", data), None).splitlines() == [
        "# HELP rapidselector_price_warnings Names whose endpoint or prices no longer match OpenRouter's live list.",
        "# TYPE rapidselector_price_warnings gauge",
        "rapidselector_price_warnings 2",
        "# HELP rapidselector_prices_last_run_timestamp_seconds When the price check last ran, Unix time.",
        "# TYPE rapidselector_prices_last_run_timestamp_seconds gauge",
        "rapidselector_prices_last_run_timestamp_seconds 1796583600",
    ]


def test_prices_that_all_match_are_0():
    assert "rapidselector_price_warnings 0\n" in render_metrics(None, run("prices", price_rows("ok", "ok")), None)


def test_a_price_check_that_failed_shows_only_when_it_ran():
    text = render_metrics(None, run("prices", {"unreachable": ["openrouter"]}), None)
    assert [line.split()[0] for line in text.splitlines() if not line.startswith("#")] == [
        "rapidselector_prices_last_run_timestamp_seconds"]


def test_nothing_run_yet():
    assert render_metrics(None, None, None) == ""


def test_route_off_is_404(client):
    assert client.get("/metrics").status_code == 404


def test_route_on_needs_no_password_and_calls_nothing(client, fake_openrouter, fake_litellm):
    from app.services.snapshot import load_snapshot, save_snapshot

    save_snapshot(load_snapshot().replace(metrics_enabled=True))
    CheckRun.create(check="status", ran_at=AT, ok=False, data=STATUS)
    CheckRun.create(check="prices", ran_at=AT, ok=False, data=price_rows("flex tier"))
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; version=0.0.4; charset=utf-8"
    assert "rapidselector_openrouter_balance_usd 34.81" in response.text
    assert "rapidselector_price_warnings 1" in response.text
    assert fake_openrouter.requests == [] and fake_litellm.requests == []
