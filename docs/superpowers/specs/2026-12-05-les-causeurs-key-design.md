# A key for les-causeurs, and a decision model in the gateway

Owner's request, 2026-12-05. Deleted once merged and verified.

## Intent

les-causeurs (the owner's own app, repository `les-causeurs`) is a salon where 5 to 10 AI agents talk about a subject to find new insights. Different perspectives help, so some agents should run on different models: models trained differently have different biases. It will run in production, autonomously once a salon is started, possibly for many turns.

It needs two things from the gateway:

1. **Chat models for the agents**, the Rapporteur, listening and small utility jobs. The app's model dropdown lists what `/v1/models` returns for its key.
2. **A decision model for the Director**, which decides who speaks: a model that answers typed questions (choice, score, yes/no) with probabilities instead of text. "The model judges, rules decide": the app's rules pick the speaker from the scores, and the rules alone take over when a decision call fails.

## Goals

- `key-les-causeurs` in `team-production`, with a $10 monthly budget in the owner's home, per-minute limits, and the vmodels it may call.
- `vmodel-decision`, a new vmodel for decision models, reached through LiteLLM's native `/v1/systemone` route, under the same rules as every other entry: pinned host, fallbacks off, zero data retention, correct non-zero spend.
- The owner's budgets rebalanced so every rule holds (below).

## Non-goals

- No pass-through route (`/openrouter/...`) for any key.
- No `model@host` names for les-causeurs: those belong to experiments (arena, promptfoo, short-lived containers).
- No vmodels made for one app. Keys tie apps to vmodels; vmodels name kinds of work. More vmodels (such as `vmodel-deep-reasoning`) come later, when needed.
- Nothing in les-causeurs' own code: it changes in its own repository.

## Anti-goals

- A route that lets a client reach models, hosts or prices outside `config/gateway.yaml`.
- A decision model recorded at $0 spend.
- One key able to use up another key's money.

## Approaches considered

- **A. General vmodels, chosen per agent in the app (picked by the owner).** The key may call the general vmodels; each agent picks one. Overlap is fine: several vmodels may point at the same model, and the app's Rapporteur records which models were really used.
- **B. vmodels made for les-causeurs** (`vmodel-perspective-1` to `-3`, each a different model family). Dropped: app-specific names are hard to maintain, and the keys already tie apps to vmodels.
- **C. `model@host` names straight from the app.** Dropped: breaks "clients call vmodels" (`CLAUDE.md`, architecture); a host change would need a change in the app.

For the Director:

- **LiteLLM's `/v1/systemone` route (picked).** Native since LiteLLM v1.104.2 (the gateway runs v1.110.4): "normal proxy key auth", budgets, rate limits, spend logs. Its body has OpenRouter's Decisions shape (`state`, a map of named `questions`, types `noul`/`choice`/`score`/`box`), so the app can use one adapter for OpenRouter or the gateway (les-causeurs' session, confirmed against LiteLLM's docs 2026-12-05).
- **`/v1/decisions`.** Dropped: the "OpenAI Decisions" shape (`input`, an array of questions, `predicate`), not OpenRouter's.
- **`/openrouter/alpha/decisions` pass-through** (in les-causeurs' architecture). Dropped: bypasses the allowlist, the pin, zero data retention and the prices.
- **A chat vmodel with structured output** for the Director. The fallback, if `/v1/systemone` cannot be made to follow the rules.

## Decided

- **Model behind `vmodel-decision`:** `cloudflare/clef-flash` at `deepinfra/fp8` first ($0.019 per million input tokens, output free, 24,576 tokens of context, zero data retention, DeepInfra already allowed). Fallback: `typesafe/jev-1.14` at `typesafe/zdr` ($0.042 per million input, output free, 262,144 tokens), which means adding TypeSafe to the account's allowed providers and to `ALLOWED_HOSTS` (the owner accepts this as the fallback). The switch happens if Clef Flash fails on the real call, or judges worse than Jev in les-causeurs. Prices from OpenRouter's public lists, 2026-12-05: check again before use.
- **The owner's budgets** (no change to the monthly maximum):

  | | Today | New |
  |---|---|---|
  | Global (`max_budget`) | $32 | $32 |
  | `team-production` | $24 | $30 |
  | `team-experiments` | $2 | $2 |
  | `key-open-webui` | $8 | $7 |
  | `key-node-red` | $4 | $3 |
  | `key-opencode` | $10 | $10 |
  | `key-les-causeurs` | – | $10 |
  | `key-system-tests` | $1 | $1 |

  Production's keys add up to its $30, the teams to the global $32. The $6 that belonged to no team (headroom for the arena and promptfoo) is used; rebalance when phase 2 starts. Applied in the same `setup-keys.sh` run that creates the key.
- **OpenRouter's workspace limit:** the owner set a $35 monthly limit on the workspace, reset monthly, on 2026-12-05, besides the key's $35. Recorded in `decisions.md`; not yet tested in practice.
- **A fixed list of vmodels for `key-les-causeurs`** (owner): the six by name, the five plus `vmodel-decision`, as the other keys have. A later vmodel is added to its list only by the owner's decision, never automatically.
- **The rules check enforces that each team's key budgets add up to no more than the team's budget** (owner), for both teams: Open WebUI, Node-RED, opencode and les-causeurs within `team-production`; system tests within `team-experiments`. The docs state this rule today; nothing checks it.

## My calls (the owner may correct)

- **Background calls:** the app's utility model (tile summaries, titles, document summaries) should be `vmodel-simple-agent`, the cheapest its key may call (`decisions.md`, 2026-11-29). A setting in the app, recorded as a condition. The listening model is part of the salon, not a background call: the app's choice.
- **Its routes:** the chat routes the other keys have, plus `/v1/systemone` and `/systemone`. No other key gets `/v1/systemone`, apart from what the smoke test needs (below).
- **Per-minute limits in `home.env`:** `LES_CAUSEURS_RPM=120`, `LES_CAUSEURS_TPM=1000000` in the owner's home. Each message triggers a listen call for every awake agent, so a salon of 10 makes many calls a minute; the money is capped by the budget, the limits stop a runaway loop from spending the month in minutes.
- **`vmodel-decision` joins the required vmodels** (`RAPIDSELECTOR_VMODELS` in `scripts/lib.sh`), as every client's key exists in every home. The example config gets `vmodel-decision` and its `clef-flash@deepinfra` experiment name.
- **Example budgets:** `BUDGET_KEY_LES_CAUSEURS=1` in `config/home.example.env`, fitting the example's `team-production` of $6 (Open WebUI 2, Node-RED 1, opencode 2, les-causeurs 1).
- **les-causeurs' own limits** (principle 1, automated clients): its token caps per salon and its ceiling on calls in flight are the cap per run; its knowledge-size warning and upload limit bound the input. Recorded in `decisions.md` as conditions, to confirm in its repository.

## Constraints

- `CLAUDE.md` principle 1: every entry pinned (`provider.order` and `only`, `allow_fallbacks: false`, `zdr: true`, `data_collection: deny`), correct non-zero spend confirmed by a test, a default `max_tokens`, the sum of key budgets within the global budget; principle 2: only the gateway holds provider keys; principle 4: no personal or work data in salons.
- `docs/requirements.md`, programmatic access: own key in `team-production`, cap, calls per run, input size; recorded in `decisions.md`.
- The rules check today requires both prices above zero. A decision model's output price is 0 and correct.

## To find out, free, in the cloud sandbox (level 1, fake upstream)

On `/v1/systemone` with a pinned entry pointing at `openrouter/cloudflare/clef-flash`:

1. Which upstream path and body LiteLLM sends, and whether the entry's `extra_body.provider` (order, only, allow_fallbacks, zdr, data_collection) reaches the upstream. Also whether the entry's `max_tokens` is forwarded: OpenRouter's Decisions API has no output to limit and may refuse it, so if it is forwarded, decision entries are exempt from the rules check's `max_tokens` (their output is free).
2. Whether `request_guard` runs on this route: a `provider`, `models` or `extra_body` field sent by the client must not reach the upstream.
3. That a key without `vmodel-decision` in its models, or without the route, is refused, and that a key with it may not name another model.
4. That spend is recorded above zero, at the configured price or at OpenRouter's `usage.cost`; record which. A budget refusal applies on this route as on chat.
5. That calling `vmodel-decision` on `/v1/chat/completions` fails cleanly.

These checks run first, before anything else is built. If any of 1 to 4 fails, stop and bring it to the owner (my call): no gateway code of our own and no switch to the chat-vmodel fallback without the owner's decision. The account's settings (zero data retention only, DeepInfra and CoreWeave allowed) would still hold, but the entry's own pin, the key's model list and non-zero spend are rules. For 5, an error from the gateway or the upstream is enough; a success is brought to the owner too.

## What changes (for the builder)

- `scripts/lib.sh`: `vmodel-decision` in `RAPIDSELECTOR_VMODELS`; the new settings `BUDGET_KEY_LES_CAUSEURS`, `LES_CAUSEURS_RPM`, `LES_CAUSEURS_TPM` in the required `home.env` settings; the rules check (`home_env_failures`) fails when a team's key budgets add up to more than the team's budget, for both teams, with bats tests (today it checks only the teams against the global budget).
- `scripts/setup-keys.sh`: `key-les-causeurs` (value from secret `KEY_LES_CAUSEURS`) with its models, budget, limits and routes.
- `.env.example` and `RAPIDSELECTOR_SECRETS` in `scripts/lib.sh` (which `rapidselector.sh` reads, so it becomes a required secret): `KEY_LES_CAUSEURS`.
- `scripts/check-prices.sh`: a decision entry (marked in `model_info`, e.g. LiteLLM's `mode: decisions`) may have an output price of 0, and must match a live output price of 0; everything else unchanged. Whether `max_tokens` is required on a decision entry: builder's call, kept if harmless.
- `scripts/smoke-test.sh`: every decision entry (`vmodel-decision`, and `clef-flash@deepinfra` with `--all` or `--name`) called on `/v1/systemone` with a tiny decision body, not on chat, with the same check of recorded spend above zero; `key-system-tests` gets the route for it.
- The tests that list the vmodels or the keys (for example `tests/gateway.bats`, `tests/keys.bats`) follow the sixth vmodel and the new key.
- `config/gateway.example.yaml`, `config/home.example.env`: the entries and settings above.
- `tests/fakes/upstream.py`: answers the decisions path with OpenRouter's Decisions response shape and `usage`.
- Docs: `README.md` (key table, addresses), `config/README.md`, `scripts/README.md`, `docs/user-guide.md` ("Change a budget" lists the new key), `docs/requirements.md` if needed, `docs/decisions.md` (the use case, its key, budget and conditions; the workspace limit), `docs/provider-facts.md` (LiteLLM's decision routes, the decision models found, dated 2026-12-05), `docs/roadmap.md` ("Now").
- `docs/test-procedures/les-causeurs-key.md`: the owner's steps on the host, one at a time: pull, edit `home.env` and `gateway.yaml` (copy the example's decision entries), add `KEY_LES_CAUSEURS` to secrets-service (read `../production/secrets-service` first: a write replaces the whole secret), rules check, `restart gateway`, `setup-keys.sh`, smoke test, one real `/v1/systemone` call on `vmodel-decision` (a fraction of a cent), next day `reconcile.sh`. Follow `switch-to-opencode.md`'s pattern: the new secret and the new `home.env` settings are in place before the first `rapidselector.sh` command after the pull, since both become required. The real call and the next day's `reconcile.sh` also show what only the host can: that OpenRouter accepts Clef Flash on this route, that its activity lists decision calls, and what DeepInfra charges (its endpoint showed a `discount` of 0.5 on 2026-12-05, of unknown meaning, so the charge may be half the listed price, which `reconcile.sh` would flag). Check that the home's Grafana key-budget alerts cover the new key (the owner's `production` repository). Handing the key to les-causeurs is done in its own setup. With the switch to Jev written out as a branch.

## Left to the builder

The test layout, the exact decision body in the smoke test and the fake, how a decision entry is marked, and the wording of the docs.
