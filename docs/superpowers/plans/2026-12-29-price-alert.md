# Price Alert Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A price mismatch found by the configurator's hourly check reaches the owner as a Grafana email.

**Architecture:** `/metrics` renders the latest stored price check beside the status check and the reconciliation. Grafana's rules, in the home's own repository, read the new figures.

**Tech Stack:** Python 3.11, pytest; Prometheus and Grafana.

**Spec:** `docs/superpowers/specs/2026-12-29-price-alert-design.md`

## Global Constraints

- `/metrics` never calls out on a scrape; existing names, texts and order stay as they are.
- An unknown figure is left out, never 0.
- No model calls, no cost. Nothing specific to the owner's home in this repository.

## Review Focus

- OpenRouter unreachable at the last check: the figures are missing, not 0 (Task 1's test).
- An endpoint gone from the live list counts like a changed price (Task 1's test).
- No mismatch gives an explicit 0, so the alert can clear (Task 1's test).
- A short outage while a price is wrong must not clear the alert (Task 2's query).

## Task 1: The price check on `/metrics`

**Files:** `configurator/app/services/metrics.py`, `configurator/app/web/pages.py`, `configurator/tests/test_metrics.py`, `README.md`, `docs/requirements.md`

**Produces:** `render_metrics(status, prices, reconcile)`, each `CheckRun | None`; `rapidselector_price_mismatch{model}`, `rapidselector_prices_last_run_timestamp_seconds`, rendered last.

- [x] Failing tests: of three rows, two mismatches give 1 and the `ok` one 0; `{"unreachable": ["openrouter"]}` gives only the timestamp; the route serves the figures.
- [x] Run them, see them fail; implement; run the whole suite (coverage at least 90%).
- [x] README's metrics list and `docs/requirements.md`'s `/metrics` line.
- [x] Commit.

## Task 2: On the host and in Grafana (after the merge; with the owner)

- [ ] The owner updates the clone and rebuilds the configurator; `rapidselector_price_mismatch` appears in Prometheus.
- [ ] New rule "Rapid-selector: Price Changed", folder Alerts, group LLM: `max by (model) (rapidselector_price_mismatch or (last_over_time(rapidselector_price_mismatch[3h]) unless on() rapidselector_price_mismatch))`, an instant query, one alert per `model`, reduce `last`, `> 0`, for 0s, no data = OK. While figures exist only they count, so a removed name clears at the next check; the 3 hours carry the last ones over a short outage. The summary names `{{ $labels.model }}`. Its description: **Update price**, then restart the gateway; resolved means the configurator's price is right, not that the gateway has restarted.
- [ ] "Cost Figures Stale": add `time() - max(rapidselector_prices_last_run_timestamp_seconds)`, stale above 10800 seconds; and `absent_over_time(rapidselector_price_mismatch[3h]) or vector(0)`, above 0: the check runs but has not reached OpenRouter for 3 hours. Name both in the description.
- [ ] Both recorded in the home's own repository.
- [ ] Test the email, not only the firing (`docs/decisions.md`, D8).
