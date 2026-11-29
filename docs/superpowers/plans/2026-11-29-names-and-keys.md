# vmodels, keys and teams: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace roles, keys and teams with five vmodels, five per-client keys and the teams `team-production` and `team-experiments`, everywhere in the repository, plus a one-off script and a test procedure for the switch on the host.

**Architecture:** No new services. The names live in three places: `config/gateway.example.yaml` (vmodels, kind `vmodel`), `scripts/lib.sh` (secret names, home settings, the five vmodel names as a contract) and `scripts/setup-keys.sh` (teams, keys and each key's vmodels). Everything else reads them. The rules check (`scripts/check-prices.sh --rules-only`) gains one rule: all five vmodels exist.

**Tech Stack:** bash, jq, awk, bats 1.11.0 (via `npx`), Docker Compose, LiteLLM `v1.106.6`, Open WebUI `v0.13.3-slim`.

**Spec:** `docs/superpowers/specs/2026-11-29-names-and-keys-design.md`. Read it first: it carries the reasons and the exact figures.

**Amended 2026-11-29 (owner), after Task 5:** Open WebUI cannot hide its title model from the picker, so titles use `vmodel-simple-chat`, `key-open-webui` may call only `vmodel-simple-chat` and `vmodel-advanced-chat`, and the rule is "a client's background calls use the cheapest model its key may call" (`CLAUDE.md` principle 1, reworded). Where a later task says `vmodel-simple-agent` must stay the cheapest, read this rule instead. Tasks 1, 2 and 5 were corrected in a fix commit.

## Global Constraints

- vmodel names, exactly: `vmodel-simple-chat`, `vmodel-advanced-chat`, `vmodel-simple-agent`, `vmodel-advanced-agent`, `vmodel-coding`. Kind: `rapidselector_kind: vmodel` (replaces `role`). Experiment names keep `rapidselector_kind: experiment`.
- Key aliases and secrets, exactly: `key-open-webui`/`KEY_OPEN_WEBUI`, `key-node-red`/`KEY_NODE_RED`, `key-thinkrail`/`KEY_THINKRAIL`, `key-system-tests`/`KEY_SYSTEM_TESTS`, `key-system-scripts`/`KEY_SYSTEM_SCRIPTS`. The old `KEY_CHAT`, `KEY_SMOKE_TEST`, `KEY_SCRIPTS` go.
- Team ids and aliases, exactly: `team-production`, `team-experiments`.
- Home settings, exactly: `BUDGET_TEAM_PRODUCTION`, `BUDGET_TEAM_EXPERIMENTS`, `BUDGET_KEY_OPEN_WEBUI`, `BUDGET_KEY_NODE_RED`, `BUDGET_KEY_THINKRAIL`, `BUDGET_KEY_SYSTEM_TESTS`, `NODE_RED_RPM`, `NODE_RED_TPM`, `THINKRAIL_RPM`, `THINKRAIL_TPM`, `ALLOWED_HOSTS`.
- Example figures (`config/home.example.env`, global budget 10): production 6, experiments 2, Open WebUI 2, Node-RED 1, ThinkRail 2, system tests 1; `NODE_RED_RPM=30`, `NODE_RED_TPM=100000`, `THINKRAIL_RPM=30`, `THINKRAIL_TPM=300000`.
- The word "role" (meaning a model name) leaves the repository's current text. Old dated entries in `docs/provider-facts.md` and `docs/decisions.md` are not rewritten.
- Everything in English. Match the existing style of each file: short comments that say why, `die <code> "<message>"` for errors, exit codes as documented in each script's header.
- Level 1 tests need Docker. They run in the cloud sandbox (`tests/run.sh [files]`), never on the owner's host. Files without a stack (`tests/checks.bats`, `tests/ops-logic.bats`, `tests/copy-config.bats`) can run with `npx --yes bats@1.11.0 <file>` anywhere.
- Work on the branch `vmodels-and-keys`. Commit after each task. Do not merge: the owner merges on the switch day (spec, "When it reaches main").
- No call costs real money: the tests use the fake upstream.

## Review Focus

1. **A home config written before this change** (kind `role`, no vmodels): the rules check must name each missing vmodel, and `restart gateway` and `setup-keys.sh` must refuse before changing anything. Test in Task 1.
2. **`remove-old-names.sh` run twice, or on a gateway where some old names are already gone:** it must succeed and delete nothing new. Test in Task 6.
3. **`remove-old-names.sh` answered with anything but `yes`:** nothing is deleted. Test in Task 6.
4. **A key value printed by any script's output** (setup-keys summary, remove-old-names listing): never. Tests in Tasks 2 and 6.
5. **Open WebUI's title call (amended):** the title must reach the upstream as `openai/gpt-oss-120b` (`vmodel-simple-chat`) while the chat is on `vmodel-advanced-chat`. Test in Task 5.

---

### Task 0: Branch and spec

**Files:**
- Commit: `docs/superpowers/specs/2026-11-29-names-and-keys-design.md`, `docs/superpowers/plans/2026-11-29-names-and-keys.md`

- [ ] **Step 1:** `git switch -c vmodels-and-keys` from an up-to-date `main`.
- [ ] **Step 2: Commit**

```bash
git add docs/superpowers/specs/2026-11-29-names-and-keys-design.md docs/superpowers/plans/2026-11-29-names-and-keys.md
git commit -m "docs: spec and plan for vmodels, per-client keys and renamed teams"
```

### Task 1: Names in the config examples, lib.sh and the rules check

**Files:**
- Modify: `config/gateway.example.yaml`, `config/home.example.env`, `.env.example`, `scripts/lib.sh` (secret list, home settings, `home_env_failures`), `scripts/check-prices.sh` (header comment and the new rule)
- Test: `tests/checks.bats`, `tests/helpers.bash`

**Interfaces:**
- Produces in `scripts/lib.sh`:
  - `RAPIDSELECTOR_VMODELS=(vmodel-simple-chat vmodel-advanced-chat vmodel-simple-agent vmodel-advanced-agent vmodel-coding)`, the contract every home's config must meet;
  - `RAPIDSELECTOR_SECRETS` with the five new `KEY_*` in place of the four old;
  - `RAPIDSELECTOR_HOME_SETTINGS` as in Global Constraints.
- Produces in `tests/helpers.bash`: `config_vmodels`, which replaces `config_roles` (same awk, matching `rapidselector_kind: vmodel`). Every later task uses it.
- Produces in `config/gateway.example.yaml`: the five vmodels, each a copy of the owner's entry it is based on (spec, "vmodels": prices, host, `max_tokens`, `reasoning`, `extra_body.provider` exactly as in the matching `model@host` entry of `config/gateway.yaml`), then the experiment names `gpt-oss-120b@coreweave` and `qwen3.8-2.4t-a95b@siliconflow` as today. `max_budget: 10` stays. The header comment states the rule "vmodel-simple-agent must stay the cheapest entry: Open WebUI's titles use it" in place of the `chat-tasks` rule, and that all five vmodels must exist in every home.

- [ ] **Step 1: Write the failing tests in `tests/checks.bats`**

Update the existing home.env tests to the new names, keeping their asserts' shape:
- "a quoted budget": `BUDGET_TEAM_PRODUCTION="2"` → `home_fails "BUDGET_TEAM_PRODUCTION must be a number above zero"`.
- "team budgets above the global budget": `BUDGET_TEAM_EXPERIMENTS=4.5` → `home_fails "team budgets add up to 10.5, above the global budget 10"`.
- "a setting written twice": unchanged apart from the name.

Add:

```bash
@test "home.env: a ThinkRail limit that is not a whole number" {
  broken_home 's/^THINKRAIL_TPM=.*/THINKRAIL_TPM=3e5/'
  home_fails "THINKRAIL_TPM must be a whole number above zero"
}

@test "home.env: an old name left behind is not enough" {
  broken_home 's/^BUDGET_TEAM_PRODUCTION=/BUDGET_TEAM_PERMANENT=/'
  home_fails "missing BUDGET_TEAM_PRODUCTION"
}

@test "rules: every vmodel must exist" {
  # Drop the whole vmodel-coding entry (from its model_name line to the next entry).
  awk '/^  - model_name:/ { skip = ($3 == "vmodel-coding") } !skip' "$RAPIDSELECTOR_GATEWAY_CONFIG" > "$BATS_TEST_TMPDIR/config.yaml"
  run "$REPO/scripts/check-prices.sh" --rules-only "$BATS_TEST_TMPDIR/config.yaml"
  echo "$output"
  [ "$status" -eq 1 ]
  grep -qx "FAIL vmodels: missing vmodel-coding" <<<"$output"
}

@test "rules: a config from before vmodels names each missing one" {
  sed -e 's/rapidselector_kind: vmodel$/rapidselector_kind: role/' "$RAPIDSELECTOR_GATEWAY_CONFIG" > "$BATS_TEST_TMPDIR/config.yaml"
  run "$REPO/scripts/check-prices.sh" --rules-only "$BATS_TEST_TMPDIR/config.yaml"
  echo "$output"
  [ "$status" -eq 1 ]
  [ "$(grep -c '^FAIL vmodels: missing ' <<<"$output")" = "5" ]
}
```

"rules: the example passes" stays and must keep passing.

- [ ] **Step 2: Run to see them fail**

Run: `npx --yes bats@1.11.0 tests/checks.bats`
Expected: the new and renamed tests FAIL (old names still in `lib.sh` and the examples).

- [ ] **Step 3: Implement**

- `config/home.example.env`, `.env.example`, `config/gateway.example.yaml` as in Interfaces and Global Constraints. In `.env.example`, one line per new `KEY_*` with a comment naming its client, in the place of the old ones.
- `scripts/lib.sh`: the three arrays; `home_env_failures` reads `BUDGET_TEAM_PRODUCTION` instead of `BUDGET_TEAM_PERMANENT`, and its whole-number case covers `NODE_RED_RPM | NODE_RED_TPM | THINKRAIL_RPM | THINKRAIL_TPM`.
- `scripts/check-prices.sh`, rules part: for each name in `RAPIDSELECTOR_VMODELS` with no entry of that `model_name` and `rapidselector_kind: vmodel`, print `FAIL vmodels: missing <name>` and fail. The existing awk reads fields per entry; add `rapidselector_kind` to what it reads, or read the kinds with a second small awk. Update the header comment's list of rules.
- `tests/helpers.bash`: `config_roles` → `config_vmodels`.

- [ ] **Step 4: Run to see them pass**

Run: `npx --yes bats@1.11.0 tests/checks.bats`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add config/gateway.example.yaml config/home.example.env .env.example scripts/lib.sh scripts/check-prices.sh tests/checks.bats tests/helpers.bash
git commit -m "feat: vmodels and the new key and budget names in the examples and the rules check"
```

### Task 2: setup-keys.sh creates the new teams and keys

**Files:**
- Modify: `scripts/setup-keys.sh`
- Test: `tests/keys.bats`

**Interfaces:**
- Consumes: Task 1's arrays and settings, `config_vmodels`.
- Produces: in LiteLLM, the teams `team-production` (models: every name of kind `vmodel`) and `team-experiments` (every name); the keys and their models, budgets and limits as in the spec's "Keys and teams" table; the user `key-system-scripts` (role `proxy_admin_viewer`, routes `SCRIPTS_ROUTES` unchanged) owning the key `key-system-scripts`. Later tasks call the gateway with `KEY_SYSTEM_TESTS`, `KEY_OPEN_WEBUI` and `KEY_SYSTEM_SCRIPTS`.

- [ ] **Step 1: Update and add tests in `tests/keys.bats`**

Rename throughout: `KEY_CHAT` → `KEY_OPEN_WEBUI`, `KEY_SMOKE_TEST` → `KEY_SYSTEM_TESTS`, `KEY_SCRIPTS` → `KEY_SYSTEM_SCRIPTS`, `permanent` → `team-production`, `experiments` → `team-experiments`, `chat-tasks` → `vmodel-simple-agent`, `config_roles` → `config_vmodels`, `all_state` covers all four model-calling keys. "node-red key may use roles only" becomes "node-red key may use its two vmodels only": `vmodel-advanced-agent` → 200, `vmodel-simple-chat` → 4xx with no upstream request. "scripts key exists with only its routes" expects alias and `user_id` `key-system-scripts`.

Add:

```bash
@test "each production key gets exactly its vmodels" {
  [ "$(key_state "$(test_env KEY_OPEN_WEBUI)" | jq -c '.models | sort')" = '["vmodel-advanced-chat","vmodel-simple-agent","vmodel-simple-chat"]' ]
  [ "$(key_state "$(test_env KEY_NODE_RED)" | jq -c '.models | sort')" = '["vmodel-advanced-agent","vmodel-simple-agent"]' ]
  [ "$(key_state "$(test_env KEY_THINKRAIL)" | jq -c '.models')" = '["vmodel-coding"]' ]
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_THINKRAIL; do
    [ "$(key_state "$(test_env "$k")" | jq -r '.team_id')" = "team-production" ]
  done
  [ "$(key_state "$(test_env KEY_SYSTEM_TESTS)" | jq -r '.team_id')" = "team-experiments" ]
  [ "$(key_state "$(test_env KEY_SYSTEM_TESTS)" | jq '.models | length')" = "$(config_count)" ]
}

@test "thinkrail key has its budget and limits from home.env" {
  [ "$(key_state "$(test_env KEY_THINKRAIL)" | jq --argjson b "$(home_value BUDGET_KEY_THINKRAIL)" \
    --argjson r "$(home_value THINKRAIL_RPM)" --argjson t "$(home_value THINKRAIL_TPM)" \
    '.max_budget == $b and .rpm_limit == $r and .tpm_limit == $t and .budget_duration == "30d"')" = "true" ]
  [ "$(key_state "$(test_env KEY_OPEN_WEBUI)" | jq --argjson b "$(home_value BUDGET_KEY_OPEN_WEBUI)" '.max_budget == $b and .rpm_limit == null')" = "true" ]
}
```

The summary test checks for `key-open-webui`, `key-thinkrail`, `team-production` and that no `KEY_*` value or the master key appears.

- [ ] **Step 2: Run to see them fail**

Run: `tests/run.sh tests/keys.bats`
Expected: FAIL (setup-keys still makes the old names; `KEY_OPEN_WEBUI` etc. unknown to it).

- [ ] **Step 3: Implement in `scripts/setup-keys.sh`**

- Header: secrets list and the sentence on Node-RED's limits name the new keys and ThinkRail.
- `VMODELS` from `/model/info` (kind `vmodel`), in place of `ROLES`, with the same "none found" stop.
- The three production keys' model lists as JSON literals in the script, one per key, from the spec's table. The rules check (Task 1) already guarantees all five names exist.
- `ensure_team team-production "$BUDGET_TEAM_PRODUCTION" "$VMODELS"`, `ensure_team team-experiments "$BUDGET_TEAM_EXPERIMENTS" "$ALL_NAMES"`.
- `ensure_key` for the four model-calling keys: Open WebUI (budget `BUDGET_KEY_OPEN_WEBUI`, no rate limits), Node-RED (as today), ThinkRail (`BUDGET_KEY_THINKRAIL`, `THINKRAIL_RPM`, `THINKRAIL_TPM`), system tests (`BUDGET_KEY_SYSTEM_TESTS`, every name).
- `ensure_scripts_key`: user and alias `key-system-scripts`, value `KEY_SYSTEM_SCRIPTS`.
- Summary: the two new teams and the five keys. Widen the alias column so `key-system-scripts` fits.

- [ ] **Step 4: Run to see them pass**

Run: `tests/run.sh tests/keys.bats`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/setup-keys.sh tests/keys.bats
git commit -m "feat: setup-keys makes team-production, team-experiments and one key per client"
```

### Task 3: The smoke test calls the vmodels with key-system-tests

**Files:**
- Modify: `scripts/smoke-test.sh`
- Test: `tests/smoke.bats`, `tests/smoke-args.bats`, `tests/smoke-noprice.bats`, `tests/compose.noprice.yml`, `tests/config.noprice.yaml`

**Interfaces:**
- Consumes: `KEY_SYSTEM_TESTS` (Task 2), kind `vmodel` (Task 1).

- [ ] **Step 1: Update the tests**

In the three bats files: the default run's expected names are `config_vmodels`, `--name` examples use `vmodel-simple-agent`, the key is `KEY_SYSTEM_TESTS`. `tests/config.noprice.yaml` and `tests/compose.noprice.yml`: rename their entries and secrets the same way, keeping what each tests (an entry with no price).

- [ ] **Step 2: Run to see them fail**

Run: `tests/run.sh tests/smoke.bats tests/smoke-args.bats tests/smoke-noprice.bats`
Expected: FAIL (script still selects kind `role` and uses `KEY_SMOKE_TEST`).

- [ ] **Step 3: Implement in `scripts/smoke-test.sh`**

Header (description, secrets, cost), `require_env`, the default filter (`rapidselector_kind == "vmodel"`), the `--name` example, the `Authorization` headers and the pass-through probe's model (`vmodel-simple-agent`), all to the new names.

- [ ] **Step 4: Run to see them pass**

Same command. Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/smoke-test.sh tests/smoke.bats tests/smoke-args.bats tests/smoke-noprice.bats tests/compose.noprice.yml tests/config.noprice.yaml
git commit -m "feat: smoke test calls every vmodel with key-system-tests"
```

### Task 4: status.sh, reconcile.sh and write-metrics.sh

**Files:**
- Modify: `scripts/status.sh` (`TEAMS`), `scripts/reconcile.sh` (`KEY_SYSTEM_SCRIPTS`), `scripts/write-metrics.sh` (where it names any old name), their `.jq` helpers in `scripts/jq/` if they name a team or key
- Test: `tests/ops-scripts.bats`, `tests/ops-logic.bats`, `tests/ops-wiring.bats`, `tests/fixtures/gateway-team-info.json`, `tests/fixtures/gateway-daily-activity*.json`

**Interfaces:**
- Consumes: `team-production`, `team-experiments` (Task 2), `KEY_SYSTEM_SCRIPTS`.
- Produces: `status.sh` rows `Team team-production` and `Team team-experiments`; Prometheus output with the same metric names, new label values.

- [ ] **Step 1: Update the tests and fixtures** to the new team names, key aliases and vmodel names. Add to `tests/ops-scripts.bats` an assert that `status.sh` prints a line starting `Team team-production` and one starting `Team team-experiments`.
- [ ] **Step 2: Run to see them fail**

Run: `tests/run.sh tests/ops-scripts.bats tests/ops-logic.bats tests/ops-wiring.bats`
Expected: FAIL on the team names.

- [ ] **Step 3: Implement** the renames in the three scripts and their headers.
- [ ] **Step 4: Run to see them pass.** Same command, all PASS.
- [ ] **Step 5: Commit**

```bash
git add scripts/status.sh scripts/reconcile.sh scripts/write-metrics.sh scripts/jq tests/ops-*.bats tests/fixtures
git commit -m "feat: status, reconcile and metrics read the new teams with key-system-scripts"
```

### Task 5: Open WebUI on key-open-webui, two models in the picker

**Files:**
- Modify: `docker-compose.yml` (chat service), `docs/provider-facts.md` (a new dated entry)
- Test: `tests/chat.bats`

**Interfaces:**
- Consumes: `KEY_OPEN_WEBUI` and its three vmodels (Task 2).

- [ ] **Step 1: Check Open WebUI's current docs** for `OPENAI_API_CONFIGS` (a JSON object keyed by the connection's index, with `model_ids`), and whether a model left out of `model_ids` can still be the `TASK_MODEL_EXTERNAL`. Record what you find, with the date and the URL, as a new entry under "Open WebUI" in `docs/provider-facts.md`.
- [ ] **Step 2: Write the failing tests in `tests/chat.bats`**

"models listed come from the gateway only" becomes:

```bash
@test "the picker offers the two chat vmodels only" {
  models="$(chat_api GET /api/models | jq -c '[.data[].id] | sort')"
  [ "$models" = '["vmodel-advanced-chat","vmodel-simple-chat"]' ] || { echo "open webui: $models"; false; }
}
```

"title generation uses the role chat-tasks" becomes "title generation uses vmodel-simple-agent", with the same upstream assert (`["meta-llama/llama-3.1-8b-instruct"]`). The chat-completion test calls `vmodel-simple-chat` and expects `["openai/gpt-oss-120b"]` upstream. "streamed chat records spend on the chat key" checks the spend on `KEY_OPEN_WEBUI`. The tags/follow-up/autocomplete test uses `vmodel-simple-agent` in its bodies.

- [ ] **Step 3: Run to see them fail**

Run: `tests/run.sh tests/chat.bats`
Expected: FAIL (old key and task model).

- [ ] **Step 4: Implement in `docker-compose.yml`**

`OPENAI_API_KEY: ${KEY_OPEN_WEBUI:?set KEY_OPEN_WEBUI}`, `TASK_MODEL_EXTERNAL: vmodel-simple-agent`, and `OPENAI_API_CONFIGS: '{"0": {"enable": true, "model_ids": ["vmodel-simple-chat", "vmodel-advanced-chat"]}}'`, with a comment saying why the third model is hidden. Update the two comments that name `chat-tasks` and "chat's own virtual key".

- [ ] **Step 5: Run to see them pass**

Same command. Expected: all PASS.
**If the picker test passes but the title test fails** (the filter also hides the task model), remove `OPENAI_API_CONFIGS`, set the picker test's expectation to the three vmodels, note it in `docs/provider-facts.md`, and **stop and report to the owner before Task 6** (spec, "Open WebUI").

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml tests/chat.bats docs/provider-facts.md
git commit -m "feat: Open WebUI uses key-open-webui and shows the two chat vmodels"
```

### Task 6: remove-old-names.sh

**Files:**
- Create: `scripts/remove-old-names.sh`
- Modify: `docs/provider-facts.md` (a dated entry for the delete calls)
- Test: `tests/remove-old-names.bats` (new)

**Interfaces:**
- Run: `./rapidselector.sh run-script scripts/remove-old-names.sh`. Secrets: `LITELLM_MASTER_KEY`. Reads the confirmation from stdin.
- Exit: 0 done or nothing to do, 1 the gateway refused or could not be read, or the answer was not `yes` (nothing deleted), 3 a missing value.
- Deletes, in this order, only what exists: the keys with aliases `chat`, `node-red`, `smoke-test`, `scripts`; the teams `permanent`, `experiments`; the user `scripts`. Prints one line per thing it will delete (alias, team or user id: never a key value or hash), then `Type yes to delete these:`.

- [ ] **Step 1: Check LiteLLM's current docs** (v1.106.6 is pinned) for deleting keys by alias (`POST /key/delete` with `key_aliases`), teams (`POST /team/delete` with `team_ids`), users (`POST /user/delete` with `user_ids`), and for listing keys by alias (`GET /key/list` with `key_alias`). Record them, with the date and URL, in `docs/provider-facts.md`. If one is not as assumed here, use what the docs say.
- [ ] **Step 2: Write the failing tests in `tests/remove-old-names.bats`**

`setup_file`: `stack_up`, then create the old names directly with the master key: teams `permanent` and `experiments`, keys aliased `chat` and `smoke-test` in `experiments` and `node-red` in `permanent`, user `scripts` with a key aliased `scripts`. Run `run_setup_keys` too, so the new names exist alongside. `teardown_file`: `stack_down`.

```bash
@test "anything but yes deletes nothing" {
  run bash -c "echo no | RAPIDSELECTOR_ENV_FILE='$TEST_ENV_FILE' '$REPO/rapidselector.sh' run-script scripts/remove-old-names.sh"
  [ "$status" -eq 1 ]
  [ "$(old_names_left)" = "7" ]
}

@test "yes deletes exactly the old names" {
  run bash -c "echo yes | RAPIDSELECTOR_ENV_FILE='$TEST_ENV_FILE' '$REPO/rapidselector.sh' run-script scripts/remove-old-names.sh"
  echo "$output"
  [ "$status" -eq 0 ]
  [ "$(old_names_left)" = "0" ]
  for t in team-production team-experiments; do team_info "$t" >/dev/null; done
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_THINKRAIL KEY_SYSTEM_TESTS KEY_SYSTEM_SCRIPTS; do
    [ "$(key_info "$(test_env "$k")" | jq -r '.info.key_alias')" != "null" ]
    [[ "$output" != *"$(test_env "$k")"* ]]
  done
}

@test "a second run finds nothing and succeeds" {
  run bash -c "echo yes | RAPIDSELECTOR_ENV_FILE='$TEST_ENV_FILE' '$REPO/rapidselector.sh' run-script scripts/remove-old-names.sh"
  [ "$status" -eq 0 ]
  [ "$(old_names_left)" = "0" ]
}
```

`old_names_left` is a helper in this file, and `RAPIDSELECTOR_ENV_FILE` points `run-script` at the test secrets as in `tests/keys.bats`: the count of the four old key aliases, two old teams and the old user that still exist, read with the master key. The tests run in file order.

- [ ] **Step 3: Run to see them fail**

Run: `tests/run.sh tests/remove-old-names.bats`
Expected: FAIL (script missing).

- [ ] **Step 4: Implement `scripts/remove-old-names.sh`** with the header block every script has (what, run, secrets, cost: nothing, exit codes), and a line saying it is one-off and removed after the switch. Use `lib.sh`'s `api`, `die` and `require_env`. Note that the key `node-red`'s alias differs from the new `key-node-red`, so deleting by alias cannot touch a new key.
- [ ] **Step 5: Run to see them pass.** Same command, all PASS.
- [ ] **Step 6: Commit**

```bash
git add scripts/remove-old-names.sh tests/remove-old-names.bats docs/provider-facts.md
git commit -m "feat: one-off script that deletes the old keys, teams and scripts user"
```

### Task 7: The remaining tests, and the full suite

**Files:**
- Modify: every remaining file under `tests/` that names an old key, secret, team, role or `chat-tasks`: at least `gateway.bats`, `gateway-api.bats`, `budgets.bats`, `budget-global.bats`, `resilience.bats`, `stack.bats`, `rapidselector.bats`, `drain.bats`, `drain-balance.sh`, `fakes.bats`, `fakes/upstream.py`, `compose.test.yml`, `compose.lowbudget.yml`, `helpers.bash`.

- [ ] **Step 1: Find them**

Run: `grep -rnE '\b(KEY_CHAT|KEY_SMOKE_TEST|KEY_SCRIPTS|BUDGET_TEAM_PERMANENT|BUDGET_KEY_SMOKE_TEST|chat-tasks|classify|summarise|permanent)\b|kind: role|"role"\)|config_roles' tests scripts docker-compose.yml rapidselector.sh .env.example config/*.example.*`
Leave `"role":"user"` in chat message bodies alone: that is the chat API's field, not ours.

- [ ] **Step 2: Rename each** so the test still tests what its name says. Where a test used `chat-tasks` as "any cheap name every key may call", use `vmodel-simple-agent` with a key allowed to call it.
- [ ] **Step 3: Run the full suite**

Run: `tests/run.sh`
Expected: `All <n> test files passed.`

- [ ] **Step 4:** Run the grep from Step 1 again. Expected: no hits except chat message bodies.
- [ ] **Step 5: Commit**

```bash
git add tests
git commit -m "test: the remaining tests use the new names"
```

### Task 8: Documentation and records

**Files:**
- Modify: `README.md`, `scripts/README.md`, `config/README.md`, `docs/user-guide.md`, `docs/onboarding.md`, `docs/requirements.md`, `docs/roadmap.md`, `docs/test-procedures/initial-setup-walkthrough.md`, `docs/decisions.md`, `CLAUDE.md` (one word)

- [ ] **Step 1: Rename in the current text** of every file listed: the keys, teams, secrets, settings, "role(s)" → "vmodel(s)", `chat-tasks` → `vmodel-simple-agent`, except where it means Open WebUI's title model, which is now `vmodel-simple-chat`. Includes the README's table of keys and budgets (with the example's figures) and its first-setup secret list.
- [ ] **Step 2: `docs/user-guide.md`:**
  - The section "Add, rename or remove a role" becomes the vmodel version. A new vmodel goes to `team-production` on its own, and to a key only once it is added to that key's list in `setup-keys.sh`. The five vmodel names are the contract: renaming or removing one is a change to this repository.
  - A client's background calls use the cheapest model its key may call: for Open WebUI, `vmodel-simple-chat` must stay the cheaper of its two vmodels, because titles use it.
  - "Add a key for a new client": one client per key at a time; a second client doing the same job gets its own key; a key gets a new value when the product behind it changes.
- [ ] **Step 3: `CLAUDE.md`:** in "Clients call roles, stable names defined in the gateway, never specific models", replace "roles" with "vmodels". In principle 1's "Hidden usage" bullet, replace "pointed at the cheapest allowlisted model" with "pointed at the cheapest model the client's key may call" (owner, 2026-11-29). Change nothing else.
- [ ] **Step 4: `docs/decisions.md`:** a new entry `### 2026-11-29: vmodels, one key per client, teams renamed`, with:
  - the reasons from the spec's "Why" and the conversation: one name meant two things; spend per vmodel and per key is already in the metrics (`requested_model`, `api_key_alias`), so keys follow clients, not vmodels; product names, because a key gets a new value when the product changes anyway;
  - the new budgets;
  - the rule that a client's background calls use the cheapest model its key may call, so Open WebUI's titles use `vmodel-simple-chat`; why (Open WebUI cannot hide its title model, `docs/provider-facts.md`, 2026-11-29); and the title's cost (about $0.0001, about five times Llama 8B).
- [ ] **Step 5: `docs/roadmap.md`, "Now":** the switch is next, as soon as the work is ready, following `docs/test-procedures/switch-to-vmodels.md`; the PR stays open until the switch day.
- [ ] **Step 6:** Run `grep -rnE '\b(KEY_CHAT|KEY_SMOKE_TEST|KEY_SCRIPTS|chat-tasks|permanent)\b|\broles?\b' README.md scripts/README.md config/README.md docs/user-guide.md docs/onboarding.md docs/requirements.md docs/roadmap.md docs/test-procedures/initial-setup-walkthrough.md CLAUDE.md`. Expected: no hits that mean the old names. Old dated entries in `docs/decisions.md` and `docs/provider-facts.md` are left as they are.
- [ ] **Step 7: Commit**

```bash
git add README.md scripts/README.md config/README.md docs CLAUDE.md
git commit -m "docs: vmodels, per-client keys and the renamed teams; decision recorded"
```

### Task 9: The switch procedure

**Files:**
- Create: `docs/test-procedures/switch-to-vmodels.md`

- [ ] **Step 1: Write the procedure** from the spec's "Switching over on the host", steps 1 to 10, following `CLAUDE.md`'s "Steps the owner runs". For each step: what to run or click (complete, short commands; no heredocs), what the owner should see, and what it costs. Secrets only by name; new key values made on the host with the README's `openssl` command and written straight to `.env` or entered in secrets-service, never pasted into the conversation. Include:
  - the full `scripts/copy-config.sh from`, `scripts/check-prices.sh` and `copy-config.sh to` sequence for step 2, with the exact changes to the owner's `config/gateway.yaml` (five vmodels, three new experiment names) and `config/home.env` (the spec's figures);
  - that existing Open WebUI chats need a model chosen again;
  - in step 6: the picker shows exactly `vmodel-simple-chat` and `vmodel-advanced-chat`, and a new chat's title appears; on LiteLLM's Logs page the title call is on `vmodel-simple-chat` with a non-zero cost of roughly $0.0001;
  - the smoke test's cost (below $0.001) and what its `OK` line looks like;
  - **the monthly reset** (spec, "Timing"): if the switch is before 1 December, check in step 9 that `status.sh` shows the new teams resetting on 2026-12-01, and tell the owner that only keys with spend before 00:00 UTC (01:00 Norwegian time) on 1 December show the reset; on 1 December, `status.sh` shows their spend back at $0. If the switch is after 1 December, the reset is checked on the old keys before step 1;
  - step 10 pointing to a session in the owner's `production` repository, and the threshold test as the last check;
  - at the end: record the result in `docs/decisions.md` under "Tested in practice" (with the recorded spend per vmodel from the smoke test), delete `scripts/remove-old-names.sh` and its test, and delete this spec and plan.
- [ ] **Step 2:** Check that every command in the procedure exists in the repository with the flags used (`grep` the scripts' usage lines).
- [ ] **Step 3: Commit**

```bash
git add docs/test-procedures/switch-to-vmodels.md
git commit -m "docs: test procedure for switching the host to vmodels and the new keys"
```

### Task 10: Pull request

- [ ] **Step 1:** Run `tests/run.sh` once more on the final branch. Expected: all files pass.
- [ ] **Step 2:** Push the branch and open a PR to `main` that says, at the top: **do not merge before the switch day** (spec, "When it reaches main"). List what the owner does on that day: the test procedure.
