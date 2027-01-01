# User guide

The tasks done most often, one at a time, for the owner and an agent alike. Most are done in the configurator's page, `http://<host>:4020` (log in with `CONFIGURATOR_PASSWORD`); the few commands run in the repository on the host (`cd ~/code/rapid-selector`). First setup is in the [README](../README.md). This guide does not tour LiteLLM's admin UI or OpenRouter's dashboard beyond the step needed: [`docs/onboarding.md`](onboarding.md) does.

A home that ran on the older operator scripts switches with [`docs/test-procedures/configurator-first-setup.md`](test-procedures/configurator-first-setup.md); the scripts, and this guide as it was before the configurator, are in git's history.

**Every change is checked before it is saved.** A value that breaks a rule shows a red message under its field, saying what is wrong (for a budget, how much is left), and nothing is saved. A change to the models or the global budget is written to `config/gateway.yaml` at once, and the gateway reads it when it restarts: [Restart the gateway](#restart-the-gateway-after-a-change). Clients and the other budgets reach the gateway at once, with no restart.

## Restart the gateway after a change

**When:** the page shows the banner "Restart needed" (and the warning "Gateway restart needed").

After the first **Apply**, every save is applied at once: the configurator writes the gateway's file and updates LiteLLM's teams and keys. The gateway reads its file only when it starts, so several saves can share one restart.

Press **Copy command** and run it on the host:

```bash
./rapidselector.sh restart gateway
```

**You should see:** `rules: config/gateway.yaml was written by the configurator, which checked its rules`, then the restart. It gives the prompt back before the gateway is ready: after a few seconds `./rapidselector.sh ps` shows it `healthy`. Press **Run now** on the Status check tile: the banner goes away.

**Cost:** nothing. Calls made during the few seconds of the restart fail; clients retry or skip (README, "Calling a model").

## Check cost and balance

**When:** weekly, before a top-up, and whenever a model feels slow or a warning or alert arrives.

The configurator shows limits and problems, not spending. Its Status check runs every 15 minutes and warns, among other things, when the balance is below $10, a budget is above 80% spent, or the inference key is disabled ([the last section](#a-warning-in-the-configurator-or-a-grafana-alert)). For the figures themselves:

- **The balance, and the inference key's limit and usage:** OpenRouter's dashboard (Credits, and the key under API Keys). With the metrics endpoint on, Grafana shows them too.
- **What each team, client and model spent:** LiteLLM's admin UI, `http://<host>:4000/ui`, Usage and Virtual Keys.

**Cost:** nothing.

## Check that spend is recorded right

Nothing to run: the configurator compares every name's prices with OpenRouter's live list every hour, and each day, at 06:00 UTC, LiteLLM's recorded spend with OpenRouter's activity over the last 7 completed days. The Prices and spend tile says when each last ran; to run one now, use the API ([Use the API](#use-the-api): `POST /api/checks/prices/run` or `/api/checks/reconcile/run`). A price that changed shows as "Price changed on a host", with **Update price**; a day that does not match shows as "Spend differs from OpenRouter's". The reconciliation needs the management key; the price check does not.

**If it warns:** a small, one-off difference can come from a call that was cut off. A model that is off every day records the wrong price: look at its price warning, or at its endpoint on OpenRouter.

## Add a model@host name

**When:** to try a model, or the same model at another host. A model@host name can be called by clients in team `team-experiments` (such as `key-system-tests`), not by Open WebUI or production clients.

1. On the Models card, **Add model**. The left side lists OpenRouter's live models; search by name or provider.
2. Pick a model. The right side lists its endpoints, with their prices per million tokens and whether each can be picked, and why not (a host not allowed, no zero data retention, a price the gateway cannot record). Pick one.
3. **Use as:** "New model@host name (experiments)". The name is filled in from the model and the host; change it if you want (lowercase letters, digits, `-` and one `@`).
4. **Max tokens** and **Reasoning effort** (for a model that reasons): the defaults are the setting's output limit and the model's own effort. More effort means more output tokens, so more cost and time.
5. **Add model**, then [restart the gateway](#restart-the-gateway-after-a-change).
6. **Test** on its row: one tiny call, with its cost shown first.

**Before choosing a model for coding or agent work,** look at its endpoints on OpenRouter (`https://openrouter.ai/api/v1/endpoints/zdr` lists every endpoint with zero data retention) and check, besides the prices (`docs/decisions.md`, 2026-11-30): whether the host caches input (`supports_implicit_caching`) and what a cached read costs; tool calling (`supports_tool_choice`); `context_length` and `max_completion_tokens`; whether it reasons and its effort can be set; `quantization`; and reliability (`uptime_last_1d`, `throughput_last_30m`).

**Cost:** the test call, a fraction of a cent for a small model. A new model is something to flag before using it at length (`CLAUDE.md`).

## Point a virtual model at another model

**When:** a virtual model, such as `vmodel-simple-chat`, should use another model or host.

A virtual model needs no model@host name of its own: the picker lists OpenRouter's live models. Add a model@host name as well to try the model first, or to compare it by name with others (in the arena, in promptfoo, or in the findings, which are kept per model@host).

1. **Change model** on its row. The same picker opens, with this virtual model chosen under **Use as**.
2. Pick the model and endpoint, and the max tokens and effort, then **Next**.
3. The confirm step compares now and after: the prices and how many times dearer or cheaper, who calls it, and the rules it passes. A dearer model gets an amber warning that the budgets now buy fewer tokens.
4. **Change model**, then [restart the gateway](#restart-the-gateway-after-a-change), then **Test** on its row.

The virtual model keeps its name, so every client goes on calling it unchanged. The model it pointed to before stays as a model@host name, to compare or go back to; **Remove** it when you no longer want it.

**Open WebUI's titles** use `vmodel-simple-chat`, so it should stay the cheaper of Open WebUI's two virtual models; the configurator warns ("Open WebUI's title model") when it would not.

**Cost:** the test call. A day later, the reconciliation shows whether the new model's spend is recorded right.

## Try a new model in daily work

**When:** a new model looks promising, and you want to judge it on real tasks before a production client depends on it. The example is a coding agent on `vmodel-coding`, with `vmodel-coding-tryout` for the model on trial (`docs/decisions.md`, 2026-12-18).

1. **Once:** [add the virtual model](#add-or-remove-a-virtual-model) `vmodel-coding-tryout` and give it to the agent's client. If the agent keeps its own model list, add the name there too, and leave `vmodel-coding` as the default and for background calls.
2. **For each new model:** check its endpoints ([what to look at](#add-a-modelhost-name)), then [point](#point-a-virtual-model-at-another-model) `vmodel-coding-tryout` at it. If the agent sets its own context and output limits, check that they fit the new model and its max tokens.
3. Pick `vmodel-coding-tryout` in the agent for a few real tasks, and note what you see on the Insights tab, under the model@host, not the virtual model's name.
4. **If it is good enough:** point `vmodel-coding` at the same model and endpoint, with the same max tokens and reasoning effort as you tested. Check the agent's limits for `vmodel-coding` as well. The old model stays as a model@host name, to go back to.

**Cost:** real work at the new model's prices, from the same key budget as `vmodel-coding`: a dear model can use up the month's budget for both. Watch the client's spend during the first tasks.

## Change a model's max tokens or reasoning effort

**Edit** on its row. The model, host and prices stay; change those with **Change model** (a virtual model) or by adding a new model@host name. **Save**, then [restart the gateway](#restart-the-gateway-after-a-change).

## Add or remove a virtual model

**When:** a new kind of task needs its own stable name, or one you added is no longer used.

- **Add:** **Add model**, pick the model and endpoint, and under **Use as** choose "New virtual model"; the name is `vmodel-` followed by what you type. Then [restart the gateway](#restart-the-gateway-after-a-change), and give it to the clients that should call it (**Edit** on each client's row).
- **Remove:** **Remove** on its row, once no client may call it; the message names the clients that still do. The five default virtual models cannot be removed, only pointed elsewhere.
- Note the change in your home's notes, `config/notes.md`: a virtual model is part of the clients' contract.

## Add a client

**When:** something new calls the gateway: an app in a container, a Node-RED flow family of its own, an agent, a benchmark run. Every automated client gets its own key, cap, call limit per run and maximum input size (`CLAUDE.md`, principle 1; `docs/requirements.md`, programmatic access): the key gives the first two, and the client itself must keep the other two.

1. **New client** on the "Clients" card.
2. **Name:** lowercase letters, digits and `-`; the key is `key-<name>`.
3. **Team:** Production (virtual models only, for clients in daily use) or Experiments (every name, for tests and comparisons). In Production, pick the virtual models it may call, at least one; for its background calls and agents (titles, summaries, agents working on their own), include a model that fits what each task needs, strong or cheap.
4. **Budget** in USD a month, and its limits: requests and tokens (input plus output) a minute. The budget comes out of the team's; the field says how much is left.
5. **Create client.** The key is shown once: **Copy key**, store it where the client keeps it, often on another machine (its own settings, its `.env` with `chmod 600`, or secrets-service), then **I've stored it**. The configurator keeps no copy.
6. A first call with the key: first the cheapest virtual model the client may call, then one it may not. Run this on the gateway's host, in the rapid-selector folder, always through `./rapidselector.sh run-script` (never as `./scripts/try-key.sh`), and paste the key when it asks (nothing shows). The two names are examples: pick them from the client's list.
   ```bash
   ./rapidselector.sh run-script scripts/try-key.sh vmodel-simple-agent vmodel-coding
   ```
   This proves the key works at the gateway, not that the client's machine can reach the gateway: the client's own first call proves that.
7. Note in the home's own notes (`config/notes.md` or the home's own repository) what it does, its budget and limits, and what it promised: the model each background call or agent uses and why it fits the task, its cap on calls per run and its input bound, and no personal or work data.

**You should see:** a production client's column in the grid "Virtual models available to production keys", and every client's row under "All clients"; from `try-key.sh`, `HTTP 200` with a cost above zero for a name it may call, and `HTTP 401` (or `403`) with `cost none` for one it may not.

**Cost:** nothing until it calls; the first call a fraction of a cent.

## Change or remove a client

- **Edit** on its row changes its budget, limits and virtual models, at once, with the same checks as New client. Its name, team and key stay.
- **A new key** for a client: **Delete** it and create it again with the same name, then give the client the new key.
- **Delete** on its row (with a confirm dialog) removes the client and its key from the gateway; its calls fail from then on. Open WebUI and system-tests are built in and cannot be deleted.
- **A key the configurator does not know** (made in LiteLLM's admin UI, or by the older scripts) shows as "Unknown key in the gateway", with **Delete key**. It keeps working until you delete it.

## Change a budget

The limits must stay in this order (`CLAUDE.md`, principle 1), from the top down:

1. OpenRouter's balance (the most you can lose), and the inference key's monthly limit (in OpenRouter's dashboard), the actual monthly cap.
2. The gateway's global budget, no more than the key's limit.
3. The two team budgets, adding up to no more than the global budget.
4. The client budgets in a team, adding up to no more than the team's.

**Edit budgets** on the Budgets card changes the global and the team budgets; a client's budget is changed with **Edit** on its row. A value that breaks the order is refused under its field. A change to the global budget needs a [gateway restart](#restart-the-gateway-after-a-change); the others reach the gateway at once. The monthly reset comes up to about 10 minutes after 00:00 UTC on the 1st, not at midnight sharp. Raising a limit means more can be spent: flag it, and note it with the date and the reason in `config/notes.md`.

**Cost:** nothing by itself.

## Top up the balance

**When:** the configurator warns "Low balance" (below $10), or before a month you expect to spend more.

In OpenRouter's dashboard, buy credits (auto top-up stays off). Keep the balance small: it is the most you can lose. Note the top-up in `config/notes.md`.

**You should see:** after the next status check (or **Run now**), the warning gone.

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
```

Then **Test all virtual models** in the configurator. `update` pulls every image, but only the changed versions are new, rebuilds the configurator from the clone, and Compose recreates only the services whose version or settings changed. The others keep running; after a Postgres change, the gateway briefly loses its database.

**You should see:** the four services `healthy`, and every virtual model **Passed** in the smoke test.

**Cost:** the smoke test, under $0.01.

**If it fails:** `./rapidselector.sh logs <service>`. Going back depends on the service:

- **Postgres, a minor step** (17.11 to 17.12): put the old version line back and run `update` again.
- **Postgres, a major step** (17 to 18): not a version change alone. Each major version has its own data file format, and the new version refuses to start on the old files, so it needs an export and an import. Ask before trying one.
- **LiteLLM and Open WebUI:** each changes its own database when it starts. Putting the old version line back may work after a small step, but may not once the database has changed. The way back is then the backup, and restore is not yet written or tested, so ask before restoring ([next section](#back-up-and-restore)).

## Back up and restore

**When:** before an upgrade, and in any case nightly (with your backup integration).

The README's "Backups" section has the commands for a backup without an integration: the gateway's database, Open WebUI's data, the configurator's database and `config/`. Keep the secrets with the backups: without `LITELLM_SALT_KEY`, a restored database cannot read its stored provider keys.

**Restoring the databases is not yet written or tested** (`docs/roadmap.md`, parked options). Until it is, ask before restoring.

## Use the API

An agent, or a script of yours, can make every change the page makes, with the same checks, through the configurator's JSON API under `http://<host>:4020/api/`, with the password in an `Authorization: Bearer` header. Its reference is `http://<host>:4020/api/openapi.json`. The password is read from a file or variable on the agent's own machine: never paste it into a conversation. A refused change answers with a list of `{field, message}`, the same messages the page shows.

## A warning in the configurator, or a Grafana alert

Each warning has its own row on the Configuration page, newest first, and goes away once fixed. Without the management key, the checks that need it are skipped and their tiles say "Not set up": that is no warning.

| Warning | What it means | What to do |
|---|---|---|
| Gateway restart needed | `config/gateway.yaml` changed, and the gateway still runs the old one | [Restart the gateway](#restart-the-gateway-after-a-change) |
| Not fully applied | LiteLLM refused a change or could not be reached halfway; the configurator kept the change | **Apply again** once the gateway answers |
| Price changed on a host | A name's price differs from OpenRouter's live list, so spend is recorded wrong | **Update price**, then restart the gateway |
| Name no longer matches the live list | A name's endpoint is gone, or no longer has zero data retention | **Change model** (a virtual model) or **Remove** (a model@host name) |
| Unknown key in the gateway | A key in LiteLLM that the configurator did not make | **Delete key**, once nothing uses it |
| Low balance | The balance is below $10. OpenRouter then adds billing checks, so calls get slower and speed comparisons are unreliable | [Top up](#top-up-the-balance), or wait with speed comparisons |
| Inference key disabled | Every model call fails | If you disabled it, enable it when ready; if not, look at OpenRouter's dashboard first |
| Budget nearly spent | A team's or the global budget is above 80% spent; calls are refused once it is reached | Look at what spent it (LiteLLM's admin UI, Usage); [raise the budget](#change-a-budget) only deliberately |
| Budget resets not aligned, or Key limit not monthly | OpenRouter's key limit and the gateway's budgets no longer reset together on the 1st | Set the key's reset to monthly in OpenRouter's dashboard, then **Apply again** |
| Global budget and the key's limit | The global budget is above the inference key's monthly limit, or the limit could not be read to check it | Lower the global budget, or raise the key's limit |
| Inference key not found, or not unique | No key, or several, with the inference key's name in OpenRouter | Check the name under Settings against OpenRouter's API Keys page |
| Management key expiring | It expires within 30 days | Make a new read-only key (README, "First setup", step 1), put it in `.env` or secrets-service, `./rapidselector.sh up`, then delete the old key |
| A figure could not be read | The management key may not read that figure (for example a workspace key and the balance) | Make an organization-scoped, read-only key, as above |
| A check could not run | OpenRouter or the gateway could not be reached | Wait for the next run; if it lasts, look at `./rapidselector.sh logs configurator` |
| Spend differs from OpenRouter's | A day's recorded spend for a model differs by more than $0.05 or 5% | [Check that spend is recorded right](#check-that-spend-is-recorded-right) |
| Open WebUI's title model | `vmodel-simple-chat` is no longer the cheaper of Open WebUI's two virtual models | Point one of them elsewhere |

**Grafana alerts** (with the metrics endpoint on): a low balance, stale figures (the configurator's checks stopped: `./rapidselector.sh ps` and `logs configurator`), a day that does not reconcile, a price that no longer matches OpenRouter's (**Update price**, then restart the gateway), the management key expiring, and the gateway's own alerts (group `LLM`: a team budget nearly spent, failing calls, the gateway down, calls recorded at $0, database failures, refused keys). Each alert's description says what to do.
