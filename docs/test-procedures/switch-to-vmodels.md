# Switch to vmodels and the new keys

**Done on 2026-11-29**, and the monthly reset seen on 2026-12-01 (`docs/decisions.md`, "Tested in practice"); `scripts/remove-old-names.sh` has since been removed. Kept as a record, not to be run again.

Run this once, on the day the pull request with the vmodels and the new keys is merged. It moves the running host from the five roles, the four keys and the teams `permanent` and `experiments` to the five vmodels, one key per client, and the teams `team-production` and `team-experiments` (`docs/decisions.md`, 2026-11-29). Claude walks you through it one step at a time: you run a step, report what you see, and only then go on.

**Cost ceiling:** at most about **$0.007** in all, and typically under $0.001: one chat with a title (step 6, at most about $0.005), the smoke test (step 7, below $0.001) and one more smoke test for the alert test (step 10, below $0.001). **Stop rule:** if LiteLLM's Logs page or OpenRouter's activity log shows more spent than a step's stated cost, or a step's output differs from "You should see", stop before the next step.

**Steps 1 to 6 in one sitting,** about an hour. From step 1 until step 3 is done, every `./rapidselector.sh` command stops with a line naming a missing `KEY_…`; from step 4 until step 6, Open WebUI cannot answer. Node-RED stops working at step 4, when its old key is deleted, and stays down until "After the switch" below, when it gets its new key and its flows call the new vmodel names (the role names are gone from step 5). The containers keep running meanwhile. If the hourly `write-metrics.sh` run falls between step 1 and step 5, it keeps the old figures, and a stale-figures alert is possible but harmless.

**If a step goes wrong,** stop and tell Claude. Up to step 3, nothing in the gateway has changed. Step 4 is the one that cannot be undone as it stands: what putting the old setup back means from there is said at step 4.

**Secrets:** by name only. Never paste a value into the conversation; the new values are made on the host and go straight into `.env` or secrets-service.

Commands run on the host, in the clone (`cd ~/code/rapid-selector`), except in step 2.

## 0. Only if the switch is on or after 1 December

The monthly reset of OpenRouter's key limit and the gateway's budgets is still to be seen (`docs/decisions.md`, "Still to see"). Before 1 December it is seen on the new teams (step 9 and "On 1 December" below). On or after 1 December at 00:00 UTC (01:00 Norwegian time), see it on the old ones now, before anything changes:

```bash
./rapidselector.sh run-script scripts/status.sh
```

**You should see:** the teams `permanent` and `experiments` with only what was spent since 1 December, and `resets` on the 1st of next month; the inference key's usage this month only since 1 December, and what is left back near its limit. Report the figures; Claude records them at the end.

**Cost:** nothing.

## 1. Merge, then pull

Merge the pull request on GitHub. Then, on the host:

```bash
git pull
```

On the machine where Claude works, Claude (or you) runs `git pull` in the clone there too.

**You should see:** a fast-forward that lists, among others, `scripts/remove-old-names.sh` and this file. Do not run `./rapidselector.sh` until step 3 is done: it stops with a missing `KEY_…` line, which is expected.

**Cost:** nothing.

## 2. The home's config files (done by Claude, with you)

On the machine where Claude works, in the clone. You run the two copies (SSH asks for your password); Claude does the editing and the check.

**2a.** Fetch the host's current files. It asks for `user@host`, and if the files here differ, `Overwrite …? (y/N)`: answer `y`.

```bash
scripts/copy-config.sh from
```

**You should see:** `wrote … config/gateway.yaml and … config/home.env from …`. Claude keeps a copy of both, outside the clone, for the diff and to go back.

**2b.** Claude edits the two files. In `config/gateway.yaml`:

- **Three new experiment names,** copies of today's role entries under a new name, with `rapidselector_kind: experiment`, in the experiment list's order (smallest to largest): `classify` becomes `mistral-small-3.2-24b-instruct@deepinfra`, `summarise` becomes `gemma-4-26b-a4b-it@coreweave`, and `code` becomes `qwen3-coder-30b-a3b-instruct@siliconflow`. One that already exists as an experiment name is not added twice.
- **Five vmodels,** under the heading `--- vmodels (permanent use) ---`. Each is a field-for-field copy of one entry (model, host pin, prices, `max_tokens`, reasoning settings) with a new `model_name` and `rapidselector_kind: vmodel`:

  | vmodel | Copy of |
  |---|---|
  | `vmodel-simple-agent` | `llama-3.1-8b-instruct@deepinfra` |
  | `vmodel-advanced-agent` | `deepseek-v4.1-flash@deepinfra` |
  | `vmodel-simple-chat` | `gpt-oss-120b@deepinfra` |
  | `vmodel-advanced-chat` | `deepseek-v4.1-flash@deepinfra` |
  | `vmodel-coding` | `deepseek-v4.1-flash@deepinfra` (planned: `qwen3-coder-30b-a3b-instruct@siliconflow`, see 2d) |

  If one of these entries is not in your file, Claude stops and asks.
- **The five roles go:** `chat-tasks`, `chat`, `code`, `classify` and `summarise`.
- **The header comment** about `chat-tasks` becomes the example's two lines about the vmodels (`config/gateway.example.yaml`).
- Nothing else: `max_budget` stays 32, and every other experiment name stays as it is.

In `config/home.env`, the figures from `docs/decisions.md` (2026-11-29), with the comments as in `config/home.example.env`:

| Setting | Value |
|---|---|
| `BUDGET_TEAM_PRODUCTION` (new, replaces `BUDGET_TEAM_PERMANENT`) | 24 |
| `BUDGET_TEAM_EXPERIMENTS` | 2 |
| `BUDGET_KEY_OPEN_WEBUI` (new) | 8 |
| `BUDGET_KEY_NODE_RED` | 4 |
| `BUDGET_KEY_THINKRAIL` (new) | 10 |
| `BUDGET_KEY_SYSTEM_TESTS` (new, replaces `BUDGET_KEY_SMOKE_TEST`) | 1 |
| `NODE_RED_RPM`, `NODE_RED_TPM` | 30, 100000 (as today) |
| `THINKRAIL_RPM`, `THINKRAIL_TPM` (new) | 30, 300000 |

Any other old name goes. `ALLOWED_HOSTS` and `RAPIDSELECTOR_REMOTE_DIR` stay as they are.

**Money:** these budgets move money between teams: most of it now goes to `team-production`, which Open WebUI, Node-RED and ThinkRail share. The team budgets add up to $26, below the global budget of $32, which stays below the key limit of $35, so the most a month can cost does not change.

**2c.** Claude shows you `diff -u` of each file against the copy from 2a. Read it, and say yes or what to change.

**2d.** Claude runs the full check, rules and prices:

```bash
scripts/check-prices.sh
```

**You should see:** `rules ok: <n> entries`, then one `ok <name> (<endpoint>)` line per entry, exit 0. A `FAIL … no zero data retention endpoint` line means the host no longer has zero data retention, or no longer serves the model: Claude stops and decides with you what that entry points to instead, or whether it goes (on 2026-11-29 this happened to SiliconFlow and Cloudflare, `docs/provider-facts.md`: `vmodel-coding` became a copy of `deepseek-v4.1-flash@deepinfra`, and the three dead experiment names were removed). A `FAIL` line for a price means the host changed it since 2026-11-12: Claude corrects it in every entry pinned to that endpoint (a vmodel and its experiment name alike), tells you the old and the new price, and waits for your yes before going on, since it changes what each call costs. `vmodel-simple-chat` must stay cheaper than `vmodel-advanced-chat`: Open WebUI's titles use it.

**2e.** Copy the files back to the host:

```bash
scripts/copy-config.sh to
```

**You should see:** `copied gateway.yaml and home.env to …`. Ignore the `next, on the host` lines it prints: here the restart comes in step 5.

**Cost:** nothing (the price check reads OpenRouter's public list).

## 3. The five new secrets

All five keys get **new** values, `KEY_NODE_RED` included: a reused value would carry its old alias, team and spend into the new setup.

**With `.env`:** first check that none of the new names is there yet. It prints a count, never a line; it should print `0`. Any other number: stop and tell Claude the number:

```bash
grep -cE '^KEY_(OPEN_WEBUI|THINKRAIL|SYSTEM_TESTS|SYSTEM_SCRIPTS)=' .env
```

Then run these one at a time, each once. The first adds an empty line, so the new ones start on a line of their own; the last replaces Node-RED's value in place:

```bash
echo >> .env
```

```bash
echo "KEY_OPEN_WEBUI=sk-$(openssl rand -hex 24)" >> .env
```

```bash
echo "KEY_THINKRAIL=sk-$(openssl rand -hex 24)" >> .env
```

```bash
echo "KEY_SYSTEM_TESTS=sk-$(openssl rand -hex 24)" >> .env
```

```bash
echo "KEY_SYSTEM_SCRIPTS=sk-$(openssl rand -hex 24)" >> .env
```

```bash
sed -i "s|^KEY_NODE_RED=.*|KEY_NODE_RED=sk-$(openssl rand -hex 24)|" .env
```

Check the names and lengths (never the values):

```bash
awk -F= '/^KEY_/ {print $1, length($2)}' .env
```

**You should see:** eight names, each once and each with length 51: the old `KEY_CHAT`, `KEY_SMOKE_TEST` and `KEY_SCRIPTS` (removed in step 8), `KEY_NODE_RED`, and the four new ones.

**With secrets-service:** its UI never shows a stored value, and a write replaces the whole secret, so the fields cannot be edited one by one there. Claude gives the commands one at a time, on the host, in one terminal with `umask 077`: read the secret `rapidselector` into a private file with the client token, add the four new fields and a new `KEY_NODE_RED`, each `sk-$(openssl rand -hex 24)`, check that every other field is unchanged (`LITELLM_SALT_KEY` must never change), write it back, read it back and compare, then delete the files. Only names and lengths are printed, never a value.

**Either way,** check that every secret now loads:

```bash
./rapidselector.sh run-script true && echo secrets ok
```

**You should see:** `secrets ok`. A line naming a missing `KEY_…` (exit 3) names the one to fix.

**Cost:** nothing.

## 4. Delete the old keys, teams and user

The old names go before the new ones are made, so the old and new teams never exist together and their budgets never add up to more than the global budget.

**This step cannot be undone as it stands.** From here, putting the old setup back means, step by step with Claude: the host goes back to the commit before the merge, the old config files that Claude kept in step 2 are copied back, the gateway is restarted, and that commit's `setup-keys.sh` makes the old keys and teams again. It needs `KEY_CHAT`, `KEY_SMOKE_TEST` and `KEY_SCRIPTS`, so this works only until step 8 removes them; Node-RED's key comes back with the new value step 3 gave `KEY_NODE_RED`. Their spend starts again at $0. After step 5, the new teams and keys are deleted first, in LiteLLM's admin UI. So that the database as it is now is kept, take a copy of it first (the README's "Backups"; the file goes in your home folder, readable only by you):

```bash
(umask 077; docker exec rapidselector-db pg_dump -U litellm litellm > ~/litellm-before-switch.sql)
```

```bash
ls -l ~/litellm-before-switch.sql
```

**You should see:** the file, with a size above 0. Restoring from it is not yet written or tested (`docs/roadmap.md`, parked options); it is a safety copy.

Then:

```bash
./rapidselector.sh run-script scripts/remove-old-names.sh
```

**You should see:** a list of what exists of `key aliased chat`, `key aliased node-red`, `key aliased smoke-test`, `key aliased scripts`, `team permanent`, `team experiments` and `user scripts`, then `Type yes to delete these:`. Type `yes` and press Enter. It prints `Deleted.` Anything other than `yes` deletes nothing (`answer was not yes: nothing deleted`, exit 1).

Run it once more, to see that it is done:

```bash
./rapidselector.sh run-script scripts/remove-old-names.sh
```

**You should see:** `The old keys, teams and user are already gone: nothing to delete.`

**If it stops with `team … holds a key that is not one of the old ones: <alias>`** (or `user scripts holds …`), exit 1 and nothing deleted: deleting a team or a user in LiteLLM also deletes every key in it, so the script will not. Tell Claude the alias, and which client uses that key, if any. There is no team to move it to yet (the new teams come in step 5), so the way on is to delete it: in LiteLLM's admin UI (`http://<host>:4000/ui`, **Virtual Keys**), delete that key, then run the script again. A client that still used it gets a key of its own after step 5 (`docs/user-guide.md`, "Add a key for a new client"); Claude decides that with you. Running the script again is always safe.

**Cost:** nothing.

## 5. Load the new config, and create the new teams and keys

```bash
./rapidselector.sh restart gateway
```

**You should see:** `rules ok: <n> entries`, then the gateway restarting. Wait until `./rapidselector.sh ps` shows it `healthy` (a minute or two). Exit 5 with a `FAIL` line means `config/` breaks a rule: nothing was restarted; tell Claude, who fixes it as in step 2 and copies it again.

```bash
./rapidselector.sh run-script scripts/setup-keys.sh
```

**You should see:** a table with `team:team-production` (budget 24, `30d`, 5 names), `team:team-experiments` (2, `30d`, every name), `key-open-webui` (8, 2 names), `key-node-red` (4, 2 names, RPM 30), `key-thinkrail` (10, 1 name, RPM 30), `key-system-tests` (1, every name) and `key-system-scripts` (no team, budget `none`). "Every name" is as many names as `config/gateway.yaml` holds.

**Cost:** nothing.

## 6. Open WebUI on its new key

Recreate the chat service, so Open WebUI starts with `KEY_OPEN_WEBUI` and its titles on `vmodel-simple-chat`:

```bash
./rapidselector.sh up
```

**You should see:** `rapidselector-chat` recreated and started; the gateway and the database unchanged. Wait until `./rapidselector.sh ps` shows all three `healthy` (up to three minutes).

Then open `http://<host>:4010`:

1. **The model picker** shows exactly two names: `vmodel-simple-chat` and `vmodel-advanced-chat`.
2. **Existing chats** still point to the model `chat`, which is gone: in each one you open, choose a model again. If a new chat starts with no model, choose one and click **Set as default**.
3. **A new chat on `vmodel-advanced-chat`,** with a short question such as "Name three colours." The answer appears, and then a title in the sidebar.
4. In LiteLLM's admin UI, **Logs:** two new rows for key `key-open-webui`, both with a cost above zero: the answer on `vmodel-advanced-chat` and the title on `vmodel-simple-chat`, the title's roughly $0.0001. The model column may show either the vmodel or the upstream model, and both are right: the answer's row says `vmodel-advanced-chat` or a name with `deepseek-v4.1-flash` in it, the title's row `vmodel-simple-chat` or a name with `gpt-oss-120b` in it. The chat is on the other vmodel so that the title's row can be told apart. Report the title's cost.

**Cost:** about $0.0003 for the answer and the title; at most about $0.005 if both ran to their 8,192-token limit.

## 7. The smoke test

```bash
./rapidselector.sh run-script scripts/smoke-test.sh
```

**You should see:** one line per vmodel, its name, `200` and a cost above zero, such as `vmodel-simple-agent              200 0.00000052`; then `refused: openai/gpt-4o (…)` and `refused: /openrouter/v1/chat/completions (…)`, `total_usd …` and `OK`. Report the five costs: they are the recorded spend per vmodel for the record.

**Cost:** five short calls, below $0.001.

## 8. Remove the old secrets

**With `.env`:**

```bash
sed -i '/^KEY_CHAT=/d; /^KEY_SMOKE_TEST=/d; /^KEY_SCRIPTS=/d' .env
```

```bash
awk -F= '/^KEY_/ {print $1, length($2)}' .env
```

**You should see:** the five new names, each once, each with length 51.

**With secrets-service:** the same way as in step 3: read the secret, remove `KEY_CHAT`, `KEY_SMOKE_TEST` and `KEY_SCRIPTS`, check that every other field is unchanged, write it back, read it back and compare, then delete the files.

**Either way:** `./rapidselector.sh ps` still works and shows all three `healthy`. With `.env`, update your safe copy away from the host (the password manager) with the new file.

**Cost:** nothing.

## 9. The new teams in `status.sh`

```bash
./rapidselector.sh run-script scripts/status.sh
```

**You should see:** `Team team-production` with `of $24.00 spent` and `Team team-experiments` with `of $2.00 spent`, the global budget `of $32.00`, and `No warnings.` If the switch is before 1 December, both teams show `resets 2026-12-01`. A later date is itself a finding (and a warning about the reset day): report it, and the reset test moves to that date.

**Cost:** nothing.

## 10. The budget alerts, the same day (in the `production` repository)

The alert rules (D8) and the Grafana dashboard filter on `team_alias`, `api_key_alias` and `requested_model`, so they went silent when the old names were deleted in step 4. In a separate Claude session in your `production` repository, Claude moves their queries to the new values: `team-production` and `team-experiments`; `key-open-webui`, `key-node-red`, `key-thinkrail`, `key-system-tests` and `key-system-scripts`; the five vmodels in place of the roles. It also updates that repository's notes on keys and budgets. That session guides you through deploying them, step by step.

Then a fresh threshold test, the way it was done on 2026-11-10 (or step D8 of `initial-setup-walkthrough.md`). **You should see:** the rule fires, and **its email arrives**. Test the email, not only the firing.

**Cost:** below $0.001. Step D8 spends one smoke test (five short calls, as in step 7) after lowering a team's budget, and `setup-keys.sh` run again without the setting puts the budget back. If the test there is done another way, that session states its cost first, and anything above $0.001 is asked about before it runs.

Only now is the switch verified. The safety copy from step 4 can then go:

```bash
rm ~/litellm-before-switch.sql
```

## On 1 December (if the switch was before it)

After 00:00 UTC on 1 December (01:00 Norwegian time in winter):

```bash
./rapidselector.sh run-script scripts/status.sh
```

**You should see:** both teams back at `$0.00` (or only what was spent since 00:00 UTC) and `resets 2027-01-01`; the inference key's usage this month back near $0, and what is left back near its limit. Only a key or team that had spent something before 00:00 UTC shows a reset: after steps 6 and 7, both teams have, and so have `key-open-webui` and `key-system-tests` (their spend is on LiteLLM's **Virtual Keys** page).

**Cost:** nothing.

## After the switch

- **Node-RED and ThinkRail get their keys.** Copy `KEY_NODE_RED` and `KEY_THINKRAIL` from `.env`, or read them from secrets-service with the client token (its UI never shows them), straight into each client's settings, never into the conversation; they call the gateway as the README's "Calling a model from Node-RED or an app" shows. Node-RED's flows call `vmodel-simple-agent` or `vmodel-advanced-agent`. Connecting ThinkRail (its custom server, prompt-cache warming off, its analytics setting) is a separate step, guided then. Its key may call only `vmodel-coding`, so any background calls it makes land there: check them on LiteLLM's **Logs** page during its first session (`CLAUDE.md`, principle 1, hidden usage).
- Spend history in LiteLLM keeps the old aliases for calls made before the switch.

## When it is done

**Not before the monthly reset has been seen:** in step 0, or in "On 1 December" above, or, if step 9 showed a later reset date, once that date has been recorded as a finding. Until then this procedure is still in use, and so are the spec and the plan.

Then Claude, in a session in this repository, on a branch with a pull request:

1. Records the result in `docs/decisions.md`, "Tested in practice": the switch and its date, the recorded spend per vmodel from step 7, the title's cost from step 6, the alert test from step 10, and the reset (the "Still to see" line becomes its result, or the later date as a finding).
2. Deletes `scripts/remove-old-names.sh`, `tests/remove-old-names.bats` and the script's row in `scripts/README.md`, and updates any other doc that names the script.
3. Deletes the spec and the plan: `docs/superpowers/specs/2026-11-29-names-and-keys-design.md` and `docs/superpowers/plans/2026-11-29-names-and-keys.md`.
4. Updates `docs/roadmap.md`'s "Now": the switch is done.
5. Keeps this procedure and adds one line at its top, under the title: "Done on <date>; `scripts/remove-old-names.sh` has since been removed." After that it no longer reads as runnable.
