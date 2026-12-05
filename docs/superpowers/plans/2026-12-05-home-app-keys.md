# A home's own app keys, and a decision model in the gateway: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A home declares its own apps in `config/home.env` and gets a key for each; an optional `vmodel-decision` is reached through LiteLLM's `/v1/systemone` under every allowlist rule; the rules check enforces key budgets within their team.

**Architecture:** Bash operator scripts (`scripts/lib.sh`, `setup-keys.sh`, `check-prices.sh`, `smoke-test.sh`) configure LiteLLM through its API; no service of our own. Level 1 bats tests run the real images against the fake upstream (`tests/fakes/upstream.py`). A free investigation (Task 1) gates everything else.

**Tech Stack:** bash, jq, awk, bats 1.11.0 (`npx --yes bats@1.11.0`), Docker Compose v2, LiteLLM v1.110.4, Python standard library (the fake).

**Spec:** `docs/superpowers/specs/2026-12-05-home-app-keys-design.md`

## Global Constraints

- Work on a branch `home-app-keys`; one commit per task; a pull request at the end. While it is open, files the branch changes are not edited on `main`.
- This repository is public: nothing specific to the owner's home (figures, hosts, the owner's own services' paths) goes into code, tests or docs; les-causeurs appears only as an example. The owner's figures live in the owner's private `production` repository.
- Docker suites (`tests/run.sh <file>`) run only in the cloud sandbox (claude.ai/code on the branch; start Docker with `dockerd > /tmp/dockerd.log 2>&1 &`), never on the owner's host. The no-Docker suites (`tests/checks.bats`, `tests/ops-logic.bats`, `tests/smoke-args.bats`) also run with `npx --yes bats@1.11.0 <file>` on a machine without Docker.
- No real model call and no real money anywhere in this plan; the one real call is a step in the owner's procedure.
- Every allowlist entry: `provider.order` and `only` naming one endpoint, `allow_fallbacks: false`, `zdr: true`, `data_collection: deny`, non-zero recorded spend.
- Names: app key `key-<app>`; app secret `KEY_<APP>` (upper case, `-` as `_`); settings `APP_<APP>_BUDGET`, `APP_<APP>_MODELS`, `APP_<APP>_RPM`, `APP_<APP>_TPM`; list `APP_KEYS` (space-separated, absent or empty = no apps). App names match `^[a-z][a-z0-9-]*$` and are not `open-webui`, `node-red`, `opencode`, `system-tests`, `system-scripts`.
- A decision entry is marked `mode: decisions` under `model_info`; jq test: `.model_info.mode == "decisions"`.
- Decision routes: `["/v1/systemone","/systemone"]`.
- Example decision entries: `vmodel-decision` (kind `vmodel`) and `clef-flash@deepinfra` (kind `experiment`), both `openrouter/cloudflare/clef-flash` at `deepinfra/fp8`, `input_cost_per_token: 0.000000019`, `output_cost_per_token: 0`, `reasoning: false`.
- `RAPIDSELECTOR_VMODELS` stays the five; `vmodel-decision` is optional.
- Style: match the existing scripts (header comment with Run, Secrets, Cost, Exit; `die`; key values to jq through the environment, never argv); docs in English, plain, dated where they record a fact.

## Review Focus

1. **An app removed from `APP_KEYS`:** its key keeps working until the owner deletes it, and `setup-keys.sh` names it as unknown. Test in Task 6.
2. **A listed app whose secret is missing:** `setup-keys.sh` exits 3 naming `KEY_<APP>` before changing anything; `up`, `status.sh` and the other scripts still run. Tests in Tasks 4 and 6.
3. **Leftover `APP_<X>_*` lines for an app not in `APP_KEYS`:** ignored, no rule failure. Test in Task 3.
4. **A second `setup-keys.sh` run after an app's models or budget changed:** the same key is updated, not a second one made. Test in Task 6.
5. **A home with no decision entry:** the rules check, `setup-keys.sh` and the smoke test work, and `key-system-tests` gets no decision route. Test in Task 5 (`tests/smoke-noprice.bats`'s config has no decision entry).

---

### Task 1: Find out how `/v1/systemone` behaves (the gate)

**Files:**
- Create: `tests/config.decisions.yaml` (a copy of `config/gateway.example.yaml` plus the two example decision entries from Global Constraints, placed after `vmodel-coding` and after `kimi-k3@deepinfra`, keeping `max_tokens: 8192` on both for now)
- Create: `tests/decisions.bats`
- Modify: `tests/fakes/upstream.py` (answer decision paths)
- Modify: `tests/helpers.bash` (`sys1_call`)
- Modify: `docs/provider-facts.md` (a dated "LiteLLM's decision route, level 1" section with what the tests found)

**Interfaces:**
- Produces: the findings that decide Task 2's `max_tokens` exemption and whether the work continues; the fake's decision response used by Tasks 5 and 6; in `tests/helpers.bash`, `sys1_call <key> <model> [extra json]`, setting `GW_STATUS` and `GW_COST` like `gw_call`, used by Tasks 5 and 6.

- [ ] **Step 1: Make the fake upstream answer decision calls.** In `Handler.do_POST`, before the `/chat/completions` check, a path matching `r"/(alpha/)?decisions$|/systemone$"` returns 200 with `{"id": gen_id, "model": model, "provider": "DeepInfra", "answers": {<each question name>: {"type": <its type>, "value": true, "probability": 0.9}}, "usage": usage}`, where `usage` is `{"input_tokens": mode["prompt_tokens"], "output_tokens": 0}` plus `"cost": mode["cost"]` when set. Requests are already recorded before this point. Check the response shape against https://docs.litellm.ai/docs/decisions and OpenRouter's https://openrouter.ai/docs/guides/features/decisions-schema; adjust field names if LiteLLM cannot parse it, and note that in the finding.

- [ ] **Step 2: Write `tests/decisions.bats`.** `setup_file` exports `RAPIDSELECTOR_GATEWAY_CONFIG="$REPO/tests/config.decisions.yaml"` and runs `stack_up`. `sys1_call <key> <model> [extra json]`, added to `tests/helpers.bash`, posts `{"model":<model>,"state":"Reply ok","questions":{"ok":{"type":"noul","instructions":"Is the text a greeting?"}}} + extra` to `$GATEWAY_URL/v1/systemone` and sets `GW_STATUS` and `GW_COST` like `gw_call`. Temporary keys for the key and budget tests are made with the master key through `/key/generate` (as `tests/drain-balance.sh` does), in `team-experiments`. Every test writes what it saw with `finding`. Tests:
  - `systemone reaches the upstream with the pinned provider`: master key, `vmodel-decision`; `GW_STATUS` 200; last upstream body has `.model == "cloudflare/clef-flash"` and `.provider == {"order":["deepinfra/fp8"],"only":["deepinfra/fp8"],"allow_fallbacks":false,"zdr":true,"data_collection":"deny"}`; finding records the upstream path and whether `max_tokens` is in the body.
  - `systemone strips routing fields the client sends`: extra `{"provider":{"order":["cloudflare"]},"models":["openai/gpt-4o"],"extra_body":{"provider":{"only":["cloudflare"]}}}`; the upstream body's `.provider` equals the pinned object above and has no `.models`.
  - `a key without the decision name is refused on systemone`: key with models `["vmodel-simple-chat"]` and routes chat plus decision routes; status 401 or 403; no new upstream request.
  - `a key without the route is refused on systemone`: key with models `["vmodel-decision"]` and only the chat routes; status 401 or 403; no new upstream request.
  - `a key may not name a model outside its list on systemone`: key with models `["vmodel-decision"]` and decision routes, model `gpt-oss-120b@coreweave`; status 401 or 403; no new upstream request.
  - `systemone records spend above zero`: `upstream_mode` with `cost: 0.01`; `GW_COST` above 0; finding records whether it equals `100 * 0.000000019` (configured price) or `0.01` (upstream cost).
  - `a key over its budget is refused on systemone`: follow `tests/budgets.bats` "key budget blocks" with a temporary key holding the decision routes; the call after the budget is spent is refused.
  - `vmodel-decision on chat completions fails cleanly`: `gw_call "$MASTER" vmodel-decision`; status 400 or above, no crash of the gateway (`/health/liveliness` still 200).

- [ ] **Step 3: Run it in the cloud sandbox.** Run: `tests/run.sh tests/decisions.bats`. Expected: every test passes, and `tests/.artifacts/findings.txt` holds the path, the `max_tokens` finding and the spend source.

- [ ] **Step 4: Gate.** If the gateway does not start with `mode: decisions` under `model_info`, or misreads it, mark decision entries `rapidselector_decision: true` instead and use that everywhere this plan says `mode: decisions` (note it in the finding); that needs no owner decision. If any of the first seven tests fails, stop here and report to the owner with the findings: no workaround, no fallback to a chat vmodel, without the owner's decision (spec, "To find out first"). If only the last fails because the call succeeds, report that too and wait.

- [ ] **Step 5: Record and commit.** Add the findings to `docs/provider-facts.md` (dated 2026-12-05 or the run's date, source "level 1"). Then:

```bash
git add tests/config.decisions.yaml tests/decisions.bats tests/fakes/upstream.py tests/helpers.bash docs/provider-facts.md
git commit -m "test: how LiteLLM's /v1/systemone treats the pin, keys and spend"
```

### Task 2: The rules check accepts decision entries

**Files:**
- Modify: `scripts/check-prices.sh` (parser field `mode`; rules and online check)
- Test: `tests/checks.bats`

**Interfaces:**
- Consumes: `tests/config.decisions.yaml` (Task 1); Task 1's `max_tokens` finding.
- Produces: `check-prices.sh` passing a config with decision entries; later tasks rely on it through `restart gateway` and `setup-keys.sh`.

- [ ] **Step 1: Write the failing tests** in `tests/checks.bats`, each against `tests/config.decisions.yaml`. `setup`'s endpoint list is built from the example; move its awk and jq into a helper `zdr_list_for <config> <out file>`, used by `setup` and by these tests to build a list from `tests/config.decisions.yaml`:
  - `rules: a decision entry may have an output price of zero`: `check-prices.sh --rules-only tests/config.decisions.yaml` exits 0 with `rules ok: 9 entries`.
  - `rules: an output price of zero without mode decisions still fails`: the decisions config with `mode: decisions` removed from `vmodel-decision`; output has `FAIL vmodel-decision: output_cost_per_token must be above zero`.
  - `rules: a decision entry still needs an input price above zero`: input set to 0; `FAIL vmodel-decision: input_cost_per_token must be above zero`.
  - `check-prices: a decision entry matches a live output price of zero`: online check against a list where clef-flash's `completion` is `"0"`; exit 0, `ok vmodel-decision (deepinfra/fp8)`.
  - `check-prices: a decision entry fails when the live output price is not zero`: completion `"0.0000001"`; `FAIL vmodel-decision (deepinfra/fp8): price is now`.
  - Only if Task 1 found `max_tokens` forwarded: `rules: a decision entry needs no max_tokens` (decision config without `max_tokens` on both entries passes; a chat entry without it still fails as in `rules: no max_tokens`), and remove `max_tokens` from the two entries in `tests/config.decisions.yaml`.

- [ ] **Step 2: Run them to see them fail.** Run: `npx --yes bats@1.11.0 tests/checks.bats`. Expected: the new tests fail (output price zero refused).

- [ ] **Step 3: Implement.** In `check-prices.sh`, the awk parser reads `mode` directly under `model_info` as a 13th field (absent: `-`); `rule_failures` takes it and, when it is `decisions`, accepts `output_cost_per_token` equal to 0 (still a number, still read) and, per Task 1, skips the `max_tokens` requirement. The online check is unchanged: it already compares the configured output price with the live `completion`. Update the header comment's rule list.

- [ ] **Step 4: Run the tests.** Run: `npx --yes bats@1.11.0 tests/checks.bats`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add scripts/check-prices.sh tests/checks.bats tests/config.decisions.yaml
git commit -m "feat: the rules check accepts decision entries, whose output is free"
```

### Task 3: Apps in `home.env`, and key budgets within their team

**Files:**
- Modify: `scripts/lib.sh` (app helpers; `home_env_failures`)
- Modify: `scripts/check-prices.sh` (pass the config's vmodel names to `home_env_failures`)
- Modify: `config/home.example.env` (`APP_KEYS=` with a commented les-causeurs example: the five `APP_LES_CAUSEURS_*` lines from the spec, with budget 1)
- Create: `tests/fixtures/home.apps.env` (the example plus `APP_KEYS=test-app`, `APP_TEST_APP_BUDGET=1`, `APP_TEST_APP_MODELS=vmodel-simple-chat vmodel-decision`, `APP_TEST_APP_RPM=60`, `APP_TEST_APP_TPM=100000`)
- Test: `tests/checks.bats`

**Interfaces:**
- Produces, in `scripts/lib.sh`:
  - `home_app_names <file>`: prints each name in the file's `APP_KEYS`, one per line (file alone, like `home_env_value`); nothing when absent or empty.
  - `app_secret_name <app>`: prints `KEY_<APP>`.
  - `app_setting_name <app> <FIELD>`: prints `APP_<APP>_<FIELD>` (`FIELD` one of `BUDGET MODELS RPM TPM`).
  - `home_env_failures <file> <global or -> [vmodel name...]`: as today, plus app rules and the two team sums; app models are checked against the given vmodel names, only when names are given.

- [ ] **Step 1: Write the failing tests** in `tests/checks.bats`, using `tests/fixtures/home.apps.env` with `tests/config.decisions.yaml` as the gateway config, and the existing `broken_home`/`home_fails` helpers (pointed at the fixture):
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

- [ ] **Step 2: Run them to see them fail.** Run: `npx --yes bats@1.11.0 tests/checks.bats`. Expected: the new tests fail.

- [ ] **Step 3: Implement** the four functions in `scripts/lib.sh`, and in `check-prices.sh` pass the names of entries of kind `vmodel` to `home_env_failures`. The production sum is `BUDGET_KEY_OPEN_WEBUI + BUDGET_KEY_NODE_RED + BUDGET_KEY_OPENCODE` plus each listed app's budget; the experiments sum is `BUDGET_KEY_SYSTEM_TESTS`; each sum is checked only when its parts are valid numbers. Fill in `config/home.example.env` and the fixture.

- [ ] **Step 4: Run the tests.** Run: `npx --yes bats@1.11.0 tests/checks.bats` and `npx --yes bats@1.11.0 tests/ops-logic.bats`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add scripts/lib.sh scripts/check-prices.sh config/home.example.env tests/fixtures/home.apps.env tests/checks.bats
git commit -m "feat: a home's apps in home.env; the rules check enforces key budgets within their team"
```

### Task 4: App secrets are loaded, and required only where used

**Files:**
- Modify: `scripts/lib.sh` (`load_secrets_from_service`)
- Modify: `tests/helpers.bash` (`ensure_test_env` also writes `KEY_<APP>` for each app in `tests/fixtures/home.apps.env`)
- Modify: `.env.example` (a commented `# KEY_LES_CAUSEURS=` under a line saying an app listed in `config/home.env` needs `KEY_<APP>` here or in secrets-service)
- Test: `tests/rapidselector.bats`

**Interfaces:**
- Consumes: `home_app_names`, `app_secret_name` (Task 3).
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

### Task 5: Decision entries in the example; the smoke test calls them on `/v1/systemone`

**Files:**
- Modify: `config/gateway.example.yaml` (the two decision entries, with a comment: optional, for apps with a decision model; output is free; Clef Flash is the example, Jev the alternative)
- Delete: `tests/config.decisions.yaml`; `tests/decisions.bats` and `tests/checks.bats` use the example instead
- Modify: `scripts/setup-keys.sh` (`key-system-tests` gets the decision routes when the config has a decision entry)
- Modify: `scripts/smoke-test.sh` (decision entries on `/v1/systemone`)
- Modify: `tests/gateway.bats` (`ENTRIES` gains a route column and the two entries; the chat loops skip decision entries), `tests/smoke.bats`, `tests/keys.bats`
- Test: `tests/smoke.bats`, `tests/gateway.bats`, `tests/keys.bats`, `tests/smoke-noprice.bats`, `tests/decisions.bats`, `tests/checks.bats`

**Interfaces:**
- Consumes: Task 1's fake response; Task 2's rules.
- Produces: in `setup-keys.sh`, `DECISION_ROUTES='["/v1/systemone","/systemone"]'` and `HAS_DECISION` (`true` when `/model/info` has an entry with `.model_info.mode == "decisions"`), and `ensure_key` with an 8th argument, the routes JSON (`$ALLOWED_ROUTES` or `$ALLOWED_ROUTES` plus `$DECISION_ROUTES`). Task 6 uses both.

- [ ] **Step 1: Write the failing tests:**
  - `tests/smoke.bats` `passes against a healthy stack and reports both refusals` keeps its loop over `config_vmodels`, which now includes `vmodel-decision`: its line must show 200 and a cost above zero.
  - `tests/smoke.bats` `decision entries are called on systemone`: after `run_smoke_test --all`, the upstream requests for `cloudflare/clef-flash` all went to the decision path found in Task 1, none to `/chat/completions`.
  - `tests/keys.bats` `the system tests' key gets the decision routes`: `allowed_routes` of `KEY_SYSTEM_TESTS` equals the chat routes plus `["/v1/systemone","/systemone"]`; `KEY_OPEN_WEBUI`'s stays the four chat routes.
  - `tests/smoke-noprice.bats` `the system tests' key has no decision route without a decision entry`: after its `run_setup_keys`, `KEY_SYSTEM_TESTS`'s routes are the four chat routes.
  - `tests/gateway.bats`: `ENTRIES` gains a ninth column, the route (`chat` for the seven existing rows, `decision` for the two new ones); `every name answers` and `every name records cost above zero without upstream cost` skip `decision` rows, which `tests/decisions.bats` covers; `model info lists every name with its kind and reasoning flag` covers all nine.

- [ ] **Step 2: Run them to see them fail.** Run: `tests/run.sh tests/smoke.bats tests/keys.bats tests/smoke-noprice.bats tests/gateway.bats`. Expected: the new and changed tests fail.

- [ ] **Step 3: Implement.** Move the entries into the example config; in `smoke-test.sh`, an entry with `.model_info.mode == "decisions"` is posted to `/v1/systemone` with the decision body from Task 1's `sys1_call` (same cost check); `setup-keys.sh` as in Interfaces. Point every test that used `tests/config.decisions.yaml` (`tests/decisions.bats`, Tasks 2 and 3 in `tests/checks.bats`) at the example, and delete it. Update the header comments of both scripts.

- [ ] **Step 4: Run the whole suite** in the cloud sandbox. Run: `tests/run.sh`. Expected: `All <n> test files passed.`

- [ ] **Step 5: Commit.**

```bash
git add -A config/gateway.example.yaml scripts/setup-keys.sh scripts/smoke-test.sh tests/
git commit -m "feat: vmodel-decision in the example; the smoke test calls decision entries on /v1/systemone"
```

### Task 6: `setup-keys.sh` makes a key for each app

**Files:**
- Modify: `scripts/setup-keys.sh`
- Test: `tests/keys.bats` (a second `setup_file` path or a new file `tests/apps.bats` running the stack with `RAPIDSELECTOR_HOME_ENV="$REPO/tests/fixtures/home.apps.env"`; builder's choice)

**Interfaces:**
- Consumes: `home_app_names`, `app_secret_name`, `app_setting_name` (Task 3); `DECISION_ROUTES`, `HAS_DECISION`, `ensure_key` with routes (Task 5).
- Produces: `key-<app>` in `team-production` with `max_budget` = the app's budget, `budget_duration` `30d`, `models` = its list, `rpm_limit`/`tpm_limit` = its limits, routes = chat routes, plus decision routes when its list holds a decision entry; the summary lists app keys; a line `unknown key in team-production: <alias> (not in config/home.env; delete it in LiteLLM's admin UI if it is no longer used)` for any key in the team that is none of the built-in keys or listed apps.

- [ ] **Step 1: Write the failing tests:**
  - `setup-keys makes a key for each app`: `key_info "$(test_env KEY_TEST_APP)"` has `key_alias "key-test-app"`, `team_id "team-production"`, `max_budget 1`, `budget_duration "30d"`, `models ["vmodel-simple-chat","vmodel-decision"]`, `rpm_limit 60`, `tpm_limit 100000`, and `allowed_routes` the chat routes plus the decision routes.
  - `an app's key calls its vmodels and nothing else`: `gw_call` with `KEY_TEST_APP` on `vmodel-simple-chat` → 200; on `vmodel-coding` → 401 or 403; `sys1_call` on `vmodel-decision` → 200.
  - `an app without a decision vmodel gets no decision route`: fixture variant with models `vmodel-simple-chat`; routes are the four chat routes.
  - `a missing app secret stops setup-keys before any change`: `run_setup_keys KEY_TEST_APP=` (empty); exit 3, output names `KEY_TEST_APP`; `all_state` unchanged.
  - `a second run updates the app's key, not a new one`: change `APP_TEST_APP_BUDGET` to 0.5 in a copy of the fixture, run again; same key hash, `max_budget 0.5`; the number of keys in `team-production` unchanged.
  - `an app taken out of the list is named, not deleted`: run with a copy of the fixture whose `APP_KEYS=` is empty (`home_app_names` reads the file alone, so an environment value does not count); exit 0; output has `unknown key in team-production: key-test-app`; the key still answers on `vmodel-simple-chat`.
  - `setup-keys prints a summary without key values` covers `key-test-app` and leaves out `KEY_TEST_APP`'s value.

- [ ] **Step 2: Run them to see them fail.** Run: `tests/run.sh tests/keys.bats` (or `tests/apps.bats`). Expected: the new tests fail.

- [ ] **Step 3: Implement.** For each name from `home_app_names "$HOME_ENV"`: `require_env` its secret before the first change (with the built-in secrets); read its settings; routes as above (decision routes when `jq` finds a listed name with `.model_info.mode == "decisions"` in `/model/info`); `ensure_key "key-$app" ...`. List unknown keys from `team-production`'s keys (read with `/team/info`; if it does not list keys, `/key/list?team_id=team-production`: check which in the test). Update the header comment (Secrets: plus `KEY_<APP>` for each app in `config/home.env`).

- [ ] **Step 4: Run the whole suite.** Run: `tests/run.sh`. Expected: `All <n> test files passed.`

- [ ] **Step 5: Commit.**

```bash
git add scripts/setup-keys.sh tests/
git commit -m "feat: setup-keys makes a key for each app a home lists in home.env"
```

### Task 7: Docs and the owner's procedure

**Files:**
- Modify: `README.md`, `config/README.md`, `scripts/README.md`, `docs/user-guide.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/provider-facts.md`, `docs/roadmap.md`, `docs/onboarding.md` (only if it lists keys)
- Create: `docs/test-procedures/home-app-keys.md`

**Interfaces:**
- Consumes: every name above; Task 1's findings.

- [ ] **Step 1: Docs.**
  - `README.md`: the key table gains "Your own apps (`key-<app>`, `KEY_<APP>`): listed in `config/home.env`"; secrets mention app keys.
  - `config/README.md`: the app list, its format and rules, with les-causeurs as the example; decision entries are optional.
  - `scripts/README.md`: `setup-keys.sh` (apps, unknown keys, exit 3 for an app's missing secret), `check-prices.sh` (decision entries, key budgets within teams), `smoke-test.sh` (decision entries on `/v1/systemone`).
  - `docs/user-guide.md`: a new section "Add a key for your own app" (When, the `home.env` lines, the secret by name, rules check, `setup-keys.sh`, a first call, Cost: nothing until the app calls; a decision model through `/v1/systemone`); "Change a budget" lists app budgets and says the rules check now refuses key budgets above their team's.
  - `docs/requirements.md`, programmatic access: "is recorded in `decisions.md`" becomes "is recorded in the home's own notes"; a home's apps get their keys from `config/home.env`.
  - `docs/decisions.md`: four dated decisions (2026-12-05): app keys in `home.env` (why: one home's app must not be required in another; the built-in clients stay, as well-known apps used by many); decision models through `/v1/systemone`, optional `vmodel-decision`, Clef Flash as the example (why, the dropped routes); key budgets enforced within their team; OpenRouter's workspace limit as a further hard layer, with a monthly reset, at or below the key's limit, in general terms; not yet tested in practice.
  - `docs/provider-facts.md`: LiteLLM's decision routes (`/v1/systemone` OpenRouter's shape, `/v1/decisions` the OpenAI Decisions shape, since v1.104.2, pass-through records $0), the decision models with zero data retention seen 2026-12-05 (the table from the spec, with DeepInfra's `discount` of 0.5 noted), sources linked.
  - `docs/roadmap.md` "Now": this work merged, the owner's procedure next.
  - `CLAUDE.md` (approved by the owner, 2026-12-05): in "Way of working", the bullet "Decisions are recorded in `docs/decisions.md`, with date and reason: only what is of use to any home. A home's own facts go to that home's own repository." becomes exactly: "Decisions are recorded in `docs/decisions.md`, with date and reason: only what is of use to any home. A home's own notes on its settings (why a budget or limit is what it is, its own test results, what an app of its own was promised) go in `config/notes.md`, which git ignores, like the rest of `config/`; `config/notes.example.md` shows what belongs there. Facts about the home's other services stay in that home's own repository." Also the repo structure line for `config/` mentions `notes.md`.
  - `config/notes.example.md` (new, in git): headings for a home's notes (budgets and limits, with date and reason; apps and what each was promised; results tested on the host), each with a one-line general example, les-causeurs as the app example. `.gitignore` gains `config/notes.md`. `config/README.md` lists the file. Every doc that says "your home's own notes" or "the home's own notes" points at `config/notes.md`. `docs/decisions.md` 2026-11-12's rule is updated by a new dated entry, not rewritten.

- [ ] **Step 2: The procedure** `docs/test-procedures/home-app-keys.md`, in the style of `switch-to-opencode.md` (cost, stop rule, secrets by name only, one step at a time, short command lines), general: les-causeurs is the example app with the commented example's settings, and the budgets are "your figures", with the rule they must meet (each team's keys within the team, the teams within the global budget):
  1. Merge, `git pull`.
  2. Make `KEY_LES_CAUSEURS` on the host and add it to `.env`, or to secrets-service (a write replaces the whole secret: read, merge, write back).
  3. Edit `config/home.env`: budgets that meet the rule, and the five `APP_LES_CAUSEURS_*` lines.
  4. Copy the two decision entries from `config/gateway.example.yaml` into `config/gateway.yaml`.
  5. `./rapidselector.sh run-script scripts/check-prices.sh` (rules and live prices): `rules ok`, `ok vmodel-decision (deepinfra/fp8)`.
  6. `./rapidselector.sh restart gateway`, wait for `healthy`.
  7. `./rapidselector.sh run-script scripts/setup-keys.sh`: the summary with `key-les-causeurs`, the new budgets, no unknown key.
  8. `./rapidselector.sh run-script scripts/smoke-test.sh`: every vmodel 200 with a cost above zero, `vmodel-decision` included (cost: under $0.01).
  9. One real call on `/v1/systemone` with `KEY_LES_CAUSEURS` on `vmodel-decision` through `./rapidselector.sh run-script bash -c '…'`, header on stdin, output through the `sed` redaction (`CLAUDE.md`, way of working): HTTP 200, answers, a cost above zero (a fraction of a cent).
  10. Next day: `reconcile.sh --days 1`: a `cloudflare/clef-flash` line, nothing flagged (a flag at half the price would mean DeepInfra's discount applies: fix the price, recheck).
  11. With the metrics integration: the key-budget alerts cover `key-les-causeurs`.
  - **Branch, if step 8 or 9 fails at OpenRouter for Clef Flash, or les-causeurs later finds it judges worse:** add TypeSafe to the account's allowed providers and to `ALLOWED_HOSTS`, point `vmodel-decision` at `openrouter/typesafe/jev-1.14` at `typesafe/zdr` with its prices (`input_cost_per_token: 0.000000042`, output 0; check them first), and run steps 5 to 10 again.
  - Results go to `docs/decisions.md`, "Tested in practice" (what is of use to any home) and the home's own notes (for the owner, the private `production` repository): the home's figures, and the conditions for les-causeurs (spec, "Conditions passed on to les-causeurs").

- [ ] **Step 3: Check.** Run: `npx --yes bats@1.11.0 tests/checks.bats` (the docs name no setting the rules do not know) and `grep -rn "les-causeurs\|les_causeurs\|LES_CAUSEURS" scripts/ tests/ config/*.example.*`. Expected: tests pass; les-causeurs appears only in `config/home.example.env`'s commented example and `.env.example`'s comment. Also `grep -rn '\$31\|sandbox\|\.\./production' docs/test-procedures/home-app-keys.md docs/user-guide.md config/README.md`: nothing of the owner's home.

- [ ] **Step 4: Commit and open the pull request.**

```bash
git add -A README.md CLAUDE.md .gitignore config/README.md config/notes.example.md scripts/README.md docs/
git commit -m "docs: a home's own app keys and decision models; procedure for the owner's host"
git push -u origin home-app-keys
```

Open the pull request with `gh pr create`, its body ending with the attribution line from the session. The work counts as not verified until the owner has run the procedure.
