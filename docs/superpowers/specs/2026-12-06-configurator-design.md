# rapidselector-configurator: design

A container that owns rapid-selector's configuration: models, clients and their keys, budgets and settings, checked against fixed rules, with a web page and a JSON API. It replaces the operator scripts and the hand-edited `config/home.env`. Designed with the owner on 2026-12-05 and 2026-12-06. The mockups were drawn on the owner's private canvas; their sources are copied beside this document in `2026-12-06-configurator-mockups/` (`Main.dc.html` is the Configuration page, then `AddModel`, `ChangeModel`, `EditModel`, `NewClient`, `NewClientKey`, `Login`, `Favicon`). They are readable HTML with the layout, wording and example data in the markup and the `renderVals()` blocks; they need the canvas runtime to render, so read them, don't open them. They are deleted with this document.

**The mockups are the specification of the look, not inspiration** (owner, 2026-12-06). The built pages and dialogs must look exactly like them: layout, order, colours, type, spacing, corner radii, badges, icons and wording. Where this document changed something after they were drawn, the document wins and the change is made in the same style; nothing else departs from them. Reviewing the built pages against the mockups, side by side, is part of verifying the work.

## Why

Changing anything today means editing two files by hand, running scripts in the right order on the host, and sometimes a cloud run, even for a small change. The settings names had drifted apart (`BUDGET_KEY_<NAME>` against `APP_<APP>_BUDGET`), and the setup leaned on the owner's own integrations. Model changes are expected at least weekly, so this is the part that most needs to be easy and safe. The owner's words: "We can do better, together."

What success looks like:
- A model change is: **Change model**, pick, confirm, restart the gateway. Nothing else.
- Every rule is enforced at the moment of the change, with a message on the field, before anything is saved.
- Another home can set it up with only Docker and `.env`; secrets-service stays optional, as everywhere.
- The same actions work from the page and from the API, so an agent can make a change with the owner's password without the owner pasting it.

## Goals, non-goals, anti-goals

**Goals**
- Everything the scripts do today, in one container: keys and teams, budgets, models, the rules check, status, reconciliation, the smoke test, and Prometheus figures (replacing the cron job).
- One place for the configuration (SQLite), from which `config/gateway.yaml` is generated and LiteLLM is kept matching.
- A page that shows the configuration and any problems at a glance, with the actions to change it. Visually calm, dark, intuitive.
- A JSON API with the same actions and the same checks.
- Very good test coverage, with tests that run on a machine with Python and no Docker.

**Non-goals**
- Showing spending, usage or trends. That is Grafana's and LiteLLM's admin UI's job. The page shows limits, not spending.
- Changing the rules from the page. They are fixed in code.
- Restarting containers. The owner runs the restart.
- Several users, roles or accounts.
- Benchmarks and the arena (phase 2), local inference (phase 4), the Docs tab's content (later; a placeholder now).

**Anti-goals** (would make it a failure even if it works)
- A write-capable OpenRouter management key in the container.
- Any part of the running stack (gateway, Open WebUI, clients) depending on the configurator at run time.
- Rules checked in the browser and on the server separately, so they can drift.
- Coupling to the owner's home: secrets-service, a backup integration, Prometheus and Grafana stay optional.

## Approaches considered

1. **Keep the scripts and the files, polish them.** Cheapest, but keeps the core problem: many steps, two files, an order to remember, and rules checked after the fact. Rejected by the owner.
2. **A page on top of the scripts.** Re-presents what exists and keeps the files as the truth. Close to the "tower" idea dropped on 2026-11-08: it adds a service without removing the steps underneath.
3. **A configurator that is the source of truth (chosen).** SQLite holds the configuration, the rules run in one place before every change, the gateway's file is generated, and LiteLLM is kept matching through its API. More to build, but it removes the scripts, the hand-edited files and the drift between them.

Within 3, the gateway change is applied by **writing `config/gateway.yaml` and showing a restart banner** (owner, option A), not by the container restarting the gateway, which would need Docker's control socket.

## Principles

1. **Three layers: presentation, logic, storage.** Presentation is the pages, the JSON API and the timed checks. Logic is the service layer with the rules and the clients for LiteLLM and OpenRouter. Storage is the peewee models. Each layer talks only to the one below. A page never decides anything.
2. **Rules are written once, on the server.** Field checks included: htmx sends a field's value, and the server answers with the field's message or nothing. The browser holds no rules. The API runs the same checks.
3. **The database is the source of truth.** `config/gateway.yaml` is generated from it and not edited by hand. LiteLLM's teams, keys and budgets are kept matching it. Anything that differs shows as a warning.
4. **Other services only through their APIs,** one small client module each (LiteLLM, OpenRouter). Never LiteLLM's Postgres (as `CLAUDE.md` already says).
5. **Storage only through the ORM.** Schema changes through peewee's migration tools. The one exception lives outside our code: a backup reads the file with SQLite's own backup command and never writes.
6. **Secrets never go in the database.** Start-up secrets come from the environment; a client's key is shown once and never stored; the write-capable management key stays out.
7. **One password, no user.**
8. **Development is test-driven.** A test first, seen to fail, then the code. The tests run on any machine with Python, without Docker, against fake LiteLLM and OpenRouter servers. Docker is needed only to build the image and for a final run against a real gateway.
9. **Nothing we don't need at run time.** No JavaScript build step; the page loads nothing from the internet (htmx, Bootstrap, fonts and icons are served from the container). The only outside calls are to the APIs the configurator manages.
10. **When unsure, refuse.** If something cannot be checked, the change is refused, not guessed. Example: with OpenRouter's live list unreachable, no model can be added or changed.
11. **The stack runs without the configurator.** Stopped or broken, it leaves the gateway, Open WebUI and every client working on the last configuration.
12. **Applying is safe to repeat.** Making LiteLLM match the database twice changes nothing; after a crash halfway, apply again.

## Constraints

- No Docker control socket in the container.
- Linux, on arm64 and amd64. The image is built on the host from the repository (`docker compose build`), so it is native to whatever the host is; nothing is published to a registry.
- Pinned versions (base image, Python packages, htmx, Bootstrap). The port is bound to `RAPIDSELECTOR_LAN_ADDRESS`. A healthcheck. Compose's default network. Names prefixed `rapidselector`.
- Fits the Pi's 8 GB beside the rest of the stack; no memory limits (`docs/decisions.md`).
- English everywhere; sentence case in the UI.

## What it manages

### Teams
Two fixed teams, as today: `team-production` (virtual models only) and `team-experiments` (all models, now and later). Each has a monthly budget. Teams cannot be added or removed.

### Models
- **Virtual models:** a stable name that clients call, pointing to one model on one endpoint.
  - **The five default ones** (`vmodel-simple-agent`, `vmodel-advanced-agent`, `vmodel-simple-chat`, `vmodel-advanced-chat`, `vmodel-coding`) are always there. They can be pointed elsewhere, not removed.
  - **More can be added** (owner, 2026-12-06), with **Use as: New virtual model** in the Add model picker. The name is `vmodel-` followed by lowercase letters, digits and `-`. One the owner added can be removed when no client may call it; the message names the clients that still do.
- **Nothing here is in git.** Adding, pointing and removing names, and every other change in the page, live in the configurator's database and in the generated `config/gateway.yaml`, which git ignores. So no change ever shows up as a change to commit.
- **model@host names:** one exact model on one endpoint, for experiments. Added from OpenRouter's live list, removed with one click.
- Each name has: the OpenRouter model id, the endpoint (`host/quantization`, e.g. `deepinfra/fp8`), input, output and (where the host caches) cache-read price per token, `max_tokens`, whether the model reasons (from the live list; written to `model_info.reasoning` as today), and its **reasoning effort** (owner, 2026-12-06): "The model's default" or one of the levels OpenRouter lists for the model, written as `reasoning_effort` as today. Effort is billed as output tokens, so it drives cost and speed. It is a default: a client can probably still send its own (to confirm at level 1). The endpoint's output limit and the model's accepted levels are stored with the name when it is added or changed, so editing needs no live list.
- **Edit** on a model's row (owner, 2026-12-06; `EditModel` board) changes its max tokens and reasoning effort. The model, host and prices stay; a restart applies it.
- **Change model** on a virtual model opens the same picker as **Add model**, with that virtual model chosen, then a confirm step comparing now and after (prices and the factor they change by, a warning when dearer, who calls it, the rules passed). The model it pointed to before becomes an ordinary model@host name, unless that name exists already.
- **Update price** (from a price warning) sets the stored prices to the live ones.

### Clients
- A client is anything that calls the gateway with its own key. Each has a name, a team, a budget, limits per minute (requests and tokens), and, in production, the virtual models it may call (at least one). An experiments client may call all models.
- The key is named `key-<name>`. The configurator generates the key value, has LiteLLM store it, shows it once, and keeps nothing.
- **Built-in clients**, created at first start and not deletable:
  - **Open WebUI** (production; `vmodel-simple-chat` and `vmodel-advanced-chat`; no limits, a person types). Its key value is the start-up secret `KEY_OPEN_WEBUI`, which Open WebUI reads at start, so the configurator registers that value instead of generating one. Its title model is `vmodel-simple-chat`, set in `docker-compose.yml` as today (setup, not a rule). *(My call:)* when `vmodel-simple-chat` would become dearer than `vmodel-advanced-chat`, an amber warning that doesn't block, in Change model's confirm step and in the warnings list: Open WebUI's titles would then not use the cheaper model (`CLAUDE.md`, hidden usage).
  - **system-tests** (experiments; no limits). Its key value is the start-up secret `KEY_SYSTEM_TESTS`, used by the smoke test.
- **Clients you add need both limits** (owner, 2026-12-06: every added client is likely automated, and `CLAUDE.md` asks for caps on automated clients). Built-in clients are exempt.
- **A client can be edited** (owner, 2026-12-06): its budget, limits and models, with **Edit** on its row and the same checks as New client; LiteLLM updates the key in place (`/key/update`, as `scripts/setup-keys.sh` does). Its name and team cannot change. Built-in clients can be edited too, within their fixed models. Only the key's value is fixed: for a new key, delete the client and create it again.
- **A client is saved only if LiteLLM accepted its key.** If the gateway is unreachable, the dialog shows the error banner and nothing is saved, so a key is never shown that LiteLLM does not know.
- Every key keeps today's restrictions: `allowed_routes` limited to chat completions and the model list (as `scripts/setup-keys.sh` sets them), the team, the models, the budget with a monthly reset.
- **Unknown keys:** any key in LiteLLM that the configurator does not know shows as a warning with **Delete key** (after a confirm dialog). Keys LiteLLM makes for itself, such as its admin UI's session keys (`docs/provider-facts.md`, LiteLLM), are not counted; the builder checks how to tell them apart.

### Budgets
- The global budget (`litellm_settings.max_budget` in the generated file; a change needs a restart), the two team budgets, and each client's budget. USD a month, reset on the 1st at 00:00 UTC.
- **Edit budgets** on the Budgets card changes the global and the team budgets; a client's budget is changed with **Edit** on its row.
- The Budgets card shows how much of each budget has been given out, in neutral grey, and says plainly that these are limits, not spending.

### Settings
| Setting | What | Default |
|---|---|---|
| Allowed hosts | Hosts a name may be pinned to; must match the account's allowed providers | from the example: `coreweave deepinfra` |
| Default max tokens | Output limit filled in for a new name | 8192 |
| Spend log retention | `maximum_spend_logs_retention_period` | 90 days |
| Inference key name | The OpenRouter key the gateway uses, as OpenRouter names it (replaces `OPENROUTER_INFERENCE_KEY_NAME` in `.env`) | `rapidselector-gateway` |
| Management key expiry | Only if OpenRouter's API does not report it (builder checks); replaces `OPENROUTER_MANAGEMENT_KEY_EXPIRES_AT` | empty |
| Metrics endpoint | On/off switch | off |

Allowed hosts are shown as small green badges under the setting's explanation.

### The rules (fixed, shown read-only as numbered tiles in two columns)
1. **One provider.** OpenRouter is the only provider, until local inference is added.
2. **Named models only.** No wildcard names and no `:free` variants.
3. **Pinned, no retention.** One endpoint per name (`provider.order` and `only`), fallbacks off, zero data retention, data collection denied.
4. **Allowed hosts only.** A name's host must be one of the allowed hosts.
5. **Correct prices.** Non-zero, and matching the endpoint on OpenRouter's live list. An endpoint with a price the gateway cannot record (per call, cache write, a separate reasoning price, prices by time of day or prompt size, image or audio prices) cannot be picked *(my call, 2026-12-06, after Task 0: LiteLLM records only per-token prices; `docs/provider-facts.md`)*.
6. **Cache prices.** An endpoint that caches has its cache-read price (and a cache-write price where the host charges one and LiteLLM supports it; builder checks), so cached tokens count at the right price.
7. **Output limit.** Every name has a `max_tokens` value.
8. **Global fits the key's limit.** The global budget is no more than the OpenRouter inference key's monthly limit (`docs/requirements.md`, gateway). It needs the management key to read the limit; without a readable limit, the change is allowed and a warning says the rule could not be checked (the management key is optional by design, so this is the one deliberate exception to principle 10).
9. **Teams fit the global budget.** Team budgets add up to no more than the global budget.
10. **Keys fit their team.** Client budgets add up to no more than their team's budget.
11. **Production calls virtual models.** Production clients call virtual models only.
12. **Monthly reset.** Every budget resets on the 1st, 00:00 UTC.
13. **No prompts stored.** The spend log never keeps prompts or responses (`store_prompts_in_spend_logs: false`).

(Rule 8 is new: `requirements.md` asked for it, but no check enforced it. The mockup shows all 13.)

Rules 1, 2, 3, 6's structure, 12 and 13 are guaranteed by how the file and the keys are generated; the others are checked on every change. The generated file also always loads `gateway/request_guard.py` and the Prometheus callbacks, as `config/gateway.example.yaml` does today.

### Field and change checks
Each is shown on the field as you type or leave it, and refused by the API:
- **A model on an endpoint only once:** one model@host name per model and host. Several virtual models may point to the same model.
- **Names:** a virtual model's name is `vmodel-` followed by lowercase letters, digits and `-`; the page shows `vmodel-` fixed in front of the field, so only the rest is typed, and the server refuses any other form (the API too). A model@host name is lowercase letters, digits, `-` and one `@`, and never starts with `vmodel-`. No name may be taken. Client names: lowercase letters, digits and `-`, not a built-in's name.
- **The endpoint** is on the live list, on an allowed host, with zero data retention.
- **Prices** above zero and matching the live list; the cache price where the endpoint caches.
- **Max tokens** a whole number above zero and no higher than the endpoint's output limit on the live list.
- **Reasoning effort** "The model's default" or a level OpenRouter lists for the model; only for a model that reasons. If OpenRouter's list does not say which levels a model accepts, the builder tells the owner before building this check.
- **Budgets:** a number of USD of at least 0; a team or client budget that does not fit says how much is left ("Team production has $1 left of $6."), without listing who has the rest.
- **Limits:** whole numbers above zero; required for added clients.
- **Production clients:** at least one virtual model; in the picker, the last one cannot be unpicked.
- **Removing:** a default virtual model cannot be removed, and an added one only when no client may call it; a model@host name can always be removed (only experiments call it), after a confirm dialog; an allowed host cannot be removed while a name is pinned to it (the message lists them); a built-in client cannot be deleted.

## Checks on a timer

Run inside the container by APScheduler's `AsyncIOScheduler`, started and stopped in FastAPI's lifespan, as velo-supervisor does on branch `feature/stage2-bike` (`src/velo_supervisor/scheduler.py`): interval triggers for status and prices, a cron trigger for reconciliation (daily at 06:00 UTC), each job with an id, `replace_existing` and a misfire grace time, and never two runs of one job at once. Results are stored in SQLite. Each check also runs on demand (**Run now** on its tile).

| Check | Every | What | Warns when (as `scripts/jq/status.jq` and `reconcile.jq` today) |
|---|---|---|---|
| Status | 15 minutes | Balance; the inference key's limit, usage and whether it is disabled; budgets against LiteLLM; the management key's days left; whether the gateway runs this configuration; unknown keys | balance below $10; key disabled; a budget above 80% spent; OpenRouter's key and LiteLLM's budgets not resetting on the same day; management key expiring within 30 days; restart needed; unknown key |
| Prices | hour | Every name's endpoint, prices, cache price and zero data retention against the live list | any difference, or an endpoint gone or no longer zero retention |
| Reconciliation | day | Per completed UTC day and model id, LiteLLM's recorded spend against OpenRouter's activity, last 7 days | a line off by more than $0.05 or 5%, whichever is larger |

Without the management key (it stays optional, a deliberate choice), the checks that need it are skipped and their tiles say "Not set up", as `scripts/README.md` ("Without the management key") describes today; that is not a warning. With a key that cannot read a figure, it **is** a warning (owner, 2026-12-06): it appears in the warnings list, says which figure and why (for example "The management key cannot read the balance: it lacks the scope …"), and what to do about it.

**When a source cannot be reached:** with OpenRouter's live list unreachable, adding or changing a model, **Update price** and **Apply** are refused with the error banner (principle 10); everything else works. With the gateway unreachable, the configurator shows a banner and refuses changes that need LiteLLM (clients, budgets); with OpenRouter's management API unreachable, the status check records that it could not run, which is a warning.

**Restart needed:** the configurator compares what the gateway runs with the database. Models and their prices come from LiteLLM's `/model/info`. For a value written only to the file that LiteLLM does not report (the global budget, spend log retention; builder checks which it reports), the configurator records that the file changed and clears the warning once it sees the gateway restarted (builder finds a signal LiteLLM exposes, such as a start time; if none exists, the owner confirms the restart in the banner). The banner shows the command: `./rapidselector.sh restart gateway`, with a copy button.

## The smoke test

Costs real money, so it is never run by a timer. **Test** on a model's row, and **Test all virtual models** on the Models card, show the estimated cost and ask for confirmation, then make one tiny call per name with `key-system-tests` and check the call succeeded and was recorded with a cost above zero, as `scripts/smoke-test.sh` does today. (Not on the mockups: a button in the Models card's header and a link per row, with the confirm dialog of the notification rules.)

## `/metrics`

Off by default (a switch in Settings). When on, it serves the stored results of the last checks, never calling out on a scrape, with the names, help texts and meanings `status.sh --prometheus` and `reconcile.sh --prometheus` print today, so a home's alerts and dashboards keep working:

`rapidselector_openrouter_balance_usd`, `rapidselector_openrouter_key_limit_usd`, `rapidselector_openrouter_key_remaining_usd`, `rapidselector_openrouter_key_usage_month_usd`, `rapidselector_openrouter_key_disabled`, `rapidselector_management_key_days_left`, `rapidselector_status_warnings`, `rapidselector_status_last_run_timestamp_seconds`, `rapidselector_reconcile_flagged_lines`, `rapidselector_reconcile_max_abs_diff_usd`, `rapidselector_reconcile_window_days`, `rapidselector_reconcile_last_run_timestamp_seconds`.

A figure that is unknown (no management key) is left out, as today. *(My call: no password on `/metrics`, like LiteLLM's own `/metrics` here; it is LAN only and holds no secret.)* A Prometheus that scraped the textfile collector needs a new scrape target instead; that belongs to the home's own repository.

## The page

Three sections in a top bar: **Configuration**, **Insights**, **Docs**. A **Log out** button on the right. Dark theme only. The mockups are the reference for layout and wording.

**Configuration**, top to bottom:
1. Four tiles: inference key (enabled or not, expiry), management key (read-only, days left, expiry date), status check (how long ago, every 15 minutes, **Run now**), prices and spend (prices checked how long ago, reconciled when).
2. Warnings: "No warnings" with a green check and one line saying what that means; or each warning on its own row with its fix (**Copy command**, **Update price**, **Delete key**, **Apply again**). Banners above everything for the states that block: "Not applied yet" (first start), "Restart needed", "Gateway unreachable".
3. **Who can call what:** rows are the names, split into "Virtual models" (with a "Virtual" badge) and "model@host"; columns are grouped by team, the team's own column first and shaded, then its clients. The grid is read-only: it shows, and a client's models are changed with **Edit**. Below it a **Clients** sub-section: client, team, key name, budget, limits per minute, **Edit**, and **Delete** or a "Built in" badge. **New client** in the card's header.
4. **Models:** name (with "Virtual" badge), model and endpoint, max tokens, three prices per million tokens, a ZDR badge, the reasoning effort under max tokens, **Edit** and **Change model** or **Remove**. Two help lines: what the pin means; what a virtual model is against a model@host name. **Add model** in the header.
5. **Budgets** and **Settings** side by side. Settings has the metrics switch (36 × 20 px).
6. **Rules:** numbered tiles in two columns, with a lock icon and a "Fixed" badge.
7. Footer: "Built from <short commit> · LiteLLM <version>".

**Dialogs:** Add model (live list with search on the left; the chosen model's endpoints on the right with prices and whether each can be picked, and why not; Use as; Name, filled in from model and host; Max tokens; Reasoning effort; the checks listed), Change model's confirm step (with the effort now and after), Edit model (max tokens and reasoning effort, the model, host and prices shown above them), New client (name with the key name shown below it; team as two choices; models as toggles for production, a note for experiments; budget; limits), and the key shown once ("New key created: <name>", **Copy key**, an amber "Shown only now", where it goes with the base URL and model, **I've stored it** which clears it from the page). Footers: help text on the left, **Cancel** and the main button side by side on the right.

**Look and feel**, built on the Velo Supervisor 2000 design system (Inter, its radii, badge style, writing rules and notification rules) with a dark palette of our own:

| Token | Value | Token | Value |
|---|---|---|---|
| background | `#0e1116` | accent (links, selected, focus) | `#86abff` |
| card | `#151a21` | button | `#2f5fe0`, white text |
| raised | `#1c222b` | accent tint | `#1a2640` |
| line (dividers only) | `#29303a` | ok / tint | `#5bd17a` / `#12261a` |
| text | `#e7eaef` | due (amber) / tint | `#e8b84a` / `#2a2313` |
| muted text | `#9ba5b2` | bad (red) / tint | `#ff8a80` / `#2d1617` |
| switch track off | `#3a424e` | | |

Monospace for names, keys and figures: JetBrains Mono. Every field has a short help line unless it is self-evident. Times are shown as "4 min ago" or "today 06:00", with the full date and time in UTC on hover; dates always with the year.

**Notification rules** (from Velo Supervisor, the same everywhere):
- Toast for success (velo-supervisor's toast on branch `feature/stage2-bike`, `static/js/main.js` `showToast` and the `#messageToast` markup in `templates/base.html`), triggered by htmx through the `HX-Trigger` response header.
- **Rejected input: red text under the field with the alert icon**, saying what is wrong and, for budgets, how much is left. Before anything is saved.
- Banner for errors: what went wrong, what it means, a way to try again.
- Confirm dialog before anything is deleted or removed.
- Warnings that don't block: amber text with the triangle icon.
- Badges draw attention; plain information is plain text, without an icon.

**Favicon:** the header's mark (a lens with a plus) in `#86abff` on a rounded `#1a2640` tile, as an SVG, plus a 180 px PNG; at 16 px the plus is dropped and the strokes are heavier (Favicon board).

**Insights** shows two markdown files rendered, each with **Edit** opening the raw text:
- `config/model-findings.md`, this home's own findings, editable. It moves from `docs/model-findings.md` to `config/` (ignored by git, backed up with `config/`), with `config/model-findings.example.md` in git (owner, 2026-12-05, option A).
- `docs/provider-facts.md`, read-only: it is the public record of how the tools behave and the evidence behind the code, and editing it from the container would leave the clone with local changes.

**Docs:** a placeholder page. How it fits with the README and `docs/` is decided later.

## The API

- JSON under `/api/`, one endpoint per action the page offers, calling the same service functions, returning the same check messages (a list of `{field, message}` for a refused change). FastAPI's own reference page documents it.
- Authentication: the password in an `Authorization: Bearer` header. An agent reads it from a file or environment variable on its own machine; the owner never pastes it in a chat.
- The htmx pages use their own routes returning HTML fragments; both kinds of route call the same service layer and nothing else.

## Authentication

- One password, `CONFIGURATOR_PASSWORD`, from the environment like every other secret. *(My call: plaintext in `.env` like `LITELLM_UI_PASSWORD`, compared in constant time; nothing about it is written to disk. A hash in `.env` would need a tool to make it, for little gain when `.env` holds the master key anyway.)*
- **A login page of our own, not the browser's dialog** (owner, 2026-12-06; `Login` board): the mark, "rapid-selector configurator", a card with a password field and **Log in**, nothing else. Where the password is set is said in the README and, later, the Docs tab, not on the page. It is a plain HTML form posted to the server (`autocomplete="current-password"`, with a hidden `username` field holding `rapid-selector`), so the browser's password manager offers to save and fill it. A wrong password shows the red field message, "Wrong password.", and waits one second before answering *(my call)*. Every page and fragment route redirects to it without a session; htmx requests get a header that sends the whole page there.
- The browser gets a signed session cookie (`CONFIGURATOR_SECRET_KEY`), HttpOnly and `SameSite=Strict`, which stops another site's page from making changes. The cookie carries the time it was last used, signed, and **the server** refuses one older than 12 hours *(my call)*, so it is enforced on the server, not only in the browser; each request renews it. Restarting the container keeps sessions valid; changing `CONFIGURATOR_SECRET_KEY` ends them all. **Log out** ends it.

## Start-up configuration

`.env` (or secrets-service, through `rapidselector.sh`, as today) keeps only what the container needs to start, and what other services need:

- **Settings, unchanged:** `RAPIDSELECTOR_LAN_ADDRESS`, `GATEWAY_PORT`, `CHAT_PORT`, `SECRETS_SOURCE` and the secrets-service settings.
- **New:** `CONFIGURATOR_PORT` (default 4020, following 4000 and 4010), `CONFIGURATOR_PASSWORD`, `CONFIGURATOR_SECRET_KEY`.
- **Unchanged secrets:** `POSTGRES_PASSWORD`, `LITELLM_MASTER_KEY` (the configurator's own access to LiteLLM), `LITELLM_SALT_KEY` (gateway only; never changed), `LITELLM_UI_PASSWORD`, `RAPIDSELECTOR_OPENROUTER_KEY` (gateway only), `WEBUI_SECRET_KEY`, `KEY_OPEN_WEBUI`, `KEY_SYSTEM_TESTS`.
- **Changed:** `OPENROUTER_MANAGEMENT_KEY` stays optional and must now be a **read-only** management key. OpenRouter announced scoped management keys ("Tighter Access Controls for Management Keys", https://openrouter.ai/blog/announcements/scoped-management-keys/, and https://openrouter.ai/docs/guides/overview/auth/management-api-keys, seen 2026-12-05). Found on 2026-12-06 (`docs/provider-facts.md`): an **organization-scoped, read-only** key reads the balance, the inference key and activity; a workspace-scoped one cannot read the balance. The API does not tell a key's scopes, so the configurator cannot check that a key is read-only: the README and the procedure say how to create one.
  - **The fallback is fixed** (owner, 2026-12-06): a write-capable key is never accepted. A figure that a read-only key cannot read is a warning in the warnings list, with the reason and what to do; its tile says "Not available", it is left out of `/metrics`, and the checks that need it are skipped. Since OpenRouter's API does not tell a key's scopes (found 2026-12-06), the code cannot refuse a write-capable key: the README and the procedure say how to create a read-only one, and the Management key tile says its access level cannot be checked.
- **Removed at the switch:** `KEY_NODE_RED`, `KEY_OPENCODE` and every `KEY_<APP>` (clients' keys are no longer kept anywhere), `KEY_SYSTEM_SCRIPTS` (*my call:* the scripts it served are gone, and the configurator uses the master key), `OPENROUTER_INFERENCE_KEY_NAME` and `OPENROUTER_MANAGEMENT_KEY_EXPIRES_AT` (now settings).
- `config/home.env` goes away; `config/gateway.yaml` stays, generated.

## Deployment

- A service in rapid-selector's own `docker-compose.yml`, beside `gateway`, `db` and `chat`, started and stopped with them by `./rapidselector.sh up` and `down`: it becomes part of the core, since keys and budgets are made through it. The service is `configurator`, container `rapidselector-configurator`, built from `configurator/` (`build:` in `docker-compose.yml`), image `rapidselector-configurator`. The build takes the short commit as a build argument for the footer; `rapidselector.sh` exports it for every command, so `update` and `up` both build with it.
- Mounts: `./config` read-write (to write `gateway.yaml` and `model-findings.md`), `./docs/provider-facts.md` read-only, and a named volume `configdata` at `/data` for the SQLite file (owner, 2026-12-06: a named volume like `pgdata` and `chatdata`; Docker keeps it on the host's disk, there is no path to set, and backups read through the container).
- **Files written to `config/`** are written to a temporary file in the same folder and renamed over the old one, so the gateway never reads half a file. The gateway mounts `config/gateway.yaml` as a single file; Docker resolves that mount when the container starts, so a restart picks up the renamed file (to confirm at level 1).
- *(My call)* The container runs as the host user who owns the clone: `rapidselector.sh` exports that user's UID and GID (from `id -u` and `id -g`) and Compose sets `user:` from them, so files in `config/` stay the owner's (default 1000:1000 when Compose runs without it, as in the level 1 tests). The image creates `/data` writable for any user, so the named volume works whatever the UID.
- Port `${RAPIDSELECTOR_LAN_ADDRESS}:${CONFIGURATOR_PORT:-4020}:8000`.
- No `depends_on` on the gateway (principle 11 the other way round too: the configurator starts with the gateway down and says so in a banner).
- Healthcheck on a `/health` route that needs no password.
- `restart: unless-stopped`, the shared logging settings.
- *(My call)* Python 3.11 (the version on the development machine, so tests run on the same version), FastAPI with uvicorn, Jinja2, peewee, APScheduler (as in velo-supervisor), httpx for the outside APIs, htmx, Bootstrap, and a markdown renderer (markdown-it-py). Each pinned. Schema changes with peewee's `playhouse.migrate` and a schema version stored in the database.
- Logs go to stdout, through Compose's logging settings, one line each: `YYYY-MM-DD HH:MM:SS LEVEL message`, 24-hour time in UTC (owner, 2026-12-06), for example `2026-12-06 19:04:05 INFO prices checked: 7 names, no change`. uvicorn's own lines use the same format. **No secret or key value is ever logged**: not the password, the master key, the management key or a client's key (a test checks the log output of the key-creating paths).
- *(My call)* Code layout: `configurator/` with `app/` (`web/` for pages and fragments, `api/`, `services/` with `rules.py`, `litellm.py`, `openrouter.py`, `checks.py`, `gatewayfile.py`, `storage/` with the models and migrations), `templates/`, `static/`, `tests/`, `Dockerfile`, `requirements.txt` pinned with hashes.

## First start

With an empty database, the configurator fills in:
- the five virtual models pointing to the endpoints in `config/gateway.example.yaml`, plus its model@host names;
- the two built-in clients, the teams and the budgets from the example (global 10, production 6, experiments 2, Open WebUI 2, system-tests 1);
- the settings' defaults.

It then fetches the live list, and any example price that has drifted shows as a warning to accept.

**Nothing is applied until the owner says so** *(my call: a stack in daily use must not drift to the example's models or budgets after a reboot)*. At first start the configurator fills only its database. A banner says "Not applied yet: review the configuration, then Apply", and `config/gateway.yaml` and LiteLLM are left untouched until **Apply** is pressed once. Until then, saving changes only touches the database. After the first Apply, every saved change is applied at once, as described above. So merging the Compose service and running `./rapidselector.sh update` before the switch is safe.

**Applying, and when it fails halfway:** applying writes `config/gateway.yaml` (when a value in it changed) and makes LiteLLM's teams, keys and budgets match the database. If LiteLLM refuses or cannot be reached partway, the database keeps the change, a warning says "Not fully applied" with what is missing, and **Apply again** repeats it (principle 12). A new client is the exception above: it is saved only once LiteLLM has its key.

## Backups

Two things are backed up, both needed:

- **The configurator's database** (new): models, clients, budgets and settings. It is backed up like Postgres: a consistent copy through the container (SQLite's backup command, run inside it and streamed out), never a copy of a file in use. The README's fallback gives the one command.
- **`config/`** (as today, unchanged): this home's own files. After the switch it holds `gateway.yaml` (generated, but kept so a restore works before the configurator is up), `model-findings.md` (the editable Insights file) and `notes.md`. `docs/provider-facts.md`, the other Insights file, is in git.

Secrets are in neither, so `.env` must be kept safe as before. A home with a backup integration adds a job for the database and keeps the one for `config/`; the owner's own changes are made in their own repository at the very end (owner, 2026-12-05).

## Testing

- **Without Docker, on any machine with Python 3.11** (`pip install -r configurator/requirements-dev.txt`, then `pytest` in `configurator/`; the README's "For developers" says so), never needing the container, the network or a real key: the rules, one test per rule and per field check; the service layer against fake LiteLLM and OpenRouter servers (extending `tests/fakes/upstream.py`'s approach: known answers, including failures and drift); the pages and the API through FastAPI's test client, including the htmx field checks; the generated `gateway.yaml` compared with `config/gateway.example.yaml`'s structure; the `/metrics` output compared line by line with today's scripts' output for the same figures; migrations from an empty database; the scheduler's jobs with a fake clock; the login, session expiry and Bearer authentication. **Coverage:** at least 90% of the configurator's Python code, measured with pytest-cov and failing the run below it, as a floor and not a goal (owner, 2026-12-06: more where possible).
- **Level 1, Docker in the cloud sandbox:** the image builds; the configurator against the real gateway and Postgres with the fake upstream: first start, a model change written and picked up after a restart, a client created and its key calling only its models, a budget refused.
- **On the host:** a general procedure, `docs/test-procedures/configurator-first-setup.md`: start it, log in, review, Apply, restart the gateway, create a client and call with its key, the smoke test (under $0.01), and the metrics switch. The owner's switch (below) follows it.
- Existing bats tests for removed scripts are removed with the scripts.

## The switch in the owner's home

**Nothing in the code is for the switch** (owner, 2026-12-06). It is done once, by hand, as a fresh start: the configurator starts like it would in any new home, and the owner sets it up in the page from what `config/home.env`, `config/gateway.yaml` and `config/notes.md` hold today. No import, no migration code, no switch-only setting. The scripts keep working until then.

The checklist is the owner's and lives in the `production` repository. In outline:
1. Add the new settings and secrets (`.env` or secrets-service); replace the management key with a read-only one.
2. Start the configurator, then follow `docs/test-procedures/configurator-first-setup.md`: set the budgets, allowed hosts and models from the old files, **Apply**, restart the gateway.
3. Create the home's own clients; give each its new key where that client keeps it, restart the client; delete the old keys, which show as unknown keys.
4. Smoke test; no warnings left.
5. Prometheus: remove the cron line, add the configurator as a scrape target, switch the metrics endpoint on.
6. Backups: add the database job (above).
7. Remove from this repository what the configurator replaced (below).
8. **Grafana:** confirm that nothing needs changing: the scrape works, every `rapidselector_*` figure arrives with the same name, the dashboard's panels show data, and the alerts are healthy (none firing that shouldn't, none without data).

**Removed from the repository once the switch is verified:** `scripts/check-prices.sh`, `copy-config.sh`, `setup-keys.sh`, `status.sh`, `reconcile.sh`, `smoke-test.sh`, `write-metrics.sh`, `scripts/jq/`, and from `lib.sh` everything but loading settings and secrets for `rapidselector.sh`; `config/home.example.env`; the tests of those scripts; the superseded `docs/superpowers/specs/2026-12-05-home-app-keys-design.md`, its plan, and `docs/test-procedures/home-app-keys.md`. `rapidselector.sh` no longer requires `config/home.env`; `restart gateway` keeps requiring `config/gateway.yaml` but no longer runs a rules check, since the file is written only after the rules pass. *(My call.)*

## Documentation changes

- **`CLAUDE.md`** (owner's decision; the new sentence is shown to the owner before it is written): principle 5 becomes, in substance, "we build only when the functional requirements are not covered by existing products"; the architecture table gains `configurator`, built by us; the line "we build no service of our own" goes; the operator scripts' exception in principle 2 is replaced by the configurator holding the read-only management key; the repo structure gains `configurator/`.
- `README.md` (first setup, addresses and ports, backups, everyday tasks), `config/README.md`, `.env.example`, `docs/requirements.md` (a configurator section; the operator scripts section goes), `docs/user-guide.md` (tasks done in the page), `docs/roadmap.md`, `docs/decisions.md` (this decision, dated), `scripts/README.md` (gone or reduced to `rapidselector.sh`).
- `docs/model-findings.md` moves to `config/model-findings.md` with an example.
- **The Docs tab** (owner, 2026-12-06): a placeholder page for now. Later it shows the documentation a user of the configurator needs, with a figure of how the parts fit, drawn from what the README and `docs/` already say, without copying them; how it fits together with them is decided then.
- `CLAUDE.md` and `docs/requirements.md`: the core becomes `gateway`, `db`, `chat` and `configurator`.

## Left to the builder

- Exact routes, template structure, peewee models and field names, within the layers above.
- Which OpenRouter endpoints give the live list with endpoints, prices, cache prices, zero data retention and output limits (`scripts/check-prices.sh` and `docs/provider-facts.md` say what is used today; check current docs).
- Which values LiteLLM reports for the restart check, and the restart signal.
- How the toast is lifted from velo-supervisor (copy, not a dependency).
- Wording of help texts beyond the mockups, following the writing rules.

## Decided by the owner on 2026-12-06

- The database lives in a named volume, `configdata`.
- A client's budget, limits and models can be edited; only the key's value is fixed.
- A figure the read-only management key cannot read is a warning, so the owner can act.
- First start applies nothing until **Apply**.
- An amber warning when `vmodel-simple-chat` would become dearer than `vmodel-advanced-chat`.
- A login page of our own that password managers work with; APScheduler for the timed checks; at least 90% coverage, tests outside the container.
- More virtual models can be added; the five defaults stay.
- Reasoning effort is set in Add model and Change model, and changed with **Edit** on a model's row, together with max tokens.
- Log lines as `YYYY-MM-DD HH:MM:SS LEVEL message`, 24-hour.
- The login page has no note on where the password is set; that goes in the README and the Docs tab.
- Nothing in the code is for the switch: a fresh start, by hand, with a Grafana check at the end.
- `config/` stays backed up beside the new database job.
- Claude builds it.
