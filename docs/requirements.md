# Requirements

What each service must do. The principles in `CLAUDE.md` apply to all of them. How the services fit together is in `CLAUDE.md`, "Architecture". Open questions and decisions are in `decisions.md`.

## General

- The core (`gateway`, `db`, `chat`, `configurator`) works with only Docker and secrets. Prometheus and Grafana, secrets-service, backup-orchestrator and Loki are optional integrations, off by default, switched on in configuration and documented.
- Secrets are environment variables with fixed names, listed in `.env.example`. They come from `.env` or from secrets-service, through `rapidselector.sh`. The Compose file refuses to run without them.
- The Compose project, containers, volumes and the images we build are prefixed `rapidselector`.
- Everything host-specific is in `.env`, so the system can move between hosts.
- Backed up: Postgres, Open WebUI's data, the configurator's database and `config/`, through backup-orchestrator or by the README's fallback.

## `gateway` (LiteLLM)

- The allowlist is `config/gateway.yaml`, each home's own, written by the configurator (example in `config/`). Models cannot be added through the admin UI.
- Every model is pinned to one upstream host, with fallbacks off and zero data retention on (`CLAUDE.md`, principles 1 and 4).
- Every model has an explicit price, the pinned host's price, so recorded spend is correct and non-zero; where the host caches, its cache-read price too, or cached input is recorded at the full input price. A test confirms the recorded spend for each model.
- Every model has a default `max_tokens` for calls that do not set one, large enough for reasoning models.
- Two kinds of public names: **virtual models** (vmodels) for standing use, each pointing to one model on one host: the five defaults (`vmodel-simple-agent`, `vmodel-advanced-agent`, `vmodel-simple-chat`, `vmodel-advanced-chat`, `vmodel-coding`), required in every home, and any a home adds (`vmodel-<name>`); and **model@host names** for experiments.
- Teams `team-production` and `team-experiments`, each with its own budget share. The team budgets add up to no more than LiteLLM's global budget, which is no more than the OpenRouter key's monthly limit.
- Team `team-production`: one key per client (Open WebUI, Node-RED, opencode, each app), allowed vmodels only, with a low cap and, for automated clients, a rate limit. Team `team-experiments`: the system tests' key and keys for benchmark runs. The keys are made by the configurator.
- `/metrics` for Prometheus.
- Does not start without its secrets, and waits for `db` to be healthy.
- Spend log with a retention period.

## `chat` (Open WebUI)

- Connected to the gateway with its own virtual key `key-open-webui` in team `team-production`, which may call only the two chat vmodels, and to nothing else.
- The owner creates the admin account on first start. New sign-ups are then disabled.
- Model calls no person is waiting on (a client's titles, tags, suggestions and autocomplete, and an app's agents working on their own) each use a model whose capability and cost match what the task needs, chosen on purpose and recorded in the home's own notes (`config/notes.md` or the home's own repository); a background feature nobody needs is off (Open WebUI's titles use `vmodel-simple-chat`). Check the current settings in the documentation.

## `configurator`

Built by us (`configurator/`, Python and FastAPI), the one service of our own (`decisions.md`, 2026-12-06). It holds the configuration and keeps the gateway matching it; its behaviour is in its tests.

- **The source of truth:** models, clients, budgets and settings in SQLite. It writes `config/gateway.yaml` and makes LiteLLM's teams, keys and budgets match, through LiteLLM's API. Applying twice changes nothing; after a failure halfway, a warning offers **Apply again**. Nothing is applied before the first **Apply**, so a new start never changes a running stack by itself.
- **Fixed rules,** checked on the server before any change is saved, the same for the page and the API: one provider; named models only; one endpoint per name with fallbacks off, zero data retention and data collection denied; allowed hosts only; non-zero prices matching OpenRouter's live list, and no endpoint with a price the gateway cannot record; the cache-read price where the host caches; an output limit on every name; the global budget within the inference key's monthly limit; team budgets within the global; client budgets within their team's; production clients call virtual models only; every budget resets monthly; no prompts in the spend log. When something cannot be checked (OpenRouter's list unreachable), the change is refused.
- **Clients:** each has one key, `key-<name>`, made by the configurator, stored by LiteLLM and shown once; the configurator keeps no copy. Added clients need a budget and both limits per minute. Open WebUI and system-tests are built in, with the keys `KEY_OPEN_WEBUI` and `KEY_SYSTEM_TESTS`. A key in LiteLLM that the configurator does not know is a warning.
- **Checks on a timer,** results kept and shown, each also on demand:
  - Status, every 15 minutes: the balance, the inference key's limit, usage and whether it is disabled, budgets against LiteLLM, the management key's days left, whether the gateway runs the current configuration, unknown keys. Warns when the balance is below $10 (OpenRouter's billing checks then slow calls, so speed comparisons are unreliable), the inference key is disabled, a budget is above 80% spent, OpenRouter's key limit and LiteLLM's budgets do not reset on the same day, the management key expires within 30 days, a restart is needed, or a key is unknown.
  - Prices, every hour: every name's endpoint, prices, cache price and zero data retention against the live list.
  - Reconciliation, daily: per completed UTC day and model id, the last 7 days, LiteLLM's recorded spend against OpenRouter's activity; a difference above $0.05 or 5%, whichever is larger, is flagged. Names sharing a model id are one line, since LiteLLM's daily table merges them (`provider-facts.md`).
- **The smoke test** costs money, so it runs only when asked, after showing its estimated cost: one tiny call per name with `key-system-tests`, which must succeed and be recorded above zero.
- **The management key is optional** (owner, 2026-11-08) and must be **read-only** (owner, 2026-12-06): without it, the checks that need it say "Not set up"; a figure the key cannot read is a warning.
- **`/metrics`,** off by default: the last checks' figures, with the names the former `status.sh --prometheus` and `reconcile.sh --prometheus` printed, prefixed `rapidselector_`, so a home's alerts keep working, and per name whether the price check found a mismatch, so a home can alert on a changed price.
- **Access:** a dark web page (Configuration, Insights, Docs) and a JSON API under `/api/` with the same actions and checks; one password, `CONFIGURATOR_PASSWORD`, by login page or `Authorization: Bearer`. No password on `/health` and `/metrics`.
- **The stack runs without it:** stopped or broken, it leaves the gateway, Open WebUI and every client working on the last configuration. It does not restart containers: the owner does, from the banner's command.
- All amounts in USD, as OpenRouter and LiteLLM account in USD (decided 2026-11-05).

## Operator scripts

`scripts/try-key.sh`: one call per name with a client's key, typed in and never shown (`scripts/README.md`). The configurator replaced the other operator scripts (`decisions.md`, 2026-12-06).

## Kill switch

- No script. Level 1: block the virtual keys in LiteLLM's admin UI. Level 2, which actually stops everything: disable the inference key in OpenRouter's dashboard. The README describes both.

## Testing

- **Level 1, in the cloud sandbox, no Pi and no money:** the real `gateway`, `db` and `chat` images in Compose, against a fake OpenAI-compatible upstream with known token counts and cost, on the example config. It checks the names, refusals outside the allowlist and a key's permitted names, that key, team and global budgets block, that spend is recorded above zero, the start without secrets or a database, and a database lost while running; each pinned image's manifest for `linux/arm64`; the scripts, test-first with bats; and the configurator against the real gateway: first start, a model change picked up after a restart, a client's key calling only its models, a budget refused.
- **The configurator's own tests,** on any machine with Python 3.11 and no Docker, against fake LiteLLM and OpenRouter servers: every rule and field check, the service layer, the page and the API, the generated file, `/metrics`, the scheduler and the login. Test-first, with at least 90% coverage or the run fails. It does not cover the Pi's memory or OpenRouter's own behaviour.
- **Levels 2 and 3, on the Pi:** little or no money, then real money within an agreed ceiling, run by the owner following `docs/test-procedures/initial-setup-walkthrough.md` and `configurator-first-setup.md`. Anything that needs them is reported as not yet verified until the owner has run it.

## Arena and benchmarking

- Same prompt to several models side by side. Measure time to first token, tokens/second, total time, tokens in/out and cost.
- Blind quality rating: model names stay hidden until the owner has rated.
- Prompt suites are built from the owner's actual task types, not generic benchmarks.
- Every benchmark run shows its estimated cost before starting and requires confirmation.
- **Methodological caveat:** a measurement measures the whole chain (model, upstream host, OpenRouter, gateway, load, network). Pin the upstream host when comparing speed, repeat measurements, and store timestamp, host and quantisation with every result. Quantisation varies between hosts, so the same model name is not always the same model. Check which host actually served each request against the pin.
- Open WebUI's arena and promptfoo do this; nothing of our own is built for it (`CLAUDE.md`, architecture; `roadmap.md`, phase 2).

## Programmatic access

- The gateway's OpenAI-compatible HTTP API is the default. A Docker app uses any OpenAI-compatible client with the gateway's address (`http://<host>:4000`) and its own virtual key. Node-RED uses its HTTP request node. No extra service is needed.
- Clients call vmodels, never specific models.
- Every client handles a failed call by skipping that step and logging it: a fixed timeout, at most one retry on a timeout or 5xx, and no retry on budget or limit errors.
- Every new use case, whatever it is:
  - gets its own virtual key in team `team-production`, with its own cap, a call limit per run and a maximum input size; made with **New client** in the configurator, with a budget, a fixed list of vmodels and limits per minute;
  - calls an existing vmodel, or a new vmodel added in the configurator;
  - has its input checked for personal data, according to what it sends (`CLAUDE.md`, principle 4);
  - is recorded in the home's own notes (`config/notes.md`): what it does, its key and its budget.
- **MQTT is not decided.** An asynchronous layer is only added if a real use case needs it, for example a job that outlasts HTTP timeouts or a device that can only use MQTT. Try a Node-RED flow first (MQTT in, HTTP request to the gateway, MQTT out), since that needs no code of our own.
- A custom `bridge` service is the last resort. If one is built, its contract (topics, payload format, correlation IDs, error handling, max size) is designed before any code is written, and it uses its own virtual key like any other client.
