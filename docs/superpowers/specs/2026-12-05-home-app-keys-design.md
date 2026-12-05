# A home's own app keys

Owner's request, 2026-12-05. Deleted once merged and verified.

## Intent

The owner is building les-causeurs (its own repository), a salon where 5 to 10 AI agents talk about a subject to find new insights. Different perspectives help, so some agents run on different models: models trained differently have different biases. It runs in production, autonomously once a salon is started, possibly for many turns. It needs a key and chat vmodels for its agents. Its Director, which decides who speaks, was to use a decision model through the gateway; that is dropped (below, "The decision model, dropped"), and how the Director judges is les-causeurs' own choice.

Other homes do not run les-causeurs. So what is built here is general, and les-causeurs is only the example:

1. **A home's own app keys:** a home declares its own apps in `config/home.env`, and `setup-keys.sh` makes a key for each. No app of one home is named in the scripts.
2. **The rules check enforces the key budgets** within their team.

The built-in clients (Open WebUI, Node-RED, opencode) stay as they are: they are well-known apps, used by many, and a home that does not want them changes its own setup (owner).

## Goals

- A home lists its apps in `config/home.env`; each gets `key-<app>` in `team-production`, with a budget, the vmodels it may call (a fixed list) and per-minute limits. Its secret is required only in a home that lists it.
- The rules check fails when a team's key budgets add up to more than the team's budget, for both teams.
- In the owner's home: `key-les-causeurs`, and budgets where every limit fits and the keys add up to the global budget.

## Non-goals

- No pass-through route (`/openrouter/...`) for any key.
- No `model@host` names for apps: those belong to experiments (arena, promptfoo, short-lived containers).
- No vmodels made for one app: keys tie apps to vmodels, vmodels name kinds of work. More vmodels (such as `vmodel-deep-reasoning`) come later, when needed.
- Open WebUI, Node-RED and opencode do not move to the new app list.
- Nothing in les-causeurs' own code: it changes in its own repository.

## Anti-goals

- A route that lets a client reach models, hosts or prices outside `config/gateway.yaml`.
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

## Decided (owner)

- **App keys in `config/home.env`**, as above; the built-in clients unchanged.
- **A fixed list of vmodels per app key.** A later vmodel reaches an app only when the home adds it to that app's list.
- **The rules check enforces key budgets within their team**, for both teams: in `team-production` Open WebUI, Node-RED, opencode and every app; in `team-experiments` the system tests.
- **The owner's budgets:** rebalanced so each team's keys add up to its budget and all the keys to the global budget, with the monthly maximum unchanged and a key of $10 for les-causeurs. The figures are the home's own: they are in the owner's private `production` repository, not in this public one. Applied in the same `setup-keys.sh` run that creates the key.
- **OpenRouter's workspace limit:** OpenRouter can also limit a workspace's spend, with a monthly reset, besides the key's limit (the owner set one on 2026-12-05; the value is in the `production` repository). Recorded in `decisions.md` as a further hard layer at the provider, in general terms; not yet tested in practice.

## My calls (the owner may correct)

- **The format in `home.env`** (`KEY=VALUE`, read literally, no quotes):

  ```
  APP_KEYS=les-causeurs
  APP_LES_CAUSEURS_BUDGET=10
  APP_LES_CAUSEURS_MODELS=vmodel-simple-agent vmodel-advanced-agent vmodel-simple-chat vmodel-advanced-chat vmodel-coding
  APP_LES_CAUSEURS_RPM=120
  APP_LES_CAUSEURS_TPM=1000000
  ```

  An app name is lowercase letters, digits and `-`, and not a built-in client's name (`open-webui`, `node-red`, `opencode`, `system-tests`, `system-scripts`). Its key is `key-<app>`, its secret `KEY_<APP>` (upper case, `-` as `_`), its settings `APP_<APP>_*`. `APP_KEYS` absent or empty means no apps. Budget, models and both limits are required for each listed app: every app is an automated client (principle 1).
- **The rules check, for each listed app:** every setting present and valid; every name in its models an entry of kind vmodel in `gateway.yaml` (apps call vmodels only); its budget counted in `team-production`'s sum.
- **Secrets:** `KEY_<APP>` is read from `.env` or secrets-service like the others, and required only for a listed app. `setup-keys.sh` refuses to run when one is missing (exit 1, naming it); nothing else needs it, as the gateway reads keys from Postgres.
- **Routes:** every app key gets the chat routes the other keys have, and no other.
- **An app taken out of `APP_KEYS`:** `setup-keys.sh` does not delete its key (deleting is the owner's step, as in `switch-to-opencode.md`), but lists any key in `team-production` it does not know, so a forgotten key is seen.
- **`config/home.example.env`:** `APP_KEYS` empty, with les-causeurs written out below it as a commented example. The level 1 tests use a home file of their own with one app.
- **Per-minute limits for les-causeurs (the commented example):** 120 requests and 1,000,000 tokens. Each message triggers a listen call for every awake agent, so a salon of 10 makes many calls a minute; the money is capped by the budget, the limits stop a runaway loop from spending the month in minutes.
- **Conditions passed on to les-causeurs** (its repository and the owner's `production` repository, not here): its utility model (titles, summaries) set to `vmodel-simple-agent`, the cheapest its key may call (`decisions.md`, 2026-11-29); its token caps per salon and ceiling on calls in flight as the cap per run, and its upload and knowledge-size limits as the input bound (principle 1); no personal or work data in salons (principle 4); decision models are not available from the gateway, for now.
- **`docs/requirements.md`, programmatic access,** says each use is recorded in `decisions.md`. A home's app is the home's own fact: changed to "in the home's own notes", and `decisions.md` records only what is of use to any home.

## Constraints

- `CLAUDE.md` principle 1: every entry pinned (`provider.order` and `only`, `allow_fallbacks: false`, `zdr: true`, `data_collection: deny`), correct non-zero spend confirmed by a test, a default `max_tokens`, the sum of key budgets within the global budget; principle 2: only the gateway holds provider keys; principle 4.
- `docs/requirements.md`, programmatic access: own key in `team-production`, a cap, calls per run, input size.

## The decision model, dropped (2026-12-05)

The plan's first task was a free check, at level 1 against the fake upstream, of LiteLLM v1.110.4's `/v1/systemone` with a pinned `vmodel-decision` (`cloudflare/clef-flash` at DeepInfra). It stopped the work: LiteLLM builds that route's upstream body from the decision fields alone (`model`, `state`, `questions`) and sends it to OpenRouter's `/api/alpha/decisions`, so the entry's `provider` object (order, only, allow_fallbacks, zdr, data_collection) never arrives. The host cannot be pinned, and OpenRouter's Decisions API documents no per-request `zdr` field either. Key model lists, routes, budgets and non-zero spend (at the configured price) did hold. Details in `docs/provider-facts.md`; the tests are on the branch `decisions-gate`.

The owner decided: no decision vmodel or decision entry for now; the app keys go ahead without them; les-causeurs is told that decision models are not available from the gateway in a way that keeps the principles, and decides itself how its Director judges. Parked in `docs/roadmap.md`, to look at again when LiteLLM forwards the provider object on that route and zero data retention can be required on it.

## What changes (for the builder)

- `scripts/lib.sh`: reading and checking the app list (`home_env_failures`); each team's key budgets within the team's budget, for both teams, apps included; secrets of listed apps loaded and checked.
- `scripts/check-prices.sh`: passes the config's vmodel names to the app check.
- `scripts/setup-keys.sh`: a key per listed app, with its budget, models, limits and routes; the list of unknown keys in `team-production`; apps in the summary.
- `config/home.example.env`, `.env.example` (a commented `KEY_LES_CAUSEURS` as the example of an app's secret).
- Tests for the app list, the rules and the keys.
- Docs: `README.md` (keys and secrets), `config/README.md` (the app list), `scripts/README.md`, `docs/user-guide.md` (a new "Add a key for your own app" section; "Change a budget" with apps and the enforced rule), `docs/requirements.md` (programmatic access, as above), `docs/decisions.md` (app keys in `home.env`, the enforced key budgets, the workspace limit), `docs/roadmap.md` ("Now"), `CLAUDE.md` and `config/notes.example.md` (a home's own notes in `config/notes.md`, approved by the owner 2026-12-05).
- `docs/test-procedures/home-app-keys.md`: the steps on the host, one at a time, general, with les-causeurs and the example's figures as the example app (this repository is public: nothing specific to the owner's home; the owner's figures and steps tied to the owner's own services stay in the `production` repository): pull; `KEY_LES_CAUSEURS` added to `.env` or the secret store (with secrets-service, a write replaces the whole secret: read, merge, write back); the new `home.env` lines and budgets; rules check; `setup-keys.sh`; one real call with `KEY_LES_CAUSEURS` on its cheapest vmodel (a fraction of a cent), and one refused on a vmodel not in its list. With the metrics integration, check that the key-budget alerts cover the new key. Handing the key to les-causeurs is done in its own setup.

## Left to the builder

The test layout, how the app list is parsed, and the wording of the docs.
