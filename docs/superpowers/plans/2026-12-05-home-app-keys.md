# A home's own app keys: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A home declares its own apps in `config/home.env` and gets a key for each; the rules check enforces key budgets within their team; a home's own notes get a place in `config/notes.md`.

**Architecture:** Bash operator scripts (`scripts/lib.sh`, `setup-keys.sh`, `check-prices.sh`) configure LiteLLM through its API; no service of our own. Level 1 bats tests run the real images against the fake upstream (`tests/fakes/upstream.py`).

**Tech Stack:** bash, jq, awk, bats 1.11.0 (`npx --yes bats@1.11.0`), Docker Compose v2, LiteLLM v1.110.4.

**Spec:** `docs/superpowers/specs/2026-12-05-home-app-keys-design.md`

## Global Constraints

- Work on a branch `home-app-keys`, from `main`; one commit per task; a pull request at the end. While it is open, files the branch changes are not edited on `main`. (The decision-model check is on the branch `decisions-gate`, kept for reference: do not merge it or build on it.)
- This repository is public: nothing specific to the owner's home (figures, hosts, the owner's own services' paths) goes into code, tests or docs; les-causeurs appears only as an example. The owner's figures live in the owner's own `config/notes.md` and private repository.
- Docker suites (`tests/run.sh <file>`) run only in the cloud sandbox (claude.ai/code on the branch; start Docker with `dockerd > /tmp/dockerd.log 2>&1 &`), never on the owner's host. The no-Docker suites (`tests/checks.bats`, `tests/ops-logic.bats`, `tests/smoke-args.bats`) also run with `npx --yes bats@1.11.0 <file>` on a machine without Docker.
- No real model call and no real money anywhere in this plan; the one real call is a step in the owner's procedure.
- No decision vmodel, decision entry or decision route (`/v1/systemone`, `/v1/decisions`) anywhere: dropped by the owner, 2026-12-05 (spec, "The decision model, dropped").
- Names: app key `key-<app>`; app secret `KEY_<APP>` (upper case, `-` as `_`); settings `APP_<APP>_BUDGET`, `APP_<APP>_MODELS`, `APP_<APP>_RPM`, `APP_<APP>_TPM`; list `APP_KEYS` (space-separated, absent or empty = no apps). App names match `^[a-z][a-z0-9-]*$` and are not `open-webui`, `node-red`, `opencode`, `system-tests`, `system-scripts`.
- Style: match the existing scripts (header comment with Run, Secrets, Cost, Exit; `die`; key values to jq through the environment, never argv); docs in English, plain, dated where they record a fact.

## Review Focus

1. **An app removed from `APP_KEYS`:** its key keeps working until the owner deletes it, and `setup-keys.sh` names it as unknown. Test in Task 3.
2. **A listed app whose secret is missing:** `setup-keys.sh` exits 3 naming `KEY_<APP>` before changing anything; `up`, `status.sh` and the other scripts still run. Tests in Tasks 2 and 3.
3. **Leftover `APP_<X>_*` lines for an app not in `APP_KEYS`:** ignored, no rule failure. Test in Task 1.
4. **A second `setup-keys.sh` run after an app's models or budget changed:** the same key is updated, not a second one made. Test in Task 3.

---

### Task 1: Apps in `home.env`, and key budgets within their team

**Files:**
- Modify: `scripts/lib.sh` (app helpers; `home_env_failures`)
- Modify: `scripts/check-prices.sh` (pass the config's vmodel names to `home_env_failures`)
- Modify: `config/home.example.env` (`APP_KEYS=` with a commented les-causeurs example: the five `APP_LES_CAUSEURS_*` lines from the spec, with budget 1)
- Create: `tests/fixtures/home.apps.env` (the example plus `APP_KEYS=test-app`, `APP_TEST_APP_BUDGET=1`, `APP_TEST_APP_MODELS=vmodel-simple-chat vmodel-simple-agent`, `APP_TEST_APP_RPM=60`, `APP_TEST_APP_TPM=100000`)
- Test: `tests/checks.bats`

**Interfaces:**
- Produces, in `scripts/lib.sh`:
  - `home_app_names <file>`: prints each name in the file's `APP_KEYS`, one per line (file alone, like `home_env_value`); nothing when absent or empty.
  - `app_secret_name <app>`: prints `KEY_<APP>`.
  - `app_setting_name <app> <FIELD>`: prints `APP_<APP>_<FIELD>` (`FIELD` one of `BUDGET MODELS RPM TPM`).
  - `home_env_failures <file> <global or -> [vmodel name...]`: as today, plus app rules and the two team sums; app models are checked against the given vmodel names, only when names are given.

- [ ] **Step 1: Write the failing tests** in `tests/checks.bats`, using `tests/fixtures/home.apps.env` with `config/gateway.example.yaml` as the gateway config, and the existing `broken_home`/`home_fails` helpers (pointed at the fixture):
  - `home.env: an app passes`: exit 0, `rules ok`.
  - `home.env: the example lists no apps and passes` (covered by `rules: the example passes`; assert `home_app_names config/home.example.env` prints nothing).
  - `home.env: an app without one of its settings`: one test looping over `BUDGET MODELS RPM TPM`, each time deleting that line and asserting `home_fails "missing APP_TEST_APP_<FIELD>"`.
  - `home.env: an app limit that is not a whole number`: `APP_TEST_APP_RPM=1.5`; `home_fails "APP_TEST_APP_RPM must be a whole number above zero"`.
  - `home.env: an app name that is not allowed`: `APP_KEYS=Test_App`; `home_fails "APP_KEYS: Test_App is not a valid app name (lowercase letters, digits and -)"`.
  - `home.env: an app named like a built-in client`: `APP_KEYS=opencode`; `home_fails "APP_KEYS: opencode is a built-in client"`.
  - `home.env: an app listing a name that is not a vmodel`: models `vmodel-simple-chat gpt-oss-120b@coreweave`; `home_fails "APP_TEST_APP_MODELS: gpt-oss-120b@coreweave is not a vmodel in the gateway config"`.
  - `home.env: production's keys above its budget`: `APP_TEST_APP_BUDGET=2`; `home_fails "team-production's key budgets add up to 7, above its budget 6"`.
  - `home.env: experiments' key above its budget`: `BUDGET_KEY_SYSTEM_TESTS=3`; `home_fails "team-experiments's key budgets add up to 3, above its budget 2"`.
  - `home.env: lines for an app not listed are ignored`: fixture with `APP_KEYS=` and the `APP_TEST_APP_*` lines left in (one with an invalid value); exit 0.

  The two sums above assume the example's budgets; if they differ, set the figures in the asserted messages from the example and keep the intent (one over, by the app's budget or the system tests' key).

- [ ] **Step 2: Run them to see them fail.** Run: `npx --yes bats@1.11.0 tests/checks.bats`. Expected: the new tests fail.

- [ ] **Step 3: Implement** the four functions in `scripts/lib.sh`, and in `check-prices.sh` pass the names of entries of kind `vmodel` to `home_env_failures`. The production sum is `BUDGET_KEY_OPEN_WEBUI + BUDGET_KEY_NODE_RED + BUDGET_KEY_OPENCODE` plus each listed app's budget; the experiments sum is `BUDGET_KEY_SYSTEM_TESTS`; each sum is checked only when its parts are valid numbers. Fill in `config/home.example.env` and the fixture.

- [ ] **Step 4: Run the tests.** Run: `npx --yes bats@1.11.0 tests/checks.bats` and `npx --yes bats@1.11.0 tests/ops-logic.bats`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add scripts/lib.sh scripts/check-prices.sh config/home.example.env tests/fixtures/home.apps.env tests/checks.bats
git commit -m "feat: a home's apps in home.env; the rules check enforces key budgets within their team"
```

### Task 2: App secrets are loaded, and required only where used

**Files:**
- Modify: `scripts/lib.sh` (`load_secrets_from_service`)
- Modify: `tests/helpers.bash` (`ensure_test_env` also writes `KEY_<APP>` for each app in `tests/fixtures/home.apps.env`)
- Modify: `.env.example` (a commented `# KEY_LES_CAUSEURS=` under a line saying an app listed in `config/home.env` needs `KEY_<APP>` here or in secrets-service)
- Test: `tests/rapidselector.bats`

**Interfaces:**
- Consumes: `home_app_names`, `app_secret_name` (Task 1).
- Produces: with `SECRETS_SOURCE=secrets-service` and `run-script`, `KEY_<APP>` exported for each app listed in `config/home.env` (or `$RAPIDSELECTOR_HOME_ENV`) when the field exists; nothing required. In env mode `.env` is read whole already.

- [ ] **Step 1: Write the failing tests** in `tests/rapidselector.bats`, following `secrets-service source: the management key is fetched for run-script only`:
  - `secrets-service source: an app's key is fetched for run-script`: blob with `KEY_TEST_APP`, `RAPIDSELECTOR_HOME_ENV` the fixture; a run-script printing whether `KEY_TEST_APP` is set says `set`.
  - `secrets-service source: a missing app key does not stop up`: blob without `KEY_TEST_APP`; `up` reaches the stand-in docker (exit 0).
  - `run-script runs without config files` stays green (no home.env, no app secrets).

- [ ] **Step 2: Run them to see them fail** (cloud sandbox, the fake secrets service needs Docker). Run: `tests/run.sh tests/rapidselector.bats`. Expected: the first new test fails.

- [ ] **Step 3: Implement.** In the `with-optional` branch of `load_secrets_from_service`, after the optional secrets: when the home file (`set_config_paths "$RAPIDSELECTOR_ROOT"`) exists, export each listed app's `app_secret_name` from the blob when present. Update `lib.sh`'s header comment on secrets.

- [ ] **Step 4: Run the tests.** Run: `tests/run.sh tests/rapidselector.bats`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add scripts/lib.sh tests/helpers.bash .env.example tests/rapidselector.bats
git commit -m "feat: an app's key is read from the secret store for run-script, and required only by setup-keys"
```

### Task 3: `setup-keys.sh` makes a key for each app

**Files:**
- Modify: `scripts/setup-keys.sh`
- Test: `tests/keys.bats` (a second `setup_file` path or a new file `tests/apps.bats` running the stack with `RAPIDSELECTOR_HOME_ENV="$REPO/tests/fixtures/home.apps.env"`; builder's choice)

**Interfaces:**
- Consumes: `home_app_names`, `app_secret_name`, `app_setting_name` (Task 1); the existing `ensure_key` and `$ALLOWED_ROUTES`.
- Produces: `key-<app>` in `team-production` with `max_budget` = the app's budget, `budget_duration` `30d`, `models` = its list, `rpm_limit`/`tpm_limit` = its limits, routes = `$ALLOWED_ROUTES` (the chat routes every key has); the summary lists app keys; a line `unknown key in team-production: <alias> (not in config/home.env; delete it in LiteLLM's admin UI if it is no longer used)` for any key in the team that is none of the built-in keys or listed apps.

- [ ] **Step 1: Write the failing tests:**
  - `setup-keys makes a key for each app`: `key_info "$(test_env KEY_TEST_APP)"` has `key_alias "key-test-app"`, `team_id "team-production"`, `max_budget 1`, `budget_duration "30d"`, `models ["vmodel-simple-chat","vmodel-simple-agent"]`, `rpm_limit 60`, `tpm_limit 100000`, and `allowed_routes` equal to `KEY_OPEN_WEBUI`'s.
  - `an app's key calls its vmodels and nothing else`: `gw_call` with `KEY_TEST_APP` on `vmodel-simple-chat` → 200; on `vmodel-coding` → 401 or 403.
  - `a missing app secret stops setup-keys before any change`: `run_setup_keys KEY_TEST_APP=` (empty); exit 3, output names `KEY_TEST_APP`; `all_state` unchanged.
  - `a second run updates the app's key, not a new one`: change `APP_TEST_APP_BUDGET` to 0.5 in a copy of the fixture, run again; same key hash, `max_budget 0.5`; the number of keys in `team-production` unchanged.
  - `an app taken out of the list is named, not deleted`: run with a copy of the fixture whose `APP_KEYS=` is empty (`home_app_names` reads the file alone, so an environment value does not count); exit 0; output has `unknown key in team-production: key-test-app`; the key still answers on `vmodel-simple-chat`.
  - `setup-keys prints a summary without key values` covers `key-test-app` and leaves out `KEY_TEST_APP`'s value.

- [ ] **Step 2: Run them to see them fail.** Run: `tests/run.sh tests/keys.bats` (or `tests/apps.bats`). Expected: the new tests fail.

- [ ] **Step 3: Implement.** For each name from `home_app_names "$HOME_ENV"`: `require_env` its secret before the first change (with the built-in secrets); read its settings; `ensure_key "key-$app" ...` with `$ALLOWED_ROUTES`. List unknown keys from `team-production`'s keys (read with `/team/info`; if it does not list keys, `/key/list?team_id=team-production`: check which in the test). Update the header comment (Secrets: plus `KEY_<APP>` for each app in `config/home.env`).

- [ ] **Step 4: Run the whole suite.** Run: `tests/run.sh`. Expected: `All <n> test files passed.`

- [ ] **Step 5: Commit.**

```bash
git add scripts/setup-keys.sh tests/
git commit -m "feat: setup-keys makes a key for each app a home lists in home.env"
```

### Task 4: Docs, a home's notes, and the owner's procedure

**Files:**
- Modify: `README.md`, `CLAUDE.md`, `.gitignore`, `config/README.md`, `scripts/README.md`, `docs/user-guide.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/roadmap.md`, `docs/onboarding.md` (only if it lists keys)
- Create: `config/notes.example.md`, `docs/test-procedures/home-app-keys.md`

**Interfaces:**
- Consumes: every name above.

- [ ] **Step 1: Docs.**
  - `README.md`: the key table gains "Your own apps (`key-<app>`, `KEY_<APP>`): listed in `config/home.env`"; secrets mention app keys.
  - `config/README.md`: the app list, its format and rules, with les-causeurs as the example; `notes.md` and its example.
  - `scripts/README.md`: `setup-keys.sh` (apps, unknown keys, exit 3 for an app's missing secret), `check-prices.sh` (key budgets within teams, an app's models must be vmodels).
  - `docs/user-guide.md`: a new section "Add a key for your own app" (When, the `home.env` lines, the secret by name, rules check, `setup-keys.sh`, a first call, Cost: nothing until the app calls); "Change a budget" lists app budgets and says the rules check now refuses key budgets above their team's.
  - `docs/requirements.md`, programmatic access: "is recorded in `decisions.md`" becomes "is recorded in the home's own notes (`config/notes.md`)"; a home's apps get their keys from `config/home.env`.
  - `docs/decisions.md`: three dated decisions (2026-12-05): app keys in `home.env` (why: one home's app must not be required in another; the built-in clients stay, as well-known apps used by many); key budgets enforced within their team; OpenRouter's workspace limit as a further hard layer, with a monthly reset, at or below the key's limit, in general terms, not yet tested in practice. (The decision model's drop is already recorded on `main`.)
  - `docs/roadmap.md` "Now": this work merged, the owner's procedure next.
  - `CLAUDE.md` (approved by the owner, 2026-12-05): in "Way of working", the bullet "Decisions are recorded in `docs/decisions.md`, with date and reason: only what is of use to any home. A home's own facts go to that home's own repository." becomes exactly: "Decisions are recorded in `docs/decisions.md`, with date and reason: only what is of use to any home. A home's own notes on its settings (why a budget or limit is what it is, its own test results, what an app of its own was promised) go in `config/notes.md`, which git ignores, like the rest of `config/`; `config/notes.example.md` shows what belongs there. Facts about the home's other services stay in that home's own repository." Also the repo structure line for `config/` mentions `notes.md`.
  - `config/notes.example.md` (new, in git): headings for a home's notes (budgets and limits, with date and reason; apps and what each was promised; results tested on the host), each with a one-line general example, les-causeurs as the app example. `.gitignore` gains `config/notes.md`. Every doc that says "your home's own notes" or "the home's own notes" points at `config/notes.md`. `docs/decisions.md` 2026-11-12's rule is updated by a new dated entry, not rewritten.

- [ ] **Step 2: The procedure** `docs/test-procedures/home-app-keys.md`, in the style of `switch-to-opencode.md` (cost, stop rule, secrets by name only, one step at a time, short command lines), general: les-causeurs is the example app with the commented example's settings, and the budgets are "your figures", with the rule they must meet (each team's keys within the team, the teams within the global budget):
  1. Merge, `git pull`.
  2. Make `KEY_LES_CAUSEURS` on the host and add it to `.env`, or to secrets-service (a write replaces the whole secret: read, merge, write back).
  3. Edit `config/home.env`: budgets that meet the rule, and the five `APP_LES_CAUSEURS_*` lines.
  4. `./rapidselector.sh run-script scripts/check-prices.sh --rules-only`: `rules ok`.
  5. `./rapidselector.sh run-script scripts/setup-keys.sh`: the summary with `key-les-causeurs`, the new budgets, no unknown key.
  6. One real call with `KEY_LES_CAUSEURS` on the cheapest vmodel in its list, through `./rapidselector.sh run-script bash -c '…'`, header on stdin, output through the `sed` redaction (`CLAUDE.md`, way of working): HTTP 200 and a cost above zero (a fraction of a cent). Then one call on a vmodel not in its list: refused, nothing spent.
  7. With the metrics integration: the key-budget alerts cover `key-les-causeurs`.
  8. Write the home's notes in `config/notes.md` (copy `config/notes.example.md` first): the figures and why, and what the app was promised (spec, "Conditions passed on to les-causeurs").
  - Results of use to any home go to `docs/decisions.md`, "Tested in practice".

- [ ] **Step 3: Check.** Run: `npx --yes bats@1.11.0 tests/checks.bats` and `grep -rn "les-causeurs\|les_causeurs\|LES_CAUSEURS" scripts/ tests/ config/*.example.*`. Expected: tests pass; les-causeurs appears only in `config/home.example.env`'s commented example, `config/notes.example.md` and `.env.example`'s comment. Also `grep -rn 'sandbox\|\.\./production\|systemone\|vmodel-decision' docs/test-procedures/home-app-keys.md docs/user-guide.md config/README.md config/notes.example.md`: nothing.

- [ ] **Step 4: Commit and open the pull request.**

```bash
git add -A README.md CLAUDE.md .gitignore config/README.md config/notes.example.md scripts/README.md docs/
git commit -m "docs: a home's own app keys and notes; procedure for the owner's host"
git push -u origin home-app-keys
```

Open the pull request with `gh pr create`, its body ending with the attribution line from the session. The work counts as not verified until the owner has run the procedure.
