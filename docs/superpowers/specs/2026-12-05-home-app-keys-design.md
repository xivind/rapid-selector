# A home's own app keys, and a decision model in the gateway

Owner's request, 2026-12-05. Deleted once merged and verified.

## Intent

The owner is building les-causeurs (its own repository), a salon where 5 to 10 AI agents talk about a subject to find new insights. Different perspectives help, so some agents run on different models: models trained differently have different biases. It runs in production, autonomously once a salon is started, possibly for many turns. It needs a key, chat vmodels for its agents, and a decision model for its Director, which decides who speaks: a model that answers typed questions (choice, score, yes/no) with probabilities instead of text. "The model judges, rules decide": the app's rules pick the speaker from the scores, and take over alone when a decision call fails.

Other homes do not run les-causeurs. So what is built here is general, and les-causeurs is only the example:

1. **A home's own app keys:** a home declares its own apps in `config/home.env`, and `setup-keys.sh` makes a key for each. No app of one home is named in the scripts.
2. **Decision models in the gateway:** an optional `vmodel-decision`, reached through LiteLLM's native `/v1/systemone` route, under the same rules as every other entry.
3. **The rules check enforces the key budgets** within their team.

The built-in clients (Open WebUI, Node-RED, opencode) stay as they are: they are well-known apps, used by many, and a home that does not want them changes its own setup (owner).

## Goals

- A home lists its apps in `config/home.env`; each gets `key-<app>` in `team-production`, with a budget, the vmodels it may call (a fixed list) and per-minute limits. Its secret is required only in a home that lists it.
- An optional `vmodel-decision` in the example config, with `cloudflare/clef-flash` at DeepInfra as the example model, pinned, fallbacks off, zero data retention, correct non-zero spend.
- The rules check fails when a team's key budgets add up to more than the team's budget, for both teams.
- In the owner's home: `key-les-causeurs`, and budgets where every limit fits and the keys add up to the global $32.

## Non-goals

- No pass-through route (`/openrouter/...`) for any key.
- No `model@host` names for apps: those belong to experiments (arena, promptfoo, short-lived containers).
- No vmodels made for one app: keys tie apps to vmodels, vmodels name kinds of work. More vmodels (such as `vmodel-deep-reasoning`) come later, when needed.
- Open WebUI, Node-RED and opencode do not move to the new app list.
- Nothing in les-causeurs' own code: it changes in its own repository.

## Anti-goals

- A route that lets a client reach models, hosts or prices outside `config/gateway.yaml`.
- A decision model recorded at $0 spend.
- One key able to use up another key's money.
- One home's app, its key or its secret required in another home.

## Approaches considered

For the app's models:

- **General vmodels, chosen per agent in the app (picked by the owner).** The key may call a fixed list of vmodels; each agent picks one. Overlap is fine: several vmodels may point at the same model, and les-causeurs' Rapporteur records which models were really used.
- **vmodels made for the app** (`vmodel-perspective-1` to `-3`). Dropped: app-specific names are hard to maintain.
- **`model@host` names from the app.** Dropped: breaks "clients call vmodels" (`CLAUDE.md`, architecture).

For the app's key:

- **Declared in the home's `config/home.env` (picked by the owner).** General; les-causeurs appears only as the example.
- **Named in `setup-keys.sh`, like opencode.** Dropped: every home would get `key-les-causeurs` and a required secret it has no use for (`CLAUDE.md`: what makes sense in one home belongs to that home).

For the Director:

- **LiteLLM's `/v1/systemone` route (picked).** Native since LiteLLM v1.104.2 (the gateway runs v1.110.4): "normal proxy key auth", budgets, rate limits, spend logs. Its body has OpenRouter's Decisions shape (`state`, a map of named `questions`, types `noul`/`choice`/`score`/`box`), so an app can use one adapter for OpenRouter or the gateway (confirmed against LiteLLM's docs 2026-12-05).
- **`/v1/decisions`.** Dropped: the "OpenAI Decisions" shape (`input`, an array of questions, `predicate`), not OpenRouter's.
- **`/openrouter/alpha/decisions` pass-through.** Dropped: bypasses the allowlist, the pin, zero data retention and the prices.
- **A chat vmodel with structured output** for the Director. The fallback, if `/v1/systemone` cannot be made to follow the rules.

## Decided (owner)

- **App keys in `config/home.env`**, as above; the built-in clients unchanged.
- **A fixed list of vmodels per app key.** A later vmodel reaches an app only when the home adds it to that app's list.
- **The rules check enforces key budgets within their team**, for both teams: in `team-production` Open WebUI, Node-RED, opencode and every app; in `team-experiments` the system tests.
- **The decision model:** `cloudflare/clef-flash` at `deepinfra/fp8` first ($0.019 per million input tokens, output free, 24,576 tokens of context, zero data retention, DeepInfra already allowed). Fallback in the owner's home: `typesafe/jev-1.14` at `typesafe/zdr` ($0.042 per million input, output free, 262,144 tokens), which means adding TypeSafe to the account's allowed providers and `ALLOWED_HOSTS`. The switch happens if Clef Flash fails on the real call or judges worse than Jev in les-causeurs. Prices from OpenRouter's public lists, 2026-12-05: check again before use.
- **The owner's budgets** (the monthly maximum unchanged):

  | | Today | New |
  |---|---|---|
  | Global (`max_budget`) | $32 | $32 |
  | `team-production` | $24 | $31 |
  | `team-experiments` | $2 | $1 |
  | `key-open-webui` | $8 | $8 |
  | `key-node-red` | $4 | $3 |
  | `key-opencode` | $10 | $10 |
  | `key-les-causeurs` | – | $10 |
  | `key-system-tests` | $1 | $1 |

  Each team's keys add up to its budget, and the teams and all the keys to the global $32. The $6 that belonged to no team (headroom for the arena and promptfoo) is used; rebalance when phase 2 starts. Applied in the same `setup-keys.sh` run that creates the key. These are the home's own figures: they go to the owner's `production` repository and the procedure, not to `decisions.md`.
- **OpenRouter's workspace limit:** the owner set a $35 monthly limit on the workspace, reset monthly, on 2026-12-05, besides the key's $35. Recorded in `decisions.md` as a further hard layer at the provider; not yet tested in practice.

## My calls (the owner may correct)

- **The format in `home.env`** (`KEY=VALUE`, read literally, no quotes):

  ```
  APP_KEYS=les-causeurs
  APP_LES_CAUSEURS_BUDGET=10
  APP_LES_CAUSEURS_MODELS=vmodel-simple-agent vmodel-advanced-agent vmodel-simple-chat vmodel-advanced-chat vmodel-coding vmodel-decision
  APP_LES_CAUSEURS_RPM=120
  APP_LES_CAUSEURS_TPM=1000000
  ```

  An app name is lowercase letters, digits and `-`, and not a built-in client's name (`open-webui`, `node-red`, `opencode`, `system-tests`, `system-scripts`). Its key is `key-<app>`, its secret `KEY_<APP>` (upper case, `-` as `_`), its settings `APP_<APP>_*`. `APP_KEYS` absent or empty means no apps. Budget, models and both limits are required for each listed app: every app is an automated client (principle 1).
- **The rules check, for each listed app:** every setting present and valid; every name in its models an entry of kind vmodel in `gateway.yaml` (apps call vmodels only); its budget counted in `team-production`'s sum.
- **Secrets:** `KEY_<APP>` is read from `.env` or secrets-service like the others, and required only for a listed app. `setup-keys.sh` refuses to run when one is missing (exit 1, naming it); nothing else needs it, as the gateway reads keys from Postgres.
- **Routes:** every app key gets the chat routes the other keys have; one whose models include a decision entry also gets `/v1/systemone` and `/systemone`. `key-system-tests` gets them too, for the smoke test. No other key does.
- **An app taken out of `APP_KEYS`:** `setup-keys.sh` does not delete its key (deleting is the owner's step, as in `switch-to-opencode.md`), but lists any key in `team-production` it does not know, so a forgotten key is seen.
- **`vmodel-decision` is optional:** `RAPIDSELECTOR_VMODELS` stays the five. A decision entry is marked in `model_info` (for example LiteLLM's `mode: decisions`; how is the builder's call). The example config gets `vmodel-decision` and its experiment name `clef-flash@deepinfra`.
- **`config/home.example.env`:** `APP_KEYS` empty, with les-causeurs written out below it as a commented example. The level 1 tests use a home file of their own with one app.
- **Per-minute limits for les-causeurs:** 120 requests and 1,000,000 tokens. Each message triggers a listen call for every awake agent, so a salon of 10 makes many calls a minute; the money is capped by the budget, the limits stop a runaway loop from spending the month in minutes.
- **Conditions passed on to les-causeurs** (its repository and the owner's `production` repository, not here): its utility model (titles, summaries) set to `vmodel-simple-agent`, the cheapest its key may call (`decisions.md`, 2026-11-29); its token caps per salon and ceiling on calls in flight as the cap per run, and its upload and knowledge-size limits as the input bound (principle 1); no personal or work data in salons (principle 4).
- **`docs/requirements.md`, programmatic access,** says each use is recorded in `decisions.md`. A home's app is the home's own fact: changed to "in the home's own notes", and `decisions.md` records only what is of use to any home.

## Constraints

- `CLAUDE.md` principle 1: every entry pinned (`provider.order` and `only`, `allow_fallbacks: false`, `zdr: true`, `data_collection: deny`), correct non-zero spend confirmed by a test, a default `max_tokens`, the sum of key budgets within the global budget; principle 2: only the gateway holds provider keys; principle 4.
- `docs/requirements.md`, programmatic access: own key in `team-production`, a cap, calls per run, input size.
- The rules check today requires both prices above zero. A decision model's output price is 0 and correct.

## To find out first, free, in the cloud sandbox (level 1, fake upstream)

On `/v1/systemone` with a pinned entry pointing at `openrouter/cloudflare/clef-flash`:

1. Which upstream path and body LiteLLM sends, and whether the entry's `extra_body.provider` (order, only, allow_fallbacks, zdr, data_collection) reaches the upstream. Also whether the entry's `max_tokens` is forwarded: OpenRouter's Decisions API has no output to limit and may refuse it, so if it is forwarded, decision entries are exempt from the rules check's `max_tokens` (their output is free).
2. Whether `request_guard` runs on this route: a `provider`, `models` or `extra_body` field sent by the client must not reach the upstream.
3. That a key without the decision entry in its models, or without the route, is refused, and that a key may not name a model outside its list.
4. That spend is recorded above zero, at the configured price or at OpenRouter's `usage.cost`; record which. A budget refusal applies on this route as on chat.
5. That calling `vmodel-decision` on `/v1/chat/completions` fails cleanly.

These run before anything else is built. If any of 1 to 4 fails, stop and bring it to the owner: no gateway code of our own and no switch to the chat-vmodel fallback without the owner's decision. The account's settings (zero data retention only, allowed providers) would still hold, but the entry's own pin, the key's model list and non-zero spend are rules. For 5, an error from the gateway or the upstream is enough; a success is brought to the owner too.

## What changes (for the builder)

- `scripts/lib.sh`: reading and checking the app list (`home_env_failures`); each team's key budgets within the team's budget, for both teams, apps included; secrets of listed apps loaded and checked.
- `scripts/setup-keys.sh`: a key per listed app, with its budget, models, limits and routes; `key-system-tests` with the decision route; the list of unknown keys in `team-production`; apps in the summary.
- `scripts/check-prices.sh`: a decision entry may have an output price of 0 and must match a live output price of 0; everything else unchanged.
- `scripts/smoke-test.sh`: every decision entry (`vmodel-decision`, and `clef-flash@deepinfra` with `--all` or `--name`) called on `/v1/systemone` with a tiny decision body, not on chat, with the same check of recorded spend above zero.
- `config/gateway.example.yaml`, `config/home.example.env`, `.env.example` (a commented `KEY_LES_CAUSEURS` as the example of an app's secret).
- `tests/fakes/upstream.py`: answers the decisions path with OpenRouter's Decisions response shape and `usage`. Tests for the app list, the rules, the keys, the decision route and the smoke test; the tests that list the vmodels or the keys follow.
- Docs: `README.md` (keys and secrets), `config/README.md` (the app list), `scripts/README.md`, `docs/user-guide.md` (a new "Add a key for your own app" section; "Change a budget" with apps and the enforced rule), `docs/requirements.md` (programmatic access, as above), `docs/decisions.md` (app keys in `home.env`, decision models through `/v1/systemone`, the enforced key budgets, the workspace limit), `docs/provider-facts.md` (LiteLLM's decision routes, the decision models found, dated 2026-12-05), `docs/roadmap.md` ("Now").
- `docs/test-procedures/home-app-keys.md`: the owner's steps on the host, one at a time, with les-causeurs and the owner's figures as the worked example: pull; the new `home.env` lines and budgets; the decision entries copied from the example into `gateway.yaml`; `KEY_LES_CAUSEURS` added to secrets-service (read `../production/secrets-service` first: a write replaces the whole secret); rules check; `restart gateway`; `setup-keys.sh`; smoke test; one real `/v1/systemone` call on `vmodel-decision` with `KEY_LES_CAUSEURS` (a fraction of a cent); next day `reconcile.sh`. The real call and the reconcile show what only the host can: that OpenRouter accepts Clef Flash on this route, that its activity lists decision calls, and what DeepInfra charges (its endpoint showed a `discount` of 0.5 on 2026-12-05, of unknown meaning, so the charge may be half the listed price, which `reconcile.sh` would flag). Check that the home's Grafana key-budget alerts cover the new key (the `production` repository). The switch to Jev written out as a branch. Handing the key to les-causeurs is done in its own setup.

## Left to the builder

The test layout, the exact decision body in the smoke test and the fake, how a decision entry is marked, how the app list is parsed, and the wording of the docs.
