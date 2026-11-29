# Names for vmodels, keys and teams: design

Agreed with the owner on 2026-11-29. Calls marked *(builder's call)* or *(Claude's call)* were not discussed and can be corrected. Amended the same day, with the owner, after the sandbox showed that Open WebUI cannot hide its title model from the picker: titles use `vmodel-simple-chat` ("Open WebUI" below).

## Why

Today the same word means two things: `chat` is both a virtual key and a role (a model name), and the teams' names (`permanent`, `experiments`) do not say what they are. ThinkRail, an agentic coding tool, is about to become a client and needs a key of its own. The owner wants:

- **Model names that say what kind of work they are for**, so spend per kind of work is visible, and so Open WebUI offers only two models: one simple and one advanced.
- **Keys named after the client that holds them**, so every call can be traced to its source and one client can be stopped on its own.
- **Teams named after what they are for:** production and experiments, with most of the budget in production.

## Goals

- Five vmodels replace the five roles.
- Five keys, one per client, replace the four keys of today.
- Two teams, `team-production` and `team-experiments`, replace `permanent` and `experiments`, with new budgets.
- Everything in this repository's current text uses the new names: config examples, `docker-compose.yml`, scripts, tests, `.env.example`, the three READMEs (including the README's table of keys), `docs/user-guide.md`, `docs/onboarding.md`, `docs/requirements.md`, `docs/roadmap.md` and `docs/test-procedures/initial-setup-walkthrough.md`.
- A test procedure the owner follows on the host to switch over, ending with the old keys and teams deleted.

## Non-goals

- No new models, and no change to any model's host, price or `max_tokens`. Every model in today's list stays reachable. The one exception is a price that `check-prices.sh` finds changed at the host on the switch day (step 2): it is corrected in the config as usual and flagged to the owner.
- No key for experiments in Open WebUI. The arena and promptfoo get their own keys in `team-experiments` when that work starts (`docs/roadmap.md`, phase 2).
- The Grafana dashboard and alert rules are in the owner's `production` repository and are not changed by this repository's work. They are updated the same day as the switch, in a session there (step 10 below).
- Old dated entries in `docs/provider-facts.md` and `docs/decisions.md` keep the names they used. They record what was true on their date.

## Anti-goals

- Two clients sharing a key. A second client doing the same job gets its own key.
- A moment where the team budgets add up to more than the global budget.
- Open WebUI's title calls, or any other background call from Open WebUI, landing on a model that is not the cheapest one its key may call.

## Terms

- **vmodel:** a stable name that clients call, such as `vmodel-coding`. Each is its own entry in `config/gateway.yaml`, a copy of one `model@host` entry (same model, host, price and `max_tokens`) under the stable name. `rapidselector_kind: vmodel` replaces `rapidselector_kind: role`. The word "role" goes out of the repository's current text in favour of "vmodel".
- **Experiment name:** a `model@host` entry (`rapidselector_kind: experiment`), unchanged. It names a model and the single host it is pinned to, so the same model at two hosts can be compared.

## vmodels

Prices are USD per million tokens, input / output, from `config/gateway.yaml` (checked 2026-11-12). The choice is a starting point until the benchmarks (phase 2) are done.

| vmodel | Copy of | Price | Replaces | Why |
|---|---|---|---|---|
| `vmodel-simple-agent` | `llama-3.1-8b-instruct@deepinfra` | 0.02 / 0.04 | `chat-tasks`, `classify`, `summarise` | The cheapest model. Small background work in Node-RED. |
| `vmodel-advanced-agent` | `deepseek-v4.1-flash@deepinfra` | 0.14 / 0.42 | – | A large reasoning model at a low price. Not benchmarked yet. |
| `vmodel-simple-chat` | `gpt-oss-120b@deepinfra` | 0.037 / 0.17 | `chat` | Today's chat model, and Open WebUI's titles. `gpt-oss-20b` costs nearly the same, so the larger one is used. |
| `vmodel-advanced-chat` | `deepseek-v4.1-flash@deepinfra` | 0.14 / 0.42 | – | As for the advanced agent. `qwen3.8-2.4t-a95b` costs about 14 times more and stays an experiment. |
| `vmodel-coding` | `qwen3-coder-30b-a3b-instruct@siliconflow` | 0.07 / 0.28 | `code` | Today's coding model. |

**Rule:** a client's background calls use the cheapest model its key may call (principle 1 in `CLAUDE.md`, reworded with the owner on 2026-11-29). For Open WebUI that is `vmodel-simple-chat`, which must stay the cheaper of its two vmodels, because Open WebUI's titles use it. The rule is written in `config/gateway.example.yaml` and `config/README.md`, as the `chat-tasks` rule is today. The rules check does not enforce it *(Claude's call)*: "cheapest" has no single definition across input and output prices.

**Three new experiment names** keep the models that today exist only as roles: `mistral-small-3.2-24b-instruct@deepinfra`, `gemma-4-26b-a4b-it@coreweave` and `qwen3-coder-30b-a3b-instruct@siliconflow`. They are copies of today's `classify`, `summarise` and `code` entries. All other experiment names stay as they are.

This applies to `config/gateway.example.yaml` in git and to the owner's own `config/gateway.yaml`, which is not in git. The example keeps its short form: the five vmodels and a few experiment names. The owner's file gets the full list above. Its `max_budget` stays at 32.

## Keys and teams

| Key alias | Secret | Team | May call | Budget | Limits per minute |
|---|---|---|---|---|---|
| `key-open-webui` | `KEY_OPEN_WEBUI` | `team-production` | `vmodel-simple-chat`, `vmodel-advanced-chat` | $8 | none (as today's chat key) |
| `key-node-red` | `KEY_NODE_RED` | `team-production` | `vmodel-simple-agent`, `vmodel-advanced-agent` | $4 | 30 requests, 100,000 tokens (as today) |
| `key-thinkrail` | `KEY_THINKRAIL` | `team-production` | `vmodel-coding` | $10 | 30 requests, 300,000 tokens *(Claude's call)* |
| `key-system-tests` | `KEY_SYSTEM_TESTS` | `team-experiments` | every name | $1 | none |
| `key-system-scripts` | `KEY_SYSTEM_SCRIPTS` | none | no model calls (routes as today's `scripts` key) | none | – |

| Team | Budget | May call |
|---|---|---|
| `team-production` | $24 | every vmodel |
| `team-experiments` | $2 | every name |

- The global budget stays $32, below the OpenRouter key limit of $35. The $6 not given to any team is headroom, for the arena and promptfoo later.
- `config/home.example.env` and the owner's `config/home.env` get `BUDGET_TEAM_PRODUCTION`, `BUDGET_TEAM_EXPERIMENTS`, `BUDGET_KEY_OPEN_WEBUI`, `BUDGET_KEY_NODE_RED`, `BUDGET_KEY_THINKRAIL`, `BUDGET_KEY_SYSTEM_TESTS`, `NODE_RED_RPM`, `NODE_RED_TPM`, `THINKRAIL_RPM` and `THINKRAIL_TPM`. The old names go. The figures above are the owner's home's. The example file keeps its small figures, inside its global budget of $10 *(Claude's call)*: production $6 (Open WebUI $2, Node-RED $1, ThinkRail $2), experiments $2 (system tests $1), with the same limits per minute as the owner's.
- The rules check (`scripts/check-prices.sh --rules-only`) keeps today's rules under the new names: the two team budgets must add up to no more than the global budget, every budget is a number above zero, and the limits per minute are whole numbers above zero (now `THINKRAIL_RPM` and `THINKRAIL_TPM` too). It does not check key budgets against their team's, today or after this work *(Claude's call)*: the team budget caps its keys anyway. The figures fit: production's keys add up to $22 of $24, experiments' to $1 of $2.
- **Teams by kind, production keys by name.** A team's list comes from `rapidselector_kind`, as today: `team-production` gets every `vmodel`, `team-experiments` every name. `key-system-tests` gets every name. The three production keys get the vmodels in the table, named in `setup-keys.sh`. The five vmodel names are therefore part of this repository's contract, like `chat-tasks` today: every home's `config/gateway.yaml` must define all five, and `setup-keys.sh` stops with a clear message if one is missing. *(Builder's call how.)*
- **A new vmodel later** is no longer added to a key by itself, as roles are today to Node-RED's key. `docs/user-guide.md` (today's "Add, rename or remove a role", renamed for vmodels) says that a new vmodel goes to `team-production` on its own, and to a key only once it is added to that key's list in `setup-keys.sh`.
- The scripts key's user (`user_id` `scripts` today) follows the key's new name. *(Builder's call.)*
- **All five keys get new values.** Reusing a value would carry its old alias, team and spend into the new setup. The README's command for making one stays (`echo "sk-$(openssl rand -hex 24)"`).
- The rule "one client per key at a time" goes into `docs/user-guide.md` ("Add a key for a new client"), with the rule that a key gets a new value when the product behind it changes.

## Open WebUI

- `docker-compose.yml`: `OPENAI_API_KEY: ${KEY_OPEN_WEBUI:?…}` and `TASK_MODEL_EXTERNAL: vmodel-simple-chat`. Everything else in the chat service stays. `ENABLE_PERSISTENT_CONFIG` stays `False`, so the changed values apply on the next start.
- **Goal: the model picker shows only the two chat vmodels.** The key allows only those two, and the picker shows what the key allows, so no filter is needed. Titles use `vmodel-simple-chat`, the cheaper of the two.
- **Why not `vmodel-simple-agent` for titles** (found in the sandbox, 2026-11-29, `docs/provider-facts.md`): Open WebUI uses `TASK_MODEL_EXTERNAL` only if that model is in its model list. Hiding `vmodel-simple-agent` with `OPENAI_API_CONFIGS`' `model_ids` also took it out of that list, and titles then went silently to the chat's own model. The owner chose titles on `vmodel-simple-chat` over a third model in the picker.
- **Cost:** a title on `gpt-oss-120b`, which always reasons, costs roughly $0.0001, about five times one on Llama 8B, and at most about $0.0014 (8,192 output tokens). The fake upstream does not reason, so the real figure is checked on the host (step 6).
- Existing chats point to the model `chat`, which no longer exists. The owner chooses a model in them again. This is noted in the test procedure.

## Scripts and tests

Everything that names a role, a key, a team, `chat-tasks` or a `KEY_*`/`BUDGET_*` variable follows the new names. This includes:
- `scripts/lib.sh`: the secret list, `RAPIDSELECTOR_HOME_SETTINGS` and the rules check;
- `scripts/reconcile.sh`, which uses the scripts key;
- `scripts/setup-keys.sh`;
- `scripts/smoke-test.sh`: the default run calls every vmodel instead of every role, the pass-through probe names `vmodel-simple-agent`, and `--all` and `--name` still reach every name;
- `scripts/status.sh`: the team list;
- `scripts/write-metrics.sh` and `scripts/check-prices.sh`, where they name any of these;
- `tests/`: fakes, fixtures, compose files and bats files.

The level 1 tests pass in the sandbox before the work is called done.

The Prometheus labels are LiteLLM's and do not change. Their values do: `requested_model` becomes the vmodel names, `api_key_alias` the new aliases and `team_alias` the new team names.

## Switching over on the host

The approach is **everything at once (A)**. Old and new side by side (B) was ruled out: the old and new teams' budgets together would exceed the global budget, and Node-RED has no real use yet that would need protecting.

**Timing:** as soon as the work is ready (owner, 2026-11-29). The monthly reset of the key limit and the budgets is still to be seen (`docs/decisions.md`, "Still to see"), and it stays testable either way. After 1 December it is seen on the old keys, checked with `status.sh` before step 1. Before 1 December it is seen on the new ones, on two conditions the procedure checks: right after the switch, `status.sh` shows the new teams resetting on 2026-12-01 (LiteLLM's docs say a `30d` budget resets on the 1st of each month, whenever it was made; a later date is itself a finding, and the test moves to that date); and the keys to be judged have spent something before 00:00 UTC on 1 December.

**When it reaches main** *(Claude's call)*: the work stays on its branch, with an open pull request, until the switch day. Once merged, a `git pull` on the host would break the running setup (the new secrets are required, and `status.sh` asks for the new teams), and the owner may want `status.sh` around 1 December to see the reset. The owner merges on the day of the switch, then pulls on the host. The decision record and the roadmap note go in the same pull request, not straight to main.

A new test procedure, `docs/test-procedures/switch-to-vmodels.md`, takes the owner through it one step at a time, following `CLAUDE.md`'s "Steps the owner runs":

1. Merge, then `git pull` on the host and on the machine where Claude works. From here until step 3, `rapidselector.sh` refuses to run on the host, because the new secrets are not there yet, so steps 1 to 3 follow each other without a pause.
2. **The home's config files** *(Claude's call)*: on the machine where Claude works, `scripts/copy-config.sh from` fetches the host's current `config/gateway.yaml` and `config/home.env`. Claude edits them to the new names in that session, the owner reads the diff, `scripts/check-prices.sh` passes in full (rules and prices, free: the prices were last checked 2026-11-12 and change without notice; a changed price is corrected and flagged to the owner), and `scripts/copy-config.sh to` puts them back.
3. Add the five new secrets to `.env` or secrets-service, which keeps one secret named `rapidselector` with one field per `KEY_*`, edited in its admin UI.
4. **The old names go first** *(Claude's call)*, so the old and new teams never exist at the same time and their budgets never add up to more than the global budget. A small one-off committed script, `scripts/remove-old-names.sh`, deletes exactly the old keys (`chat`, `node-red`, `smoke-test`, `scripts`, found by alias), then the old teams (`permanent`, `experiments`), then the old `scripts` user. It lists what it will delete and asks for confirmation, and a name that is already gone is not an error, so it can be run again. The delete calls are checked against LiteLLM's current docs and recorded in `docs/provider-facts.md`, and the script is tested at level 1 in the sandbox. Open WebUI cannot answer from here until step 6, and the scripts cannot run until step 5. If the hourly `write-metrics.sh` run falls anywhere between step 1 and step 5, it keeps the old figures, and a stale-figures alert is possible but harmless. The script is removed from the repository once the switch is verified.
5. `./rapidselector.sh restart gateway`, then `./rapidselector.sh run-script scripts/setup-keys.sh`. This creates the new teams, keys and scripts user.
6. Recreate the chat service so Open WebUI uses `KEY_OPEN_WEBUI`, then check the picker (two models) and a title, and the title's cost on LiteLLM's Logs page.
7. Run the smoke test. Its cost: five short calls, below $0.001.
8. Remove the old secrets from `.env` or secrets-service.
9. `status.sh` shows the two new teams and their budgets. If the switch is before 1 December, their reset date is 2026-12-01.
10. **The budget alerts, the same day** (owner, 2026-11-29). The alerts (D8) filter on `team_alias` and `api_key_alias`, so they go silent once the old teams are deleted. In a session in the owner's `production` repository, the alert and dashboard queries move to the new names. The procedure ends with a fresh threshold test, the way D8 was tested on 2026-11-10: the rule fires and its email arrives. Only then is the switch called verified.

Then Node-RED and ThinkRail get their keys (`docs/user-guide.md`). Connecting ThinkRail (its custom server, prompt-cache warming off, its analytics setting) is a separate step after the switch, guided then. Its key can call only `vmodel-coding`, so any background calls it makes land there: they are checked on LiteLLM's Logs page during its first session (principle 1, hidden usage). Spend history in LiteLLM keeps the old aliases for calls made before the switch.

**In the owner's `production` repository** (changed in its own session, on the switch day, step 10): the Grafana dashboard's and alert rules' queries that name `requested_model`, `api_key_alias` or `team_alias` values, and the home's notes on keys and budgets.

## Records

- `docs/decisions.md`: a dated decision with the reasons above (keys named after clients, one client per key, vmodels by kind of work, teams renamed, the new budgets), and later, under "Tested in practice", the switch and the recorded spend for each vmodel.
- `CLAUDE.md` says "Clients call roles, stable names defined in the gateway". With the owner's approval of this design, "roles" becomes "vmodels" there. Principle 1's hidden-usage sentence becomes "These must either be disabled or pointed at the cheapest model the client's key may call." (owner, 2026-11-29). Nothing else in `CLAUDE.md` changes.
- `docs/roadmap.md`, "Now": the switch, as soon as the work is ready.

## Left to the builder

The order of changes, how `setup-keys.sh` names each key's vmodels, the names of any new helper functions, and the wording of the docs, in the style they already use.
