# status.sh shows both figures for the global budget: plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `status.sh` shows the global budget that blocks calls (the `litellm-proxy-budget` row) and, labelled apart, the rolling 30-day spend; the 80% warning and the reset-date check use the row.

**Architecture:** `status.sh` reads one more gateway route with `key-system-scripts`, `GET /user/info?user_id=litellm-proxy-budget`, trims it to `{spend, max_budget, budget_reset_at}` and passes it to `scripts/jq/status.jq` as `$budget`. `/user/info` joins `SCRIPTS_ROUTES` in `scripts/setup-keys.sh`; the role stays `proxy_admin_viewer`.

**Tech stack:** bash, jq 1.6, bats 1.11.0, LiteLLM v1.110.4 at level 1 against the fake upstream.

**Spec:** `docs/decisions.md`, 2026-12-02, "`status.sh` shows both figures for the global budget"; `docs/provider-facts.md`, "Does the global budget reset?"; the owner's request of 2026-12-02.

## Global constraints

- No money: level 1 only, no real keys, no OpenRouter.
- The `--prometheus` output does not change.
- Labels: `Global budget            $0.00 of $32.00 spent, resets 2027-01-01` and `Spend, last 30 days      $5.54 (the spend log, not a limit)`.
- If `/user/info` needs the master key or a stronger role than `proxy_admin_viewer`, stop and ask the owner. (Probed 2026-12-02: it does not.)

## Review focus

- No `litellm-proxy-budget` row (404): `status.sh` exits 2 and names the global budget. Wiring test on the fake.
- A `/user/info` answer holding a key value: level 1 test greps every answer for every test secret and checks `key_name` is masked.
- `/user/info` admitting more routes by prefix: level 1 test lists every route in `/openapi.json` the scripts' key's list admits.
- The global row resetting on another day than OpenRouter's key limit: logic test.

---

### Task 1: the logic, in `status.jq`

**Files:** `tests/fixtures/gateway-user-info-proxy-budget.json` (new, from the level 1 answer, values chosen), `tests/fixtures/README.md`, `tests/ops-logic.bats`, `scripts/jq/status.jq`.

**Produces:** `status.jq` takes `--argjson budget '{"spend", "max_budget", "budget_reset_at"}'`; report `.gateway` is `{spend_usd, budget_usd, reset_at}` from `$budget` and `spend_30d_usd` from `$global.spend`.

- [ ] Fixture: spend 0.75, max_budget 32.0, budget_reset_at `2026-12-01T00:00:00Z` (the fixtures' `now` is 2026-11-15).
- [ ] Tests (fail first): `.gateway` holds both figures and the reset date; the 80% warning fires on the row's spend (26 of 32) and not on a 30-day sum of 26; a global reset date other than the 1st of next month warns, naming the date.
- [ ] Implement in `status.jq`; run `npx --yes bats@1.11.0 tests/ops-logic.bats`.

### Task 2: the route and the wiring

**Files:** `scripts/setup-keys.sh` (route list and its comment), `scripts/status.sh` (read, render), `tests/fakes/upstream.py` (serve `/user/info`), `tests/gateway-api.bats`, `tests/ops-scripts.bats`, `tests/ops-wiring.bats`.

- [ ] Tests (fail first): the scripts' key reads the row (200, `max_budget` equals the config's, `budget_reset_at` a string) and saves the sample; no `/user/info` answer holds a key value; the routes the list admits are exactly the expected ones; the key is still refused on `/user/update`, `/user/delete` and model calls; `status.sh` prints both lines; `status.sh` exits 2 when the row is missing.
- [ ] Implement; run `tests/run.sh tests/gateway-api.bats tests/keys.bats tests/ops-scripts.bats tests/ops-wiring.bats`.

### Task 3: docs and records

- [ ] `scripts/README.md`, `docs/user-guide.md` ("Check cost and balance"), `docs/onboarding.md`, `docs/requirements.md`, `docs/provider-facts.md` (dated finding).
- [ ] Full level 1 suite: `tests/run.sh`; counts in the PR.
