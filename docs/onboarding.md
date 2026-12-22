# Onboarding: LiteLLM's admin UI and OpenRouter's dashboard

A guided tour of the two web pages that sit beside rapid-selector's own tools: what each shows, what to look for, and what to leave alone. Do it in order, one step at a time. Checked against both sites' docs on 2026-11-10 (`docs/provider-facts.md`); Part 1 walked through with the owner on the real stack (LiteLLM v1.106.6) the same day, Parts 2 and 3 on 2026-11-11, and corrected where reality differs from the docs.

**The one rule:** look here, change elsewhere. Budgets, keys and models are set in the configurator, which writes `config/gateway.yaml` and LiteLLM's teams and keys, and its next change puts back whatever was changed by hand. OpenRouter's settings are the exception: they live only in its dashboard, and every change there is noted in your home's notes, `config/notes.md`.

**What the pages add to the configurator:** its status check and reconciliation give the money on one screen, and Grafana alerts on them. The pages show the detail: single calls, single keys, and OpenRouter's own view of each request.

## Part 1: LiteLLM's admin UI

At `http://<host>:4000/ui` (the gateway's address, README "What runs").

### L1. Log in

- **Where:** the login page; afterwards you land on a home page. User `admin`, password `LITELLM_UI_PASSWORD`, which you read where your secrets are kept (`.env`, or the secret store). Never paste it anywhere else.
- **Look for:** a yellow warning about "Environment-credential login" (it can be closed). It means anyone with that one shared password is a full admin. Here that is you, on the LAN, with a long random password, so it is accepted for now (finding 41 in `docs/decisions.md`). The fix LiteLLM suggests, a personal admin account and `disable_env_credential_login: true`, locks the UI if done in the wrong order; it stays a separate decision.
- **Good to know:** each login creates a hidden session key for the UI, valid for 24 hours with a $1 budget, which no key list shows (`provider-facts.md`). More than 10 wrong passwords in a minute lock you out for 5 minutes.
- **Don't change:** anything under **Internal Users** or **Settings**.

### L2. Usage

- **Where:** **Usage** in the menu, global view.
- **Look for:** spend, requests and tokens per day, per key and per model. The month's total, from the 1st, should match the global budget's spend in the configurator; the spend log's last 30 days are a rolling window and differ from it except late in a 30-day month.
- **Known limit:** names that share an OpenRouter model id are merged into one row, for example `vmodel-simple-chat`, `gpt-oss-120b@deepinfra` and `gpt-oss-120b@coreweave` are all `openai/gpt-oss-120b`. Totals and per-key figures are right; per name they are not (`provider-facts.md`). Grafana's LLM dashboard counts per name correctly.
- **Don't change:** nothing to change here.

### L3. Virtual Keys

- **Where:** **Virtual Keys**.
- **Look for:** `key-open-webui` and `key-system-tests`, and a `key-<name>` for each client you made in the configurator, each with its team, budget, spend and the names it may call: `key-open-webui` the two chat vmodels, a production client the vmodels you picked, `key-system-tests` every name. L1's session key does not show.
- **The one thing to do here:** **block** a key to stop one client and keep the others running (README, "Stopping all spending"). Unblock it the same way.
- **Don't change:** budgets, models, limits or routes. The configurator is the source of truth: an edit here works until its next change, which silently puts it back. Change it in the configurator instead (user guide, "Change a budget").

### L4. Teams

- **Where:** **Teams**.
- **Look for:** `team-production` and `team-experiments` with the budgets set in the configurator, and their spend. They add up to no more than the global budget (`max_budget` in `config/gateway.yaml`). The page shows the budget's length, `30d`, not the next reset; the configurator shows that (the 1st of next month).
- **Don't change:** the same as keys: the configurator owns them.

### L5. Models

- **Where:** **Models + Endpoints**, All Models.
- **Look for:** the names in `config/gateway.yaml`, each with a **config** badge and "Defined in config" as creator, and their prices and host pins. No edit option: LiteLLM never edits models from the file, and our `store_model_in_db: false` turns off models in the database.
- **Don't change:** you can't: models from `config.yaml` are read-only here, and **Add model** fails, since `store_model_in_db` is off. A new model goes through the configurator and `./rapidselector.sh restart gateway` (user guide, "Add a model@host name").

### L6. Logs

- **Where:** **Logs**.
- **Look for:** one row per call: time, key, model, status, tokens and cost. A failed call shows its error here first. Kept for 90 days.
- **Content is not stored:** only these facts about each call, not what was asked or answered. That is LiteLLM's default.
- **Storing content is locked off:** the switch "Store Prompts in Spend Logs" lives in **Admin Settings, "Logging Settings"** (not on the Logs page in v1.106.6). Since 2026-11-10, `config.yaml` declares `store_prompts_in_spend_logs: false`, so the file owns the setting and the switch is ignored (the gateway reports `"source": "config"`). Leave it off all the same.

## Part 2: OpenRouter's dashboard

At openrouter.ai, signed in.

### O1. Credits

- **Where:** **Credits**.
- **Look for:** the balance, which should match the configurator's; auto top-up **off**, and no saved card.
- **Good to know:** a purchase can be refunded within 24 hours; OpenRouter may expire credit unused for a year. Both are reasons to keep the balance small (`CLAUDE.md`, principle 1).
- **Don't change:** never turn on auto top-up. A top-up is a decision of your own: note it where you keep your home's notes.

### O2. Keys

- **Where:** **Keys**, under **Workspace** in the menu (OpenRouter's docs still point to `/settings/keys`).
- **Look for:** `rapidselector-gateway`, the gateway's only inference key: its monthly limit and reset, and its usage.
- **The one thing to do here:** **disable** it to stop all spending at once, the fast stop (README, "Stopping all spending"). Enable it again the same way; for a few seconds after that, the gateway may still answer 429 while it cools down.
- **Don't change:** the limit without a decision of your own, noted in your home's notes, and never delete the key: its value lives with your secrets, and a new key means a new value there.

### O3. Management keys

- **Where:** **Settings, Management keys**, a list of its own.
- **Look for:** `rapidselector-configurator`, **Read only**, with its expiry (README, step 1); the configurator warns 30 days before.
- **Don't change:** its access level: a key that can write could create and delete keys, and the configurator must never hold one. A new one always gets an expiry, entered in the configurator's settings.

### O4. Activity

- **Where:** **Activity**.
- **Look for:** usage per day, filterable by model, provider and key. This is the other side of the configurator's reconciliation: a day it flags is the day to look at here.
- **Good to know:** the filters also list routers (Auto Router, Auto Code, Jev Router). A router picks the model for a call that names it as its model. None of the gateway's names is a router, so rapid-selector uses none (`provider-facts.md`).

### O5. Privacy and providers

- **Where:** **Settings, Privacy**, and **Observability** in the workspace settings.
- **Look for:**
  - zero data retention on for every group, with "ZDR only" under "All other models" and "Google";
  - under "Data Training", all four switches **off**: paid endpoints that train on request data, free endpoints that train on it, free endpoints that publish prompts, and "Allow 1% data discount in workspaces", the account's master switch for OpenRouter using inputs and outputs (each workspace would consent separately on top);
  - "Private Input & Output Logging" under Observability **off**;
  - allowed providers: the same as the allowed hosts in the configurator's settings.
- **Don't change:** any of it without a decision of your own, noted with its reason in your home's notes (a host without zero data retention needs an explicit one, `CLAUDE.md` principle 4). A new provider also means new allowlist entries and the allowed hosts in the configurator's settings.

### O6. Account security

- **Where:** **Account, User, Security**.
- **Look for:** two-factor authentication **on** (turned on 2026-11-11). If you sign in with Google or GitHub, the second factor belongs on that account too.

## Part 3: rehearse adding and removing a model

Do it once, with a real new model, so the steps are known before they are needed. Pick a model new to your gateway, checked in OpenRouter's lists on the day, not from memory.

### R1. Pick it

- **Check first:** the model and host are not already in `config/gateway.yaml` under another name (the first pick on 2026-11-11 turned out to be what `summarise` pointed at), and the model is on OpenRouter with an endpoint at one of your allowed providers that has zero data retention, not in the flex tier and without Safety Retention, and its prices at that host (input, output and, if the endpoint caches, cache read). If none qualifies, pick another model; another provider is a decision of its own.
- **Cost, flagged before anything runs:** the smoke test's one call to it, a fraction of a cent for a small model, and nothing more: experiment names cannot be called from Open WebUI.

### R2. Add it

Follow the user guide, "Add a model@host name": **Add model** in the configurator, then on the host `./rapidselector.sh restart gateway`, and **Test** on its row, one call. Then see it on LiteLLM's Models page (one name more; Open WebUI does not show it, as its key may call only the two chat vmodels) and, after a call, Grafana's LLM dashboard.

### R3. Remove it

The reverse: **Remove** on its row in the configurator (which takes the name off the keys' lists), then `restart gateway`. Then confirm it is gone from LiteLLM's Models page and from the configurator's list. Its past spend stays in the usage and logs.


## Where each change is made

| To change | Where |
|---|---|
| A key's or team's budget, a key's names or rate limit | the configurator (user guide) |
| A model, its price or host | the configurator, then `./rapidselector.sh restart gateway` (user guide) |
| The monthly cap | the inference key's limit in OpenRouter (O2), noted in your home's notes |
| Stop one client | block its key (L3) |
| Stop everything | disable the inference key (O2), or `docker stop rapidselector-gateway` |
| Privacy, providers, top-up | OpenRouter's settings (O1, O5), noted in your home's notes |
