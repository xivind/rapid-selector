# User guide

The tasks done most often, one at a time, for the owner and an agent alike. Run every command from the repository on the host (`cd ~/code/rapid-selector`), unless a section says otherwise. This home's own settings (models, vmodels, budgets) are in `config/` ([`config/README.md`](../config/README.md)): edit them on the host, or in a clone on another machine and copy them over with `scripts/copy-config.sh to`. Each script and its exit codes are described in [`scripts/README.md`](../scripts/README.md); first setup is in the [README](../README.md). This guide does not tour LiteLLM's admin UI or OpenRouter's dashboard beyond the step needed: [`docs/onboarding.md`](onboarding.md) does.

Exit codes, in short: `0` all well, `1` read the output, `2` a source could not be read, `3` a missing setting or secret, `4` secrets-service, `5` `restart gateway` refused.

## Check cost and balance

**When:** weekly, before a top-up, and whenever a model feels slow or an alert arrives.

```bash
./rapidselector.sh run-script scripts/status.sh
```

**You should see:** OpenRouter's balance; the inference key's limit, what is left and when it resets; its usage today, this week and this month; a forecast for the month; the gateway's global budget and each team's spend and reset date; the spend log's last 30 days; the management key's expiry. It ends with `No warnings.` (exit 0) or a list of warnings (exit 1, see [the last section](#a-warning-from-statussh-or-a-grafana-alert)). The balance and key figures should match OpenRouter's dashboard within a few cents.

Under "Gateway (LiteLLM)", two lines are about the global budget:

```
  Global budget            $0.00 of $32.00 spent, resets 2027-01-01
  Spend, last 30 days      $5.54 (the spend log, not a limit)
```

The first is the budget that blocks calls: its spend goes back to $0 on the 1st, with the teams'. The second is a trend: a rolling sum over the last 30 days, which never drops to zero on the 1st and is not compared with any limit.

**Cost:** nothing.

**Without the management key** (it is optional), `status.sh` exits 3 and says so: read the balance and the key's limit and usage in OpenRouter's dashboard instead, and the budgets in LiteLLM's admin UI ([`scripts/README.md`](../scripts/README.md#without-the-management-key)).

**If it fails:** exit 2 names the source that could not be read. `management key rejected (expired?)` means the management key has expired or is wrong: make a new one ([below](#a-warning-from-statussh-or-a-grafana-alert)). The gateway not answering: `./rapidselector.sh ps` and `./rapidselector.sh logs gateway`.

## The monthly check

**When:** once a month, and a day after any model change.

```bash
./rapidselector.sh run-script scripts/reconcile.sh --days 30
./rapidselector.sh run-script scripts/check-prices.sh
```

Without `--days`, `reconcile.sh` looks at the last 7 completed UTC days. Today is never included: OpenRouter reports only completed days. Without the management key, `reconcile.sh` does not run (exit 3), and only `check-prices.sh` is left of this check; comparing LiteLLM's usage with OpenRouter's activity page by hand is then the only reconciliation.

**You should see:** from `reconcile.sh`, a table of day, model, the gateway's recorded spend, OpenRouter's charge and the difference, a total per day, and `Nothing flagged.` (exit 0). Names that share a model (such as `vmodel-simple-chat` and `gpt-oss-120b@deepinfra`) are one line, because LiteLLM's daily table merges them. From `check-prices.sh`, `rules ok: <n> entries` and one `ok` line per entry (exit 0).

**Cost:** nothing.

**If it fails:** a line marked `!` (exit 1) is off by more than $0.05 or 5% of OpenRouter's figure. Small, one-off differences can come from a call that was cut off; a model that is off every day records the wrong price: check it with `check-prices.sh` and fix its price ([below](#point-a-vmodel-at-another-model)). A `FAIL` line from `check-prices.sh` (exit 1) names the entry and what changed, usually a host's new price or cache price: update the price in `config/gateway.yaml` the same way. Exit 2 from `check-prices.sh`: OpenRouter's list could not be read; try again later.

## Add a model or an experiment name

**When:** to try a model, or the same model at another host. Experiment names have the form `model@host` and can be called by the system tests' key (`key-system-tests`), not by Open WebUI, Node-RED or opencode.

1. In `config/gateway.yaml`, copy an entry with `rapidselector_kind: experiment` and change its name, `model`, its prices, `max_tokens`, and the host tag in both `order` and `only` (e.g. `"deepinfra/fp8"`). The prices are the pinned endpoint's, from `https://openrouter.ai/api/v1/endpoints/zdr`, in USD per token: `input_cost_per_token` (`pricing.prompt`), `output_cost_per_token` (`pricing.completion`) and, if the endpoint caches (`supports_implicit_caching`), `cache_read_input_token_cost` (`pricing.input_cache_read`); leave the cache price out if it does not. The gateway records spend at these prices, not at what OpenRouter charges, so a wrong or missing price makes the budgets count wrong (`docs/decisions.md`, 2026-12-01). The host must be one of the account's allowed providers (`ALLOWED_HOSTS` in `config/home.env`). Set `reasoning: true` for a reasoning model, and give it a larger `max_tokens`.
2. Check it, and fix every `FAIL` line:
   ```bash
   scripts/check-prices.sh
   ```
3. Only if you edit on another machine: copy it to the host (it asks for `user@host` and the SSH password, and refuses a broken rule). No commit is needed: `config/` is this home's own and ignored by git.
   ```bash
   scripts/copy-config.sh to
   ```
   Then on the host:
   ```bash
   ./rapidselector.sh restart gateway
   ./rapidselector.sh run-script scripts/setup-keys.sh
   ```
   `restart gateway` gives the prompt back before the gateway is ready: wait a few seconds, until `./rapidselector.sh ps` shows it `healthy`, or the next command fails with `Failed to connect`. `setup-keys.sh` gives team `team-experiments` (and so `key-system-tests`) the new name.
4. One call to it, which costs a little real money (a fraction of a cent for a small model):
   ```bash
   ./rapidselector.sh run-script scripts/smoke-test.sh --name <name>
   ```

**You should see:** `restart gateway` prints `rules ok: <n> entries` and restarts; the smoke test prints the name with `200` and a cost above zero, and ends with `OK`; LiteLLM's Models page lists the name. Open WebUI does not: its key may call only the two chat vmodels.

**Cost:** the smoke test call. A new model is something to flag before using it at length (`CLAUDE.md`).

**If it fails:** `restart gateway` exits 5 with a `FAIL` line naming the entry and the rule: fix it in `config/` where you edit it (and copy it again if that is another machine), then restart. If you edit on another machine, a fix made on the host is overwritten by the next copy. A smoke test with cost 0 means a price is missing. The level 1 tests use the example config (`config/gateway.example.yaml`), so a change to your own needs no test change.

## Point a vmodel at another model

**When:** a vmodel (an entry with `rapidselector_kind: vmodel`, such as `vmodel-simple-chat`) should use another model or host, or its host changed its price. A client's background calls use the cheapest model its key may call: for Open WebUI, `vmodel-simple-chat` must stay the cheaper of its two vmodels, because its titles use it.

Edit that vmodel's entry in `config/gateway.yaml` (model, prices with the cache price as in step 1, `max_tokens`, the tag in `order` and `only`), then follow steps 2 to 4 above, with `--name <vmodel>` for the smoke test. The vmodel keeps its name, so Node-RED and every other client go on calling it unchanged; `setup-keys.sh` is only needed if a name was added or removed.

**Before choosing a model for coding or agent work,** look up its endpoints (`https://openrouter.ai/api/v1/endpoints/zdr` lists every endpoint with zero data retention, with these fields) and check, besides the prices (`docs/decisions.md`, 2026-11-30):

- **The cache:** whether the host caches input on its own (`supports_implicit_caching`) and what a cached read costs (`pricing.input_cache_read`), which goes in the entry as `cache_read_input_token_cost`. An agent's bill is mostly cached input.
- **Tool calling:** `supports_tool_choice`, with `auto`, `required` and `function`.
- **Size:** `context_length` and `max_completion_tokens`.
- **Reasoning:** whether it reasons, and whether its effort can be set (`supported_parameters`).
- **Quantization:** `quantization` (fp8, fp4 and so on); stronger compression can cost quality.
- **Reliability:** `uptime_last_1d` and `throughput_last_30m`.

**Cost and failures:** as above. A day later, `reconcile.sh --days 1` shows whether the new model's spend is recorded correctly.

## Add, rename or remove a vmodel

**When:** a new kind of task needs its own stable name, or a vmodel is no longer used. The five vmodels (`vmodel-simple-agent`, `vmodel-advanced-agent`, `vmodel-simple-chat`, `vmodel-advanced-chat` and `vmodel-coding`) are the contract with the clients: renaming or removing one is a change to this repository, not only to your `config/`.

- **Add:** a new entry with `rapidselector_kind: vmodel`, then steps 2 to 4 above. `setup-keys.sh` adds it to team `team-production` by itself. A key may call it only once it is added to that key's list in `scripts/setup-keys.sh` (`MODELS_OPEN_WEBUI`, `MODELS_NODE_RED` or `MODELS_OPENCODE`), or, for your own apps, to `APP_<APP>_MODELS` in `config/home.env`.
- **Rename or remove:** every client that calls the old name gets an error from the moment the gateway restarts. First find who calls it: Grafana's LLM dashboard, which counts per name, or LiteLLM's Logs page, one row per call (not the admin UI's usage view, which merges names sharing a model id); in Node-RED, every flow that calls it. Change them all at the same time as the gateway, or add the new name first, move the clients, and remove the old name last. Then run `setup-keys.sh`, which takes the old name off the keys' lists.
- `vmodel-simple-chat` is also Open WebUI's title model (`docker-compose.yml`), and a removed or renamed vmodel is refused by the rules check, `restart gateway` and `setup-keys.sh`.
- Note the change in your home's notes, `config/notes.md` (a vmodel is part of the clients' contract).

**Cost:** the smoke test call.

## Add a key for your own app

**When:** an app of your own (an app in a container, a Node-RED flow family of its own, an agent) needs to call the gateway. Every automated client gets its own key, cap, call limit per run and maximum input size (`CLAUDE.md`, principle 1; `docs/requirements.md`, programmatic access): the key gives the first two, and the app itself must keep the other two. The app lives in your `config/`, so this is no change to the repository ([`config/README.md`](../config/README.md), "Your own apps"). In the commands below, `<app>` is its name in lowercase letters, digits and `-` (for example `les-causeurs`), and `<APP>` the same in upper case with `-` as `_` (`LES_CAUSEURS`).

1. **Its secret,** `KEY_<APP>`: a new value made on the host (`echo "sk-$(openssl rand -hex 24)"`), added to `.env`, or as a field of the secret `rapidselector` in secrets-service. secrets-service replaces the whole secret on every write and never shows a stored value, so read the secret with the client token, add the field, check that every other field is unchanged, write it back and read it back again; never retype the other values, and `LITELLM_SALT_KEY` must not change. Never paste the value into a conversation.
2. **Its lines in `config/home.env`:** its name added to `APP_KEYS` (separated by spaces), and its four settings, as in the commented example in `config/home.example.env`:
   ```
   APP_KEYS=<app>
   APP_<APP>_BUDGET=1
   APP_<APP>_MODELS=vmodel-simple-agent vmodel-simple-chat
   APP_<APP>_RPM=120
   APP_<APP>_TPM=1000000
   ```
   The budget comes out of `team-production`'s: lower another key's budget, or raise the team's within the global budget ([Change a budget](#change-a-budget)). The models are the vmodels its key may call, vmodels only; a vmodel added later reaches the app only when you add it here.
3. **The rules check:**
   ```bash
   scripts/check-prices.sh --rules-only
   ```
   (and `scripts/copy-config.sh to` if you edit on another machine).
4. **On the host, the key:**
   ```bash
   ./rapidselector.sh run-script scripts/setup-keys.sh
   ```
5. **A first call** with the app's key, on the cheapest vmodel in its list (here `vmodel-simple-agent`); it prints the HTTP status and the recorded cost, never the key:
   ```bash
   ./rapidselector.sh run-script bash -c 'printf "Authorization: Bearer %s\n" "$KEY_<APP>" | curl -s -H @- -H "Content-Type: application/json" -o /dev/null -w "%{http_code} cost %header{x-litellm-response-cost}\n" -d "{\"model\": \"vmodel-simple-agent\", \"max_tokens\": 16, \"messages\": [{\"role\": \"user\", \"content\": \"hi\"}]}" "http://$RAPIDSELECTOR_LAN_ADDRESS:$GATEWAY_PORT/v1/chat/completions"' | sed -E "s/sk-[A-Za-z0-9_-]+/sk-REDACTED/g"
   ```
6. Give the app its key straight from `.env` or secrets-service, and note in `config/notes.md` what it does, its budget and limits, and what it promised: its utility calls (titles, summaries) on the cheapest vmodel its key may call, its cap on calls per run and its input bound, and no personal or work data.

**You should see:** `rules ok: <n> entries`; `setup-keys.sh`'s summary with a row `key-<app>`, team `team-production`, your budget, `30d`, the number of vmodels and your limits, and no `unknown key` line; the call prints `200` and a cost above zero. A missing secret stops `setup-keys.sh` with exit 3 and `missing value for KEY_<APP>`, before anything is changed.

**Cost:** nothing until the app calls; the first call a fraction of a cent.

**To take an app away:** remove it from `APP_KEYS`. Its key keeps working until you delete it in LiteLLM's admin UI (**Virtual Keys**); until then `setup-keys.sh` lists it as `unknown key in team-production`. Then remove its `APP_<APP>_*` lines and its secret.

## Add a key for a new client

**When:** a new built-in client, one that every home would use like Open WebUI, Node-RED and opencode, needs to call the gateway; an app of your own is [the section above](#add-a-key-for-your-own-app). One client has one key at a time: a second client doing the same job gets its own key, and a key gets a new value when the product behind it changes. Every automated client gets its own key, cap, call limit per run and maximum input size (`CLAUDE.md`, principle 1; `docs/requirements.md`, programmatic access).

This is a change to the repository, not a command: a new secret name (`KEY_<CLIENT>`) in `scripts/lib.sh`'s list and in `.env.example`, a new `ensure_key` line in `scripts/setup-keys.sh` in team `team-production` with its rate limit and the list of vmodels it may call, its budget as a new name in `RAPIDSELECTOR_HOME_SETTINGS` (`scripts/lib.sh`), `config/home.example.env` and your `config/home.env`, and the value in `.env` or secrets-service (`echo "sk-$(openssl rand -hex 24)"`). secrets-service replaces the whole secret on every write and never shows a stored value, so read the secret with the client token, add the field, check that every other field is unchanged, write it back and read it back again; never retype the other values, and `LITELLM_SALT_KEY` must not change. Its budget comes out of `team-production`'s, so check the order of limits ([next section](#change-a-budget)). Record the client, its key and its budget in `docs/decisions.md`. Then, on the host, `git pull` and `./rapidselector.sh run-script scripts/setup-keys.sh`; the new row appears in its summary.

**Cost:** nothing until the client calls.

## Change a budget

**When:** a team or key needs more or less.

The limits must stay in this order (`CLAUDE.md`, principle 1), from the top down:

1. OpenRouter's balance (the most you can lose), and the inference key's monthly limit (in OpenRouter's dashboard), the actual monthly cap.
2. LiteLLM's global budget (`max_budget` under `litellm_settings` in `config/gateway.yaml`), below the key limit.
3. The team budgets (`BUDGET_TEAM_PRODUCTION` and `BUDGET_TEAM_EXPERIMENTS` in `config/home.env`), adding up to no more than the global budget. The rules check refuses a sum above it.
4. The key budgets inside a team, adding up to no more than their team's: in `team-production` `BUDGET_KEY_OPEN_WEBUI`, `BUDGET_KEY_NODE_RED`, `BUDGET_KEY_OPENCODE` and each of your apps' `APP_<APP>_BUDGET`, in `team-experiments` `BUDGET_KEY_SYSTEM_TESTS` (all in `config/home.env`). The rules check refuses a sum above the team's budget (since 2026-12-05).

Change the value in `config/`, run `scripts/check-prices.sh --rules-only` (and `scripts/copy-config.sh to` if you edit on another machine), then on the host either `./rapidselector.sh run-script scripts/setup-keys.sh` (teams and keys) or `./rapidselector.sh restart gateway` (the global budget). Raising a limit means more can be spent: flag it, and note it with the date and the reason in your home's own notes (`config/notes.md`).

**You should see:** `setup-keys.sh`'s summary with the new figure; `status.sh` with the new budget.

**Cost:** nothing by itself.

## Top up the balance

**When:** `status.sh` warns that the balance is below $10, or before a month you expect to spend more.

First `status.sh`, to see the balance and the month's forecast. Then in OpenRouter's dashboard, buy credits (auto top-up stays off). Keep the balance small: it is the most you can lose. Note the top-up in your home's own notes (`config/notes.md`).

**You should see:** `status.sh` with the new balance, and the balance warning gone.

**Cost:** the amount you buy, plus OpenRouter's fee.

## Stop all spending

**When:** something is spending that should not be, and you want it stopped now.

The steps are kept in one place, on the README's front page, so they are quick to find: [README, "Stopping all spending"](../README.md#stopping-all-spending-manual-kill-switch). Everything at once, without the dashboard, or one client only.

## Update one image, or several

**When:** a new release of LiteLLM, Open WebUI or Postgres is wanted, for example after Open WebUI's notice of a new version.

Find the newest version. Each command runs on any machine, needs no secret and costs nothing; the versions shown were the newest on 2026-11-13.

Open WebUI prints `"tag_name":"v0.13.3"`; write `ghcr.io/open-webui/open-webui:v0.13.3-slim` (keep `-slim`):

```bash
curl -s https://api.github.com/repos/open-webui/open-webui/releases/latest | grep -o '"tag_name": *"[^"]*"'
```

LiteLLM prints `"tag_name":"v1.109.1"`; write `ghcr.io/berriai/litellm-database:v1.109.1`:

```bash
curl -s https://api.github.com/repos/BerriAI/litellm/releases/latest | grep -o '"tag_name": *"[^"]*"'
```

Postgres prints `"name":"17.12-alpine"`; write `postgres:17.12-alpine`:

```bash
curl -s "https://hub.docker.com/v2/repositories/library/postgres/tags?name=17.&page_size=100" | grep -oE '"name":"17\.[0-9]+-alpine"' | sort -uV | tail -1
```

The Postgres command looks only within version 17, on purpose (see "If it fails").

Read the release notes ([Open WebUI](https://github.com/open-webui/open-webui/releases), [LiteLLM](https://github.com/BerriAI/litellm/releases), Postgres at `https://www.postgresql.org/docs/release/<version>/`, e.g. `17.12`), and take a backup ([next section](#back-up-and-restore)). Change only the version lines you want in `docker-compose.yml` (never `latest`). For Postgres, the same image name is also in the README's backup command ("Backups"): change it there too. Check that the `chat` line still ends in `-slim` (the arm64 check does not catch a missing `-slim`, since the full image exists too).

In the cloud sandbox, where Docker runs, check that the images exist for the Pi with `tests/check-arm64.sh`. If it finds no LiteLLM image for the newest release, take the next one down on [LiteLLM's releases page](https://github.com/BerriAI/litellm/releases). Then run the level 1 tests there, commit and push. On the host:

```bash
git pull
./rapidselector.sh update
./rapidselector.sh ps
./rapidselector.sh run-script scripts/smoke-test.sh
```

`update` pulls every image, but only the changed versions are new, and Compose recreates only the services whose version or settings changed. The others keep running; after a Postgres change, the gateway briefly loses its database.

**You should see:** the three services `healthy`, and the smoke test ending with `OK`.

**Cost:** the smoke test, under $0.01.

**If it fails:** `./rapidselector.sh logs <service>`. Going back depends on the service:

- **Postgres, a minor step** (17.11 to 17.12): put the old version line back and run `update` again.
- **Postgres, a major step** (17 to 18): not a version change alone. Each major version has its own data file format, and the new version refuses to start on the old files, so it needs an export and an import. Ask before trying one.
- **LiteLLM and Open WebUI:** each changes its own database when it starts. Putting the old version line back may work after a small step, but may not once the database has changed. The way back is then the backup, and restore is not yet written or tested, so ask before restoring ([next section](#back-up-and-restore)).

## Back up and restore

**When:** before an upgrade, and in any case nightly (with the owner's backup integration).

The README's "Backups" section has the commands for a backup without the integration. Keep the secrets with the backups: without `LITELLM_SALT_KEY`, a restored database cannot read its stored provider keys.

**Restore is not yet written or tested** (`docs/roadmap.md`, parked options). Until it is, ask before restoring.

## A warning from `status.sh` or a Grafana alert

| Warning or alert | What it means | What to do |
|---|---|---|
| Balance below $10 (`status.sh`, or the Grafana alert) | Little credit left. OpenRouter then adds billing checks, so calls get slower and speed comparisons are unreliable | [Top up](#top-up-the-balance), or wait with speed comparisons |
| The inference key is disabled | Every model call fails | If you disabled it, enable it when ready; if not, look at OpenRouter's dashboard first |
| A budget above 80% spent | The global budget (its "spent" figure, not the 30 days) or a team's is close to its limit; calls are refused once it is reached | Look at what spent it (LiteLLM's admin UI, Usage); [raise the budget](#change-a-budget) only deliberately |
| A team or the global budget resets on another day, or the key's limit does not reset monthly | OpenRouter's key limit and LiteLLM's budgets no longer reset together on the 1st | Check the key's reset in OpenRouter's dashboard (monthly), then run `setup-keys.sh` |
| The management key expires within 30 days, or has expired (`status.sh`, or the Grafana alert) | `status.sh` and `reconcile.sh` will stop working (exit 2) | Make a new management key in OpenRouter's dashboard with a one-year expiry; put it in secrets-service or `.env` (`OPENROUTER_MANAGEMENT_KEY`) and its date in `.env` (`OPENROUTER_MANAGEMENT_KEY_EXPIRES_AT`); delete the old key |
| A day does not reconcile (`reconcile.sh`, or the Grafana alert) | A model's recorded spend differs from what OpenRouter charged | [The monthly check](#the-monthly-check), "If it fails" |
| Cost figures stale (Grafana) | `write-metrics.sh` has not updated `status.sh`'s or `reconcile.sh`'s figures for over 3 hours | Run `status.sh` by hand to see why; check the cron line and `journalctl -t rapidselector-metrics` |
| Gateway alerts (Grafana, group `LLM`) | A team budget nearly spent, failing calls, the gateway down, calls recorded without spend or at $0, database failures, or refused keys, as set up in phase 0 | Each alert's description says what to do |
