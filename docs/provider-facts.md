# Provider facts

Dated observations about providers, models, prices and tool behaviour. These change quickly: check against the current documentation before relying on them, and add a new dated entry rather than silently editing an old one.

## OpenRouter

### From the owner's research, 2026-11-02
- Broker: requests are served by upstream hosts such as DeepInfra.
- A 5.5% fee is charged when buying credits.
- The docs list a 402 error when the balance cannot cover a request, but also mention negative balances.
- Prompts and responses are not logged by default, but metadata such as token counts and timestamps is stored. An opt-in to prompt logging gives a 1% discount.
- `GET /api/v1/key` returns the key's limit, remaining limit and usage. `GET /api/v1/credits` returns total credits and total usage, and requires the management key.
- Kill switch: `PATCH /api/v1/keys/{hash}` with `disabled: true` disables a key.
- The `X-OpenRouter-Metadata: enabled` header reports which host served a request.
- Catalog price and host price can differ: `gpt-oss-120b` was listed at $0.15/$0.60 per million tokens (in/out), while DeepInfra charged $0.037/$0.17.

### Checked in the docs, 2026-11-03
Sources: https://openrouter.ai/docs/api-reference/limits and https://openrouter.ai/docs/features/provisioning-api-keys
- **Key limit resets:** a key's credit limit can reset daily, weekly or monthly ("optional daily/weekly/monthly limit resets"), or never. Spend windows are UTC: a monthly one resets on the first of the month at 00:00 UTC.
- **Errors:** a key whose limit is exhausted gets 402. 403 is for organisation and workspace guardrail budgets, which a personal account does not use.
- **Negative balance:** "If your account has a negative credit balance, you may see […] errors, including for free models." (The error code is missing from the fetched page text.) How far below zero a balance can go is not stated.
- **In-flight spending budget:** OpenRouter estimates each paid request's cost up front (input tokens plus `max_tokens`, or a fixed cap when `max_tokens` is not set) and holds it against the balance while the request runs. A request that does not fit is rejected before it reaches a host, with `limit_source` in the error's metadata.
- **Management keys, where they are made (checked 2026-11-07, https://openrouter.ai/docs/guides/overview/auth/management-api-keys):** the dashboard's Management API Keys page, `https://openrouter.ai/settings/management-keys`, then "Create New Key": "Enter a name and choose an expiration". The value is shown once ("You will not be able to see it again"). The page names no limit field for the management key itself; `limit` and `limit_reset` belong to the keys it creates.
- **Management keys:** "cannot be used to make API calls to OpenRouter's completion endpoints". A leaked one "could create, edit and delete the API keys in your account". OpenRouter recommends an expiry date on every management key; the expiry cannot be changed after creation, and an expired key gets `401 API key expired`.

### Checked in the docs, 2026-11-04
Sources: https://openrouter.ai/docs/api-reference/limits and https://openrouter.ai/docs/api-reference/errors. The fetched text has blanks where some status codes belong; the codes below come from the pages' JSON examples and lists.
- **In-flight spending budget:** "a fraction of your current credit balance, up to a fixed ceiling". The fraction, the ceiling and the fixed cap used when `max_tokens` is not set are not published.
- **Who is subject to it:** prepaid accounts whose balance is below a threshold (not published) and, during the rollout, newer accounts without a spending history. A balance at or above the threshold is exempt. So what a small balance on a new account shows may not hold for a larger one.
- **In-flight refusals, 402:** `"reason": "in_flight_budget_exhausted"` with `"limit_source": "openrouter_in_flight_budget"` is temporary, "can occur with no request still running", and has a `Retry-After` header. `"reason": "weight_exceeds_budget"` with `"limit_source": "openrouter_credits"` means one request's estimate is larger than the whole budget, and retrying will not help: lower `max_tokens` or add credits.
- **`limit_source` on a 402:** `openrouter_in_flight_budget`, `openrouter_key_limit` ("the API key's credit limit is exhausted") or `openrouter_credits`.
- **The docs give both 402 and 403 for a spent key limit.** "Handling 402 errors" lists `openrouter_key_limit`, while the budget section says "the key's own limit" gets a 403 before reaching a provider, with `"scope": "key_limit"`. Level 3 shows which one is real. This qualifies the 2026-11-03 entry above.
- Whether in-flight holds count against a key's `limit_remaining` is not stated. Holds are described only against the account's balance.

### Key limits in practice, 2026-11-05
Source: D1 (`decisions.md`, "Tested in practice"), a new account with a $5 balance.
- A spent key limit is refused with **403**, not 402: `"limit_source": "openrouter_key_limit"`, `"scope": "key_limit"`, and `limit_usd`, `spend_usd` and `resets_at` in the metadata. This settles the conflict in the 2026-11-04 entry above, for this account.
- The limit is checked against spend already counted. Five calls at once, then five more, then five more, on a $0.05 limit: all 15 were answered and charged in full, $0.0932, and the next call afterwards was refused. The delay was not measured.
- `GET /api/v1/key` with the key itself showed `limit`, `limit_reset`, `limit_remaining` (0 when spent, not negative), `usage`, `usage_daily`, `usage_weekly`, `usage_monthly`, and `budgets` and `effective_budget`, where `remaining_usd` was negative (−0.0432). No prompt is sent, and no charge was seen.

### Management API, checked in the docs 2026-11-05
Sources: https://openrouter.ai/docs/guides/overview/auth/management-api-keys, https://openrouter.ai/docs/api/api-reference/api-keys/get-a-single-api-key.md, .../update-an-api-key.md, .../list-api-keys.md, https://openrouter.ai/docs/api/api-reference/credits/get-remaining-credits.md, https://openrouter.ai/docs/api/api-reference/analytics/get-user-activity-grouped-by-endpoint.md. Not yet tried.
- **One key:** `GET /api/v1/keys/{hash}` with the management key gives `limit`, `limit_remaining`, `limit_reset`, `usage`, `usage_daily`, `usage_weekly` (UTC, Monday to Sunday), `usage_monthly`, `disabled`, `expires_at`, `last_used_at` and a masked `label`. `hash` is not the key itself. `GET /api/v1/keys` lists keys (`include_disabled`, `include_expired`). Answers question 18.
- **Disable and enable:** `PATCH /api/v1/keys/{hash}` with `{"disabled": true}` or `{"disabled": false}`. The docs do not say how quickly it takes effect.
- **Balance:** `GET /api/v1/credits`, management key only, gives `total_credits` and `total_usage`; the balance is the difference, which the page does not spell out.
- **Usage per model:** `GET /api/v1/activity`, management key only: one row per day, model and endpoint, with `provider_name`, `requests`, tokens and `usage` in USD, for the last 30 completed UTC days, so not today. Filter with `api_key_hash`.
- **Account settings:** no endpoint for zero data retention, allowed providers, data training or auto top-up. `/api/v1/organization/settings` exists, but has only a model-catalog filter and returns 404 for a personal account.
- **Expiry:** fixed at creation and cannot be changed; afterwards every request gets `401` "API key expired". A non-management key on these routes gets 403 "Only management keys can perform this operation".
- **Disabled keys in the list, checked in the docs 2026-11-06** (https://openrouter.ai/docs/api/api-reference/api-keys/list-api-keys.md): `GET /api/v1/keys` takes `include_disabled` and `include_expired`. Expired keys are "excluded by default"; for disabled keys no default is written, but the example value is `false`, so a disabled key is assumed to be left out unless `include_disabled=true` is sent. The level 1 fake does the same. The list has no pagination metadata (`offset` only).
- **A disabled key on a chat call, checked in the docs 2026-11-06** (https://openrouter.ai/docs/api-reference/errors): "401: Invalid credentials (OAuth session expired, disabled/invalid API key)". The exact body for a disabled key is not documented; the level 1 fake answers `{"error": {"code": 401, "message": "Invalid credentials"}}`.
- **After level 2, the gateway cools down, tried at level 1 on LiteLLM v1.106.6, 2026-11-06** (level 1 tests since removed; fake upstream): a call that gets the upstream's 401 puts the model group in LiteLLM's cooldown. For about 5 seconds after the key is enabled again, calls get `429` "No deployments available for selected model ... All deployments for selected model are in cooldown", then `200`. No cooldown setting is in `config/gateway.yaml`, so this is LiteLLM's default.
- **`/api/v1/activity`'s `provider_name` is the full endpoint tag, seen live on 2026-11-07** (the real account): `siliconflow/fp8`, `deepinfra/bf16`, `coreweave/fp4`, the same form as `provider.order` in `config/gateway.yaml`, not a display name. `model` is the OpenRouter model id without `openrouter/` (e.g. `openai/gpt-oss-120b`). A test sample that guessed a display name (`"DeepInfra"`) caused a bug.

### Low balance and latency, 2026-11-08
Source: the owner, then https://openrouter.ai/docs/features/latency-and-performance (credit balance section).
- OpenRouter makes extra database checks when the balance is low ("single digit dollars") or a key is near its credit limit, and expires caches more aggressively, which adds latency until credits are added. Its suggested fix, auto top-up with a higher threshold, is ruled out here (`CLAUDE.md`, principle 1). No exact threshold is given beyond "single digit", so `status.sh` warns below $10 (`scripts/jq/status.jq`). Speed measured in these conditions is not comparable.

### Dashboard and settings, checked in the docs 2026-11-10
For `docs/onboarding.md`; read through a fetch helper. The dashboard's own pages need a sign-in, so their layout is checked in the walkthrough, not here. Sources: https://openrouter.ai/docs/faq, `/docs/guides/overview/auth/management-api-keys.md`, `/docs/guides/privacy/data-collection.md`, `/docs/guides/features/zdr.md`, `/docs/guides/routing/provider-selection.md`.
- **Credits:** topped up by hand or by auto top-up below a threshold. A refund can be asked for within 24 hours of a purchase, from `/settings/credits`. "We reserve the right to expire unused credits after one year of purchase", another reason to keep the balance small.
- **Activity:** usage can be filtered "by model, provider and api key".
- **Two places for logging and training:** the privacy settings hold "OpenRouter Use of Inputs/Outputs", off by default, which gives "a 1% discount on all model usage" when on; and a separate **"Private Input & Output Logging"**, off by default, now lives under Observability (`/workspaces/default/observability`). The FAQ ties the discount to a prompt-logging opt-in at `/settings/preferences`; the pages disagree, so both places are checked in the walkthrough. Checked 2026-11-11 by the owner: `/settings/preferences` has no such opt-in; both switches are where the privacy guide says. On `/settings/privacy` the section is now "Data Training", four switches: "Allow paid endpoints that train on request data", "Allow free endpoints that train on request data", "Allow free endpoints that publish prompts", and "Allow 1% data discount in workspaces" ("Allow workspaces to consent to OpenRouter using your inputs/outputs to improve the product. Each workspace consents separately."). The first three steer routing, "separate from Zero Data Retention". Two-factor authentication is at Account, User, Security.
- **Zero data retention** is set per model group at `/settings/privacy` (Anthropic, OpenAI, Google, SpaceXAI, All other models). The account-wide allowed-provider list "acts as a ceiling"; a request no provider satisfies fails with 404.
- **Management keys** are listed at `/settings/management-keys`; the expiry is fixed at creation, and the docs recommend setting one. Expired keys stay listed until deleted.
- **Two-factor authentication:** not found in the docs read. Account deletion is under Settings, Manage Account, Security, the likely place.
- **Workspaces, 2026-11-11** (https://openrouter.ai/docs/guides/features/workspaces, and the owner's dashboard): "Every API key lives in a workspace", and inference keys are listed under Workspace in the menu. Privacy settings and allowed providers are account-level, a ceiling on every workspace. The guide says nothing on renaming; the owner renamed the Default workspace, and the address still starts with `default` and carries an id. Deleting the Default workspace is permanent and "immediately disables every unscoped inference API key on the account".
- **Routers, 2026-11-11** (https://openrouter.ai/docs/guides/routing/routers/overview.md, `/auto-router`, `/jev-router.md`, `/docs/guides/community/jev.md`, and `GET /api/v1/models`): "A model router picks which model handles each request"; then OpenRouter chooses among the providers hosting it. A router acts only when a call sends its slug as the `model` (`openrouter/auto`, `openrouter/auto-code`, `typesafe/jev-router`), or an author alias such as `<author>/auto` where one exists. "Routers don't add a routing fee", and the pool stays within zero data retention requirements and provider restrictions. The catalogue gives routers price `-1`, no fixed price. Jev (`typesafe/jev-1.14`, TypeSafe) is a decision model, not an LLM: it answers typed questions with probabilities and writes no free text. The docs read do not say whether Jev Router's decision is billed on top of the chosen model.

### Credit purchase, 2026-11-04
Sources: the owner's first top-up, and https://openrouter.ai/pricing.
- **$5.00 of credit cost $7.25** from Norway, and the balance showed exactly $5.00. The breakdown was not read from the receipt. ($5 + $0.80) × 1.25 gives exactly $7.25, while 5.5% and 25% VAT alone would give $6.59, so a minimum fee of about $0.80 is likely. The pricing page does not state one.
- The pricing page: "OpenRouter's fee is charged when you buy credits, 5.5% on Standard and 8% on Business, never on individual requests". "Prices are exclusive of applicable taxes. Where required, VAT/GST may be added on invoices." "Standard and Business have no minimums and no lock-in."

### Safety Retention, checked 2026-11-04
Sources: https://openrouter.ai/docs/guides/features/zdr, `GET /api/v1/endpoints/zdr` and the account's settings page.
- **Safety Retention is not zero data retention:** "OpenRouter or a provider may retain prompts and responses from any request, whether flagged or not, only to detect, investigate, and prevent abuse." Not used for training.
- **`provider.zdr: true` depends on the account:** "the request will only be routed to ZDR endpoints, plus Safety Retention endpoints if your settings allow them", and "self-serve accounts allow Safety Retention and enterprise accounts use ZDR only". So zero data retention needs `ZDR only` in the account's settings, under "All other models" and "Google".
- **The public list includes those endpoints,** marked `safety_retention: true`. All 11 pinned endpoints had `false` on this date. `scripts/check-prices.sh` now fails on `true`.
- **Zero data retention has an exception:** "no routine storage of prompts or responses after processing, apart from the CSAM exception described on this page". The page also mentions a planned change dated 2026-10-27, not checked further.
- **Not stated:** whether Gemma on CoreWeave counts as a Google model in the account setting. The account's eligibility count stayed at 121 models after choosing `ZDR only`; each model was not looked up by name.

### Endpoints of the four new vmodel entries, 2026-11-29
Source: `https://openrouter.ai/api/v1/models/<id>/endpoints` (public, no key). Prices in USD per million tokens, input / output; they match the prices in the spec, checked 2026-11-12 with `check-prices.sh`.
- `openai/gpt-oss-120b` at `deepinfra/bf16`: $0.037 / $0.17.
- `deepseek/deepseek-v4.1-flash` at `deepinfra/fp8`: $0.14 / $0.42 (also `deepinfra/fp8/flex` $0.112 / $0.336 and `deepinfra/fp8/priority` $0.21 / $0.63, not used).
- `qwen/qwen3-coder-30b-a3b-instruct` at `siliconflow/fp8`: $0.07 / $0.28.
- `meta-llama/llama-3.1-8b-instruct` at `deepinfra/fp8`: $0.02 / $0.04.

### Endpoints that lost zero data retention or went away, seen 2026-11-29
Source: `scripts/check-prices.sh` on the switch day, then `https://openrouter.ai/api/v1/endpoints/zdr` (956 endpoints) and `https://openrouter.ai/api/v1/models/<id>/endpoints`, both public. Prices in USD per million tokens, input / output. The per-model list above does not say whether an endpoint has zero data retention, so it missed this; the price check reads the zero data retention list and caught it.
- **SiliconFlow has no endpoint left on the zero data retention list** (it had on 2026-11-12). `qwen/qwen3-coder-30b-a3b-instruct` is still served at `siliconflow/fp8` ($0.07 / $0.28), without zero data retention; its only such endpoint is `amazon-bedrock/us-west-2` ($0.15 / $0.60). `qwen/qwen3.8-2.4t-a95b` is no longer served by SiliconFlow at all; its zero data retention endpoints are `fireworks` and `venice` ($2 / $6).
- **`meta-llama/llama-3.2-1b-instruct` has no endpoints at all.**
- With `zdr: true`, calls to these entries are refused and cost nothing; they just stop working.
- **In the owner's home:** `vmodel-coding` became a copy of `deepseek-v4.1-flash@deepinfra`, the experiment names `qwen3.8-2.4t-a95b@siliconflow` and `llama-3.2-1b-instruct@cloudflare` were removed, and `qwen3-coder-30b-a3b-instruct@siliconflow` was not added.
- **Candidates on DeepInfra, CoreWeave and Cloudflare with zero data retention, not added** (for when the arena and promptfoo get keys; check the prices again then): the smallest general model left is `google/gemma-3-4b-it` at `deepinfra/bf16` ($0.05 / $0.10), nothing near 1B; at the large end `deepseek/deepseek-v4-pro` at `deepinfra/fp8` ($1.30 / $2.60), `moonshotai/kimi-k3.1-pro` at `deepinfra/bf16` ($1.90 / $9.50) and `moonshotai/kimi-k3` at `deepinfra/mxfp4` ($2.85 / $14.25); as a coder, `qwen/qwen3-coder` at `deepinfra/turbo` (fp4, $0.30 / $1.00, 262,144 tokens of context).

### The example config, checked 2026-12-01
Source: `https://openrouter.ai/api/v1/endpoints/zdr` (940 endpoints) and `https://openrouter.ai/api/v1/models` (descriptions give the sizes), both public. Prices in USD per million tokens, input / output.
- **`config/gateway.example.yaml`'s `vmodel-coding`** now copies `deepseek-v4.1-flash@deepinfra`, as in the owner's home: `deepseek/deepseek-v4.1-flash` at `deepinfra/fp8`, still on the zero data retention list at $0.14 / $0.42.
- **`qwen/qwen3.8-2.4t-a95b`** is still on the zero data retention list only at `fireworks` and `venice` ($2 / $6), neither in the example's `ALLOWED_HOSTS`.
- **Large models with zero data retention on DeepInfra, CoreWeave or Cloudflare,** all with `reasoning_effort`, as candidates for the example's large experiment name (the one `tests/drain-balance.sh` uses). The cost of one drain call (100 tokens in, 1,000 out) is given beside each; `qwen3.8` cost $0.0062.
  - `moonshotai/kimi-k3` at `deepinfra/mxfp4`: 2.8T parameters, $2.85 / $14.25, up to 943,718 output tokens; $0.0145 a drain call.
  - `deepseek/deepseek-v4-pro` at `deepinfra/fp8`: 1.6T parameters (49B active), $1.30 / $2.60, up to 393,216 output tokens; $0.0027 a drain call.
  - `nvidia/nemotron-3-ultra-550b-a55b` at `coreweave/bf16`: 550B (55B active), $0.50 / $2.15, up to 235,929 output tokens; $0.0022 a drain call. Its `deepinfra/fp4` endpoint allows only 16,384 output tokens.
  - Also there: `moonshotai/kimi-k3.1-pro` at `deepinfra/bf16` ($1.90 / $9.50; size not stated), `z-ai/glm-5.3` at `coreweave/nvfp4` ($0.75 / $3.00) and `cloudflare` ($0.56 / $1.76; size not stated), `qwen/qwen3.5-397b-a17b` at `deepinfra/fp8` ($0.45 / $3.00).
- **Chosen (owner, 2026-12-01): `kimi-k3@deepinfra`,** replacing `qwen3.8-2.4t-a95b@siliconflow` in the example, the tests and `tests/drain-balance.sh`. Reason: step D6 drains a balance of about $6 within `--max-calls 2000`, which the two cheaper models cannot (about 2,200 and 2,700 calls), and the example's top entry stays the largest model. `check-prices.sh` passed on it on 2026-12-01.
  - Its endpoint caches on its own (`supports_implicit_caching`), with a cache read at $0.285 per million (`input_cache_read`), set as `cache_read_input_token_cost`.
  - Reasoning: on by default with effort `max` (supported: `max`, `high`, `low`, `none`); the example sets `reasoning_effort: high`, one step down, as `qwen3.8` was set one step below its default.
  - `siliconflow` left the example's `ALLOWED_HOSTS`, as no entry uses it.

### OpenRouter's live list for the configurator, 2026-12-06
Source: `GET https://openrouter.ai/api/v1/models`, `/api/v1/models/moonshotai/kimi-k3/endpoints` and `/api/v1/endpoints/zdr`, fetched without a key (all three are public), and https://openrouter.ai/docs/api/api-reference/models/list-all-models-and-their-properties.md and .../endpoints/list-all-endpoints-for-a-model.md. Nothing spent.
- **Three calls give everything.** `/api/v1/models` lists every model (`id`, `name`, `reasoning`, `pricing` at catalogue level). `/api/v1/models/{author}/{slug}/endpoints` gives `.data.endpoints[]` for one model, every host, zero data retention or not. `/api/v1/endpoints/zdr` (1,051 entries) gives only zero data retention endpoints, across all models, with `model_id`, `tag`, `pricing`, `max_completion_tokens`, `service_tier`, `supports_implicit_caching` and `safety_retention`. The per-model list has no zero data retention or `safety_retention` field, so an endpoint is zero data retention only when the ZDR list has the same `model_id` and `tag`, as `scripts/check-prices.sh` matches today.
- **Tags have one to three parts:** `deepinfra/mxfp4`, `together`, `inference-net/us/fast`. The host is the first part.
- **`service_tier`:** `null`, `priority`, `ultrafast` or `flex` in the ZDR list. `flex` stays refused, as today; the others are ordinary endpoints at their listed price.
- **Output limit:** `max_completion_tokens` per endpoint (Kimi K3 at deepinfra/mxfp4: 943,718), sometimes `null`.
- **Reasoning levels are listed per model.** `.reasoning` on `/api/v1/models`, omitted for models that don't reason: `supported_efforts` ("Allowed reasoning effort values for this model, in descending effort order (highest first). Null means no allowlist — all gateway effort values are accepted"), `default_effort`, `mandatory` ("When true, reasoning cannot be disabled and effort "none" is rejected") and `default_enabled`. The values the docs name: `max`, `xhigh`, `high`, `medium`, `low`, `minimal`, `none`. Seen: Kimi K3 `["max","high","low","none"]`, default `max`; DeepSeek V4.1 Flash the same with default `high`; gpt-oss-120b `["high","medium","low"]`, default `medium`, mandatory; Llama 3.1 8B no `reasoning`.
- **`:free` variants are in the list:** 12 model ids end in `:free`.
- **Price parts besides prompt, completion and cache read.** The endpoint `pricing` keys seen in the ZDR list: `prompt`, `completion`, `input_cache_read`, `input_cache_write` (150 endpoints), `input_cache_write_1h` (24), `internal_reasoning` (36), `request` (5, per call), `overrides` (116: prices by UTC day and hour, or a higher price above `min_prompt_tokens`, e.g. 272,000), `image`, `image_token`, `image_output`, `audio`, `input_audio_cache`, `web_search`, `discount`. LiteLLM records only the per-token prices it is given, so an endpoint with a per-call price, a cache-write price, a separate reasoning price, or overrides would be recorded wrong. None of the example's endpoints has any of them.
- **`discount` is already in the listed prices.** The docs say only "the price is multiplied by (1 - discount)". DeepSeek V4.1 Flash at deepinfra/fp8 lists `discount: 0.3` with prompt `0.00000014`, the price configured since 2026-12-01. In a home running this setup, reconciliation's largest difference on any day and model line over the 14 days to 2026-12-06 was under a quarter of a cent, while LiteLLM recorded well over a dollar for this model in that time; a discount on top would show about 30%. So the prompt and completion prices are what OpenRouter charges.

### Scoped management keys, read 2026-12-06
Sources: https://openrouter.ai/blog/announcements/scoped-management-keys/ (2026-11-16), https://openrouter.ai/docs/guides/overview/auth/management-api-keys, and the API reference pages for `GET /api/v1/credits`, `/api/v1/keys`, `/api/v1/keys/{hash}`, `/api/v1/key` and `/api/v1/activity`. Not yet tried with a key.
- **Two settings, fixed at creation:** scope ("Organization-scoped keys" or "Workspace-scoped keys") and access level ("Read only", "Read and write", or "Custom" with `extra_permissions`). "Read only keys can call every read (`GET`, and read-only queries such as `POST /api/v1/analytics/query`) that a read/write key of the same scope can call, and nothing else." A read-only key's write "returns `403 Forbidden`".
- **The balance needs an organization-scoped key.** `GET /api/v1/credits` is among the routes that answer a workspace-scoped key with 403 "Management key is scoped to a workspace; this request requires an organization-scoped management key". `GET /api/v1/keys` and `/keys/{hash}` need API key read (a workspace key sees only its workspace's keys); `GET /api/v1/activity` needs activity read (`activity:view_all`), and filtering by `api_key_hash` also needs API key read. So **an organization-scoped, read-only management key reads all three**; a workspace-scoped one reads keys and activity but not the balance.
- **A key's scopes cannot be read through the API.** `GET /api/v1/key` (the calling key) returns `expires_at`, `is_management_key`, `workspace_id` and `organization_id`, but no scope or access level. So the configurator cannot refuse a write-capable key by asking; the README says how to create a read-only one.
- **Expiry:** `expires_at` (ISO 8601 UTC or `null`) on `GET /api/v1/key` and on every key in `GET /api/v1/keys` (expired keys only with `include_expired=true`). The docs do not say whether a management key may call `GET /api/v1/key`; the configurator tries it and falls back to the setting. An expired key gets 401 "API key expired".
- **Errors:** 403 "Management key does not have permission for this request" (a read-only key made a write, or the scope lacks the resource).

## LiteLLM

### 2026-11-02 (owner) and 2026-11-03 (checked)
- LiteLLM's price map (`model_prices_and_context_window.json` on the `main` branch) has no `openrouter/` entries: 0 of 4,561 entries on 2026-11-03. OpenRouter models therefore need explicit prices in the gateway config, or spend is recorded at 0.

### Checked in the docs, 2026-11-03
Sources: https://docs.litellm.ai/docs/proxy/users, https://docs.litellm.ai/docs/providers/openrouter, https://docs.litellm.ai/docs/proxy/prometheus, https://docs.litellm.ai/docs/proxy/configs, https://docs.litellm.ai/docs/proxy/custom_pricing
- **Budget windows:** `budget_duration` takes seconds, minutes, hours or days (e.g. `30d`). Corrected the same day: https://docs.litellm.ai/docs/proxy/budget_reset_and_tz says `30d` "Resets on the 1st of each month at midnight", `7d` on Monday and `1d` daily, in the configured `timezone` (UTC by default). So a `30d` budget lines up with OpenRouter's monthly reset.
- **Budgets need the database.** Without one, `litellm_settings.max_budget` "fails open": the global budget check is skipped and requests keep being served. Key, team and user budgets are unavailable.
- **OpenRouter's reported cost:** "OpenRouter provides cost information in the response, which LiteLLM automatically tracks." The detailed text found (from v1.104.3, spend is the `usage.cost` OpenRouter returns) is about OpenRouter's Decisions endpoint; whether it holds for chat calls is unconfirmed. The same page says calls through the `/openrouter` pass-through to other paths "record $0 spend, so budgets do not count them".
- **Prometheus metrics** at `/metrics`, including `litellm_spend_metric`, `litellm_remaining_api_key_budget_metric`, `litellm_remaining_team_budget_metric` and `litellm_deployment_failure_responses`. The page marks only managed batch metrics as "Enterprise only".
- **Public model names:** in `config.yaml`, `model_name` is the name clients use, and `litellm_params.model` is the underlying model. This is how roles are made.
- **Custom pricing:** `input_cost_per_token` and `output_cost_per_token` can be set per model.
- **`/openrouter` pass-through:** sends requests to OpenRouter as they are, using the key of the first OpenRouter entry with `use_in_pass_through: true`, "or from `OPENROUTER_API_KEY` when no deployment does". Calls to paths other than the Decisions API "are forwarded but record $0 spend, so budgets do not count them".
- **`/metrics` authentication:** "From v1.85.0, /metrics requires LiteLLM API key authentication by default." Turned off with `litellm_settings.require_auth_for_metrics_endpoint: false`.
- **More metrics:** `litellm_zero_cost_requests_total` ("Requests that carried usage but were logged at $0 on a model whose pricing entry has a non-zero rate"), `litellm_postgres_failed_requests_total`, `litellm_proxy_failed_requests_metric`.
- **Spend log retention is free:** "Retention and cleanup are open source." Set with `general_settings.maximum_spend_logs_retention_period` (e.g. `"7d"`). Source: https://docs.litellm.ai/docs/proxy/spend_logs_deletion
- **Budget error** (example in the docs): `"type": "budget_exceeded"`, `"code": "400"`. Another example returns `"detail": "Authentication Error, ExceededTokenBudget: …"`.
- **OpenRouter provider parameters:** LiteLLM's OpenRouter page documents only `transforms`, `models` and `route`. Whether `extra_body.provider` is forwarded unchanged is tested at level 1.
- **Images:** `ghcr.io/berriai/litellm-database:v1.106.6` is the newest plain release tag found, and is published for `linux/amd64` and `linux/arm64`. The `main-v…-stable` tags stop at `v1.83.14`.

### Seen in the v1.106.6 image, 2026-11-03
Inspected in `ghcr.io/berriai/litellm-database:v1.106.6` (package version 1.106.6).
- `GenerateKeyRequest` has the fields `key`, `key_alias`, `team_id`, `rpm_limit`, `budget_duration` and `allowed_routes`, so key values can be chosen by us.
- Health routes `/health/liveliness`, `/health/liveness` and `/health/readiness` exist.
- `UI_USERNAME` is read in `proxy/auth/login_utils.py`.
- `require_auth_for_metrics_endpoint` is honoured in `proxy/middleware/prometheus_auth_middleware.py`.
- Chat calls to OpenRouter use `OPENROUTER_API_BASE` when set (`main.py`), which the level 1 fake upstream relies on.
- `extra_body` is popped from the parameters and merged into the request body (`llms/openrouter/chat/transformation.py`).
- The `/openrouter/{endpoint}` route takes its key from `passthrough_endpoint_router.get_credentials(custom_llm_provider="openrouter")` and sends `Authorization: Bearer {key}` even when none is found (`proxy/pass_through_endpoints/llm_passthrough_endpoints.py`).
- Key-level `allowed_routes` is checked in `proxy/auth/route_checks.py` without a licence check; the licence check there applies to `general_settings.admin_only_routes`.
- In `team_endpoints.py`, the premium checks seen apply to team admins and per-model team budgets, not to creating teams.
- At start it fetches `model_prices_and_context_window.json` from GitHub unless `LITELLM_LOCAL_MODEL_COST_MAP=True`.
- Spend is written to the database in batches: `PROXY_BATCH_WRITE_AT`, default 10 seconds.
- `postgres:17-alpine` was 17.11 on this date; `postgres:17.11-alpine` is published for `linux/arm64`.

### Level 1 findings, v1.106.6, 2026-11-03
From `tests/gateway.bats` against the fake upstream.
- **Spend source:** when OpenRouter's response carries `usage.cost`, LiteLLM records that cost (`x-litellm-response-cost` = 0.01 for a fake cost of 0.01, where the configured price would give 0.0000175). Without it, LiteLLM uses the configured price (100 × input + 50 × output price, exactly). Streamed calls are recorded too.
- **`extra_body.provider` is forwarded unchanged** for all 11 entries, and `reasoning_effort: medium` reaches OpenRouter as `reasoning_effort`. But a client could change it: an `extra_body` in the request body replaced the whole pinned provider object (zero data retention included), and `models`, `route` and `transforms` were passed on to OpenRouter (`models` is OpenRouter's fallback list). A top-level `provider` did not get through. `gateway/request_guard.py`, a LiteLLM pre-call callback, now removes all of these, and `tests/keys.bats` checks it (found by the final review, 2026-11-04).
- **Default `max_tokens` is only a default:** a client that sends 50000 gets 50000 forwarded.
- **Names outside the allowlist** (`openai/gpt-4o`, `openrouter/openai/gpt-4o`, `openrouter/anthropic/claude-3.5-sonnet`, `deepinfra/…`) are refused with 400 and nothing reaches OpenRouter. An underlying model string that matches an entry (`openrouter/openai/gpt-oss-120b`) is routed to that entry, with its pin and price.
- **`/openrouter/…` pass-through with the master key** forwards the request with `Authorization: Bearer None` (confirmed). Virtual keys are limited by `allowed_routes` (Task 5).
- **`/metrics` redirects (307) to `/metrics/`.** Prometheus should scrape `/metrics/`.
- **Postgres and spend-writer metrics** (`litellm_postgres_*`) appear only with `litellm_settings.service_callback: ["prometheus_system"]`.
- **`litellm_zero_cost_requests_total`** counts only calls whose price entry declares a positive rate but whose cost came out as 0 (`litellm_core_utils/llm_cost_calc/zero_cost_diagnostic.py`). A model with no price at all is treated as free and not counted, and one with only an input price records the input cost. So it does not catch a missing price; `tests/gateway.bats` checks that every entry records cost above zero instead.

- **Budgets block with HTTP 422** (not the 400 in the docs' example): `{"error":{"message":"Budget has been exceeded! Key=smoke-test (sk-...) Current cost: 0.040015, Max budget: 0.03","type":"budget_exceeded","code":"422"}}`; for a team the message names `Team=permanent`. Clients must treat 422 `budget_exceeded` like 402: no retry.
- **Overshoot:** key and team budgets let through at most one call past the limit (the check runs before the call, against spend written in batches every 10 seconds). The global budget overshot more: 5 calls of about $0.02 against $0.05, with 12 seconds between calls. It is checked against a separate proxy-wide total in the database (`fetch_global_spend_with_event_coordination` in `user_api_key_auth.py`). Since the team budgets add up to the global budget, they are what stops spend promptly.
- **Teams work in the open-source version** (`/team/new`, `/team/update`, team budgets), and **custom key values are accepted** by `/key/generate`.
- **`allowed_routes` is necessary:** without it, a virtual key that names a model it may use (e.g. `classify`) gets HTTP 200 from `/openrouter/v1/chat/completions`, and the request goes out with `Bearer None`. With it, the route is refused (401/403).
- Budgets come back as floats (`1.0`).

- **The database stopping fails closed:** with Postgres stopped, a key whose budget is used up is still refused (422, from LiteLLM's cache), and a key not in the cache gets `503` "Service Unavailable, the authentication database is temporarily unreachable". When Postgres returns, calls work again within seconds, without restarting the gateway.

- **Metric labels seen on a running gateway:** team budgets as `litellm_remaining_team_budget_metric` and `litellm_team_max_budget_metric` with labels `team` and `team_alias`; `litellm_deployment_failure_responses_total` and `litellm_deployment_total_requests_total` with `requested_model` and `model_group` (the role name); `litellm_proxy_failed_requests_metric_total` with `exception_status` (e.g. `401` for an unknown key, `500`). The exact alert queries are in the `production` repository, `grafana/rapidselector-alerts.md`.
- **Spend and tokens per name, checked on the live `/metrics`, 2026-11-09 (v1.106.6, the real gateway):** `litellm_spend_metric_total` and `litellm_input_tokens_metric_total`, `litellm_output_tokens_metric_total` and `litellm_total_tokens_metric_total` carry **no `model_group`**. They carry `requested_model` (the name the client asked for, such as `chat` or `llama-3.1-8b-instruct@deepinfra`) and `model` (the model id underneath, such as `openai/gpt-oss-120b`), with `api_key_alias`, `team_alias` and `service_tier`. Wherever both labels exist (`litellm_deployment_*`, the latency histograms), `requested_model` equals `model_group` for every name, so names that share a model id stay apart either way. LiteLLM's admin UI merges them (Usage). A refused call to a name the key may not use shows as `requested_model="other"`.
- **A team's budget metric appears only after the team's first call:** `litellm_remaining_team_budget_metric` had only `experiments` on 2026-11-09; `permanent`, without a call yet, had never had a series. The same holds after every gateway restart, 2026-11-11: the series is missing until that team's next call, so a firing budget alert resolves at a restart and fires again after the next call.
- **The counters only exist once something happens, and start again from 0 when the gateway restarts:** every new combination of labels (name, key, client, `service_tier`) is a new series, whose first value is the first call itself. Prometheus's `increase()` leaves that first value out and extrapolates instead, so at rapid-selector's traffic it undercounts badly: over 16 hours on 2026-11-09 it saw 1 of 6 answered calls and $0 of $0.000032. The owner's Grafana dashboard counts by adding up every 30-second rise instead (`sum_over_time(clamp_min(((X - X offset 30s) or X), 0)[range:30s])`), which matched OpenRouter's November usage to the millionth ($5.192699); the details are in `production`'s `grafana/rapidselector-dashboard.md`.
- **About 8 failed Postgres queries at every start:** `litellm_postgres_failed_requests_total{error_class="RawQueryError",function_name="query_raw"}` is 8 after start and stays there with traffic (142 → 167 total queries, still 8 failed). Nothing about them appears in the log. *Level 1 only, on a fresh database.* **Not seen on the real gateway, 2026-11-06:** Prometheus has never stored `litellm_postgres_failed_requests_total` from the real gateway since 2026-10-30, not even after the reboot at C5, while `litellm_postgres_total_requests_total` started again at 26. So the series appears only once a query has failed, and the 8 were probably from the fresh test database (unverified).
- **The admin UI** is at `/ui`, which redirects to `/ui/`.

### How v1.106.6 passes on OpenRouter's refusals, 2026-11-04
Against a fake upstream sending the documented bodies. `tests/drain.bats` covers 402 and 403 through the real config; the rest was seen once, without a database or `request_guard`.
- **Status and message are passed on:** 402, 403, 404, 429 and 503 keep their status, and `limit_source` and `reason` stay readable inside `error.message`, as escaped JSON.
- **`Retry-After` is dropped,** on 402 and on 429.
- **Retries:** 403, 429 and 503 reach the upstream 3 times for each client call; 402 and 404 once.
- **Default request timeout:** 6000 seconds (`DEFAULT_REQUEST_TIMEOUT_SECONDS`, `litellm/__init__.py`), not 600.
- **`/model/info` with the master key** has the price at `.model_info.output_cost_per_token`.

### Spend reports, roles and blocking, checked in the docs 2026-11-05
Sources: https://docs.litellm.ai/docs/proxy/cost_tracking, .../virtual_keys, .../access_control, .../users. https://docs.litellm.ai/docs/proxy/enterprise returned 404, so the Enterprise list was not seen. Not yet tried on v1.106.6.
- **Free, by the pages' labels:** `/spend/logs` and `/spend/logs/v2` (per request, the latter paginated), `/user/daily/activity` (per day, broken down by model, provider and API key), `/key/info`, `/team/info`, `/user/info`, `/spend/keys`. A banner lists "spend tracking" among Enterprise features, which the pages do not reconcile with this.
- **Enterprise:** `/global/spend/report`. Team-admin roles and delegated permissions, including `/team/daily/activity` for team members, are "Premium".
- **Blocking:** `POST /key/block` and `/key/unblock` with `{"key": ...}`, one key at a time, not labelled Enterprise. No call blocks a team or all keys at once on these pages.
- **Admin rights without the master key:** a key owned by a user with role `proxy_admin` can call admin routes, and `allowed_routes` can narrow it; `proxy_admin_viewer` sees all keys and spend but "cannot … make any changes", so presumably not block. Not labelled Enterprise. Bears on question 17.

### The admin UI's session key, tried at level 1 on LiteLLM v1.106.6, 2026-11-06
Source: level 1 tests since removed ("LiteLLM's admin UI while level 1 is engaged"), fake upstream, nothing spent.
- Logging in to `/ui` as `admin` (`POST /login`) creates a virtual key with no alias, `user_id` `default_user_id`, `team_id` `litellm-dashboard`, `max_budget` 1.0, no model list (all models), expiring after 24 hours. The `token` cookie is a JWT that carries the key.
- That key is **not** returned by `/key/list`, neither to the master key nor to the admin key the tests used, so blocking every key `/key/list` shows does not block it. After 70 seconds at level 1 it is still unblocked, the UI's own calls with it answer 200, and a model call with it reaches the upstream (200 from the fake). Level 2 still stops it, since every call goes through the one OpenRouter key. For the owner to decide.

### The admin UI, checked in the docs 2026-11-10
For `docs/onboarding.md`; read through a fetch helper, not yet seen on v1.106.6 except where the walkthrough confirms it. Sources: https://docs.litellm.ai/docs/proxy/ui, `/proxy/ui_logs`, `/proxy/customer_usage`, `/proxy/access_control`, `/proxy/model_management`, `/proxy/virtual_keys`.
- **Login:** `UI_USERNAME` (default `admin`) and `UI_PASSWORD`. `general_settings.disable_env_credential_login: true` then refuses both and the master key (401); only database users, created as proxy admins under Internal Users, Invite User, can sign in. Turning it on before such a user exists locks the UI. More than 10 failed logins from one source in 60 seconds block it for 5 minutes. Not marked Enterprise. Bears on finding 41.
- **Logs: metadata only by default** ("By default LiteLLM does not track the request and response content"). Content is stored with `store_prompts_in_spend_logs: true`, **or from the UI, Logs, Settings, "Store Prompts in Spend Logs"**, which "takes effect immediately and overrides config". Our `config.yaml` does not declare the setting, so the UI's switch would work: one click would put chat contents into Postgres and its backups (principle 4). A setting declared in `config.yaml` is "owned by the file", and the UI then refuses to change it (400).
- **Models:** models from `config.yaml` carry a `config` badge and "cannot be edited or deleted from the UI". With `store_model_in_db` declared in the file, the UI's toggle for it answers 400.
- **Usage:** a global view for proxy admins and proxy admin viewers. Whether it groups by public name or by model id is not said; our source reading (2026-11-07, above) says names sharing a model id are merged.
- **Enterprise or Premium:** organizations, team and organization roles, team admins and member permissions, and key rotation. Not marked: usage, virtual keys (block and unblock), models, logs.
- **In v1.106.6 itself, read in the wheel from PyPI on 2026-11-10:** the switch is not on the Logs page but in **Admin Settings, "Logging Settings"** ("Store Prompts in Spend Logs", with "Save Settings"); the owner found it there, off. The server applies a saved value for every new call, unless the file declares the setting: `_apply_boolean_settings` in `proxy_server.py` skips any key `owned_by_config` (the same for `disable_auto_add_proxy_admin_to_teams` and `apply_user_budget_to_team_keys`). So `store_prompts_in_spend_logs: false` in `config.yaml` makes the switch inert (decided 2026-11-10).

### Models through the API, checked in the docs 2026-11-05
Sources: https://docs.litellm.ai/docs/proxy/model_management, .../configs, .../prod. Not yet tried on v1.106.6; nothing on these pages is marked Enterprise.
- `POST /model/new`, `PATCH /model/{model_id}/update` (litellm_params or model_info) and `POST /model/delete` with `{"id": ...}` need `store_model_in_db: true`; otherwise `/model/new` fails. Models are stored in Postgres (`LiteLLM_ProxyModelTable`), survive restarts, and apply to new requests at once.
- Custom `model_info` fields "pass straight through to `GET /model/info`". The pages do not show `extra_body`/`provider`, `max_tokens` or the per-token prices in an API body.
- **Two sources of truth:** models in `config.yaml` keep working alongside, cannot be edited from the UI, and a database model with the same name "becomes an additional deployment that gets load balanced with it". So a pinned name must exist in one place only.
- Stored provider credentials are encrypted with `LITELLM_SALT_KEY`.
- `/config/update` writes `general_settings`, `router_settings` and `litellm_settings` keys into `LiteLLM_Config`; keys declared in `config.yaml` are locked (400).
- With the database down, "the master key and models defined in the config file keep working"; management endpoints fail.

### The scripts' routes, v1.106.6, 2026-11-06
From `tests/gateway-api.bats` (level 1, against the fake upstream). On 2026-11-06 it ran with an earlier admin key (role `proxy_admin`), no team, no budget, and a wider `allowed_routes` than the scripts' key has now. Since 2026-11-08 it runs with the scripts' key (user `scripts`, `SCRIPTS_ROLE` and `SCRIPTS_ROUTES` in `scripts/setup-keys.sh`). Saved responses, with key values and hashes replaced, are in `tests/fixtures/gateway-*.json`.
- **A `proxy_admin` key with `allowed_routes` works for admin routes,** without a licence. Outside its list, LiteLLM answers 403 "Virtual key is not allowed to call this route" (the message lists the allowed routes; no secret). Refused: `/openrouter/v1/chat/completions`, `/v1/chat/completions`, `POST /model/new`, `/key/delete`, `/key/generate`, `/key/update`, `/user/new`, `GET /spend/logs`.
- **`allowed_routes` also matches by prefix:** an entry `/a/b` admits `/a/b` and anything under `/a/b/` (`_route_matches_allowed_route` in `proxy/auth/route_checks.py`). So `/global/spend` also admits `/global/spend/report`, `/global/spend/tags` and `/global/spend/reset`; the last is refused anyway with 401 "only for MASTER KEY".
- **`proxy_admin_viewer` is enough for the scripts' key, 2026-11-08** (level 1, `tests/gateway-api.bats` and `tests/keys.bats`, LiteLLM v1.106.6, fake upstream). With `allowed_routes` set to the three read routes, a key owned by a `proxy_admin_viewer` user reads `/user/daily/activity` with every key's spend (the smoke-test and chat keys' calls both appear), `/team/info` and `/global/spend`, and is still refused on write routes and model calls. So `SCRIPTS_ROLE` in `scripts/setup-keys.sh` stays `proxy_admin_viewer`. The response shapes matched the saved fixtures, so they were not refreshed.
- **`/user/info` for the global budget, v1.110.4, 2026-12-02** (level 1, `tests/gateway-api.bats`, fake upstream). With `/user/info` added to `SCRIPTS_ROUTES`, the `proxy_admin_viewer` key reads `GET /user/info?user_id=litellm-proxy-budget` (200): `.user_info` with `spend`, `max_budget` (the config's), `budget_duration` `30d` and `budget_reset_at` (`2027-01-01T00:00:00Z`). No master key and no stronger role are needed. What else it admits:
  - **Any user, and every key's metadata.** `?user_id=` any existing user answers 200 (an unknown one 404). Without `user_id`, the answer is the calling user's row, with `keys` holding every key on the gateway (five at level 1) and `teams` every team: per key `token` (the SHA-256 hash), `key_alias`, `key_name` masked as `sk-...` and the last 4 characters, budgets, spend, models and `allowed_routes`. No answer held a key value, the master key, the salt key or the OpenRouter key; `/team/info`, already allowed, gives the same per-key fields for a team.
  - **No other path by prefix:** `/openapi.json` lists no path under `/user/info/`. Every path the four routes admit, all `GET` but `POST /global/spend/reset` (master-key-only, 401): `/global/spend/report`, `/global/spend/reset`, `/global/spend/tags`, `/team/info`, `/user/daily/activity` with `/aggregated`, `/aggregated/cache_leakage_keys`, `/aggregated/keys`, `/aggregated/model_top_keys`, `/aggregated/search`, `/aggregated/users` and `/export` under it, and `/user/info`. `/global/spend` itself is not listed in `/openapi.json`.
  - **Still refused:** write routes (`/user/update` and `/user/delete` on the `litellm-proxy-budget` row among them) and model calls, with 401 or 403, and nothing reached the upstream.
  - **`GET /global/spend` answers `"spend": null`** when the spend log has no row in the last 30 days, as on a fresh stack; `status.sh` shows it as $0.00.
- **`/user/new` creates a key by default,** unrestricted, with the user's role. `auto_create_key: false` creates the user only; `setup-keys.sh` sends it.
- **Token hash:** the `token` LiteLLM stores and lists for a key is the SHA-256 of the key value, as lowercase hex. `GET /key/info` without a `key` parameter describes the calling key, with its hash in `.key`.
- **`GET /model/info`:** `.data[]` with `model_name`, `litellm_params` (`model`, `max_tokens`, `input_cost_per_token`, `output_cost_per_token`, `extra_body.provider` with the pin, `reasoning_effort` where set) and `model_info` (`id`, the prices again, and our own `rapidselector_kind` and `reasoning`). No `api_key` field at all.
- **`GET /key/list?return_full_object=true`:** `{"keys": [...], "total_count", "current_page", "total_pages"}`; every key, with `token` (hash), `key_alias`, `team_id`, `user_id`, `blocked`, budgets and `allowed_routes`. `blocked` is `null` until a key has been blocked once, then `true`, and `false` after unblocking. `key_name` is a masked value (`sk-...` and the last 4 characters).
- **`POST /key/block` and `/key/unblock`** with `{"key": "<hash>"}` answer 200 with the key's row. A call with a blocked key gets 401 `auth_error` "Key is blocked", and nothing reaches the upstream; after unblocking, the next call answers 200.
- **Spend per name, key and day: `GET /user/daily/activity?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`.** `results[]` per `date`, with `breakdown.model_groups[<name as the client called it>].metrics` (`spend`, `prompt_tokens`, `completion_tokens`, `successful_requests`, `failed_requests`, `api_requests`) and `.api_key_breakdown[<hash>]` with the same metrics and `metadata.key_alias` and `team_id`. Also `breakdown.models` (the underlying OpenRouter model), `api_keys`, `providers` and `endpoints`. For a `proxy_admin` it covers every key. Spend matches `x-litellm-response-cost` per call. Refused calls count under `failed_requests` with no spend. It is written in batches, like key spend.
- **`/spend/logs` does not give it per name for a period:** with `start_date` and `end_date` it returns, per day, spend by key hash and by underlying model only (`{"<hash>": …, "models": {…}, "users": {…}, "spend", "startTime"}`). Without dates it returns every request (with `model_group` and `metadata.user_api_key_alias`), unbounded. The scripts do not use it, and their key may not call it.
- **`GET /team/info?team_id=…`:** `.team_info` with `max_budget`, `budget_duration`, `budget_reset_at` (e.g. `2026-12-01T00:00:00Z`), `spend`, `blocked`, `models`; also `.keys`. **`GET /key/info?key=<hash or value>`:** `.key` (the hash) and `.info` with `key_alias`, `max_budget`, `budget_duration`, `budget_reset_at`, `spend`.
- **Global budget:** `GET /global/spend` gives `{"spend", "max_budget": 32.0}`, the live values; the window (`budget_duration`) is not shown by any route found. `GET /config/field/info?field_name=maximum_spend_logs_retention_period` gives `{"field_value": "90d", "source": "config", "editable": false}`; `field_name=budget_duration` is refused (400, invalid field). So the global budget's window can only be read from `config/gateway.yaml`.
- **The daily table merges names sharing a model id, read in the source of v1.106.6, 2026-11-07** (the wheel from PyPI): `LiteLLM_DailyUserSpend`, which `/user/daily/activity` reads, is unique on user, date, key, model, provider, MCP tool and endpoint, and the in-memory queue that fills it is keyed the same way (`db_spend_update_writer.py`). `model_group`, the public name, is stored but is not part of either key. So names that share an OpenRouter model id (`chat`, `gpt-oss-120b@deepinfra` and `gpt-oss-120b@coreweave` are all `openai/gpt-oss-120b`) are merged into one row, under one of their names, whenever the same key calls more than one of them on a day. Totals, budgets, the per-key figures and `breakdown.models` (per model id) are right; per name or per host is not possible from this table. LiteLLM's admin UI usage view reads the same table and has the same limit. The team table has the same key; `LiteLLM_DailyGlobalSpend` includes `model_group`, but no endpoint in v1.106.6 reads it; `/spend/logs/v2` (paginated, at most 1,000 rows a page) keeps `model_group` per call. No upstream issue was found.

### Deleting keys, teams and users, v1.106.6, 2026-11-29
Source: the running gateway's `/openapi.json` and calls against the level 1 stack (fake upstream, nothing spent); docs: https://docs.litellm.ai/docs/proxy/virtual_keys.
- **`POST /key/delete`** takes `{"keys": [...]}` or `{"key_aliases": [...]}` and answers `{"deleted_keys": [...]}`, listing every name sent, including one that does not exist. It deletes every key with an exact alias (`node-red` did not touch `node-red-x`). If none of the names exists it answers 404 "No keys found", so only send names that exist.
- **`GET /key/list?key_alias=<alias>&return_full_object=true`** matches the alias exactly (no substring) and answers `{"keys": [...], "total_count": ...}`; it pages: `size` defaults to 10 and is at most 100 (`page` from 1), and `total_count` counts all matches, not the page (`/openapi.json`, 2026-11-29); an alias with no key gives an empty list, not an error.
- **`POST /team/delete`** takes `{"team_ids": [...]}` and **`POST /user/delete`** takes `{"user_ids": [...]}`. A missing id gives an error (`Team not found` / `User not found`).
- **Deleting a team or a user deletes every key in it** (read in the v1.106.6 wheel: `delete_team` deletes the keys with those `team_id`s, `delete_user` those with those `user_id`s), listed or not. `GET /key/list` takes `team_id` and `user_id` filters to see them first.
- **`GET /team/info?team_id=` and `GET /user/info?user_id=`** answer 404 for an id that does not exist, so they tell "exists" from "gone".

### Budget metrics in Prometheus, v1.106.6, 2026-11-30 and 2026-12-01
Source: the owner's Grafana and Prometheus, during a threshold test (2026-11-30) and after the monthly reset (2026-12-01).
- **They lag behind the spend:** after a burst of calls, `litellm_remaining_api_key_budget_metric` showed $0.00000383 spent while `litellm_spend_metric_total` had $0.00004749. The team figure can lag the same way. A refused call does not update them.
- **They keep the old value after the monthly reset:** on 2026-12-01, with no call since midnight, `key-thinkrail` still showed $9.677 of $10 left and `team-production` $23.669 of $24, the November figures, while LiteLLM's own spend for both was $0. They change only at the key's or team's next call.
- **A budget refusal counts as a failure:** HTTP 422 `budget_exceeded` is counted in `litellm_deployment_failure_responses_total`.

### Update to v1.110.4, release notes v1.106.7 to v1.110.4, read 2026-12-01
Source: LiteLLM's release notes at https://docs.litellm.ai/release_notes (one page per version, v1.106.7 to v1.110.4, with v1.111.0 and v1.111.1 for comparison), and the source at the tags `v1.106.6` and `v1.110.4` in https://github.com/BerriAI/litellm.
- **Release lines:** LiteLLM now keeps several lines patched at once: 1.106.x, 1.108.x (marked LTS, with an `lts` image tag on `docker.litellm.ai`), 1.109.x, 1.110.x and 1.111.x. The newest plain release, `v1.111.1` (2026-11-29), is under three days old, and neither `v1.111.0` nor `v1.111.1` has a `ghcr.io/berriai/litellm-database` image (only `ghcr.io/berriai/litellm`). `v1.110.4` (2026-11-25) is the newest with a `litellm-database` image for `linux/arm64`.
- **Breaking changes listed, and how they touch us:**
  - v1.108.0: OpenRouter models left LiteLLM's built-in cost map. Every entry in `config/gateway.yaml` sets `input_cost_per_token` and `output_cost_per_token`.
  - **v1.109.0 (not among the listed breaking changes, PR #48953): "Bill a numeric usage.cost from OpenAI-compatible gateways … unless the deployment sets its own input_cost_per_token, output_cost_per_token or base_model".** Every entry of ours sets them, so spend is the configured price, and the cost OpenRouter reports is ignored (see below). The 1.108 LTS line has the same check (`cost_calculator.py`, `not custom_pricing`, at v1.108.21); only 1.106.x still records OpenRouter's cost.
  - v1.108.0: the proxy refuses to start when a configured logging callback cannot load. `request_guard` and `prometheus` load (level 1).
  - v1.108.0: fallbacks to models the caller may not use are skipped (`enforce_fallback_model_access`); we have no fallbacks.
  - v1.109.0: streams that stall or end without a finish reason now fail visibly; the last usage chunk has an empty `choices`, which matters only to a hook that reads streamed chunks (`request_guard` has none). Anthropic models get a larger default `max_tokens`; not used, and every entry sets `max_tokens`.
  - v1.110.0: the router always runs on the Rust core, and a config it declines stops the proxy at startup; ours starts (level 1). Stored `general_settings` keys that no settings API manages stop applying; ours are in the config file.
- **Budgets and resets:** monthly windows end one calendar month after they open, in UTC (v1.108.0, PR #45797); `budget_duration` spellings like `1month` or `7days` reset at midnight every day before v1.109.2 and v1.110.0 (PR #51672; we use only `30d`, in `config/gateway.yaml` and `scripts/setup-keys.sh`); spend could go negative after a reset on deployments with several pods (fixed in v1.108.6; we run one). New and opt-in: `self_serve_budget_policy`, `disable_pre_routing_error_logs`, `budget_rollover` (default off).
- **Spend:** from v1.110.0 spend is charged through a `LiteLLM_SpendLogDelivery` ledger by default, with new database migrations. `x-litellm-response-cost` is left out for a response with no price (v1.110.0, PR #49467); every entry of ours has a price. v1.111.1 stops writing failed requests as zero-cost spend rows; not in v1.110.4.
- **Prometheus:** `litellm_spend_metric_total`, `litellm_remaining_team_budget_metric`, `litellm_remaining_api_key_budget_metric` and `litellm_deployment_failure_responses_total` keep their names and labels (`requested_model`, `api_key_alias`, `team_alias`) in the source. Changed: failure metrics carry the deployment's `model_id` and provider instead of `None` (v1.108.0, v1.109.0), and successful fallbacks count under the requested model (v1.109.0).
- **Callbacks:** `CustomLogger.async_pre_call_hook` keeps its signature; a failure hook now fires once per async call (v1.109.0).
- **Spend logs:** `store_prompts_in_spend_logs` gains an opt-in `latest_turn` mode, and admins can turn prompt storage off per key or team (v1.110.0); with `false` in the config file, nothing is stored. `maximum_spend_logs_retention_period` is unchanged.
- **Routes our scripts use** (`/key/*`, `/team/*`, `/user/*`, `/global/spend`, `/user/daily/activity`, `/model/info`): none removed or renamed. `/key/update` now refuses a key owner who is not an admin changing `budget_duration` or `budget_id` (v1.109.0) or clearing `max_budget` (v1.108.17); our scripts use the master key.
- **Telemetry:** opt-in (v1.108.0), off unless switched on, and `LITELLM_TELEMETRY_DISABLED=true` turns it all off.
- **Images:** the release pages now name `docker.litellm.ai/berriai/litellm` first; `ghcr.io/berriai/litellm-database:v1.110.4` is published for `linux/amd64` and `linux/arm64`.

### Spend follows the configured price, v1.110.4, level 1, 2026-12-01
Source: `tests/gateway.bats` and `tests/drain.bats` against the fake upstream, and `litellm/cost_calculator.py` and `litellm/litellm_core_utils/litellm_logging.py` (`use_custom_pricing_for_model`) at `v1.110.4`.
- **With prices on the entry, OpenRouter's `usage.cost` is not recorded:** a fake cost of $0.01 for `vmodel-simple-agent` gave `x-litellm-response-cost: 4e-06`, the configured price (v1.106.6 gave 0.01). A fake cost of 0, or none, gave the same 4e-06.
- **OpenRouter's figure still reaches the client** in the header `llm_provider-x-litellm-response-cost` (and in the body's `usage.cost`), when OpenRouter sends one.
- **Prices in `model_info` count as custom pricing too,** so moving them there would not bring OpenRouter's cost back. No setting to prefer the reported cost was found in v1.110.4, in the release notes of v1.111.0, v1.111.1 and v1.112.0-rc.1, or in `cost_calculator.py` on LiteLLM's main branch.
- **Spend reaches the key and team rows late, level 1, 2026-12-02:** in `tests/keys.bats`, the keys' and teams' spend kept changing up to 22 seconds after the test that follows the calls started, though LiteLLM writes spend every 10 seconds; a fixed 12-second wait failed once in four runs. The test now waits until the rows have not changed for 15 seconds (it took 15 to 37 seconds in six runs). Read spend after a burst of calls the same way, not after a fixed wait.
- **Cached input:** with `cache_read_input_token_cost` on the entry, cached tokens (OpenRouter's `prompt_tokens_details.cached_tokens`, counted inside `prompt_tokens`) are recorded at it: 100 prompt tokens of which 60 cached, and 50 output, on `vmodel-simple-chat` gave 40 × input + 60 × cache + 50 × output. Without it they count at the full input price.

### Does the global budget reset? v1.106.6 and v1.110.4, read 2026-12-01 (finding 46)
Source: `litellm/proxy/spend_tracking/spend_management_endpoints.py` (`global_spend`), `litellm/proxy/db/create_views.py` (`MonthlyGlobalSpend`), `litellm/proxy/auth/user_api_key_auth.py` (`fetch_global_spend_with_event_coordination`), `litellm/proxy/auth/auth_checks.py` (`_global_proxy_budget_check`), `litellm/proxy/proxy_server.py` (`_upsert_proxy_budget_with_reset_at_backfill`), `litellm/proxy/common_utils/reset_budget_job.py` and `litellm/litellm_core_utils/duration_parser.py` (`_handle_day_reset`), the same in both versions.
- **Two different figures.** `GET /global/spend` returns the sum of the view `MonthlyGlobalSpend`, which is `LiteLLM_SpendLogs` rows with `startTime >= CURRENT_DATE - 30 days`: a rolling 30-day sum of the spend log, with `max_budget` beside it. It never resets; it falls as old days leave the window.
- **What blocks calls** is another figure: the `spend` of a row in `LiteLLM_UserTable` with `user_id` `litellm-proxy-budget`. Each call adds to it, and the global budget check refuses a call when it is above `litellm_settings.max_budget`. The proxy creates the row at startup with the configured `max_budget` and `budget_duration`, and the budget reset job sets its spend to 0 when `budget_reset_at` has passed, like any user's.
- **`30d` is a calendar month:** `budget_duration: 30d` is a special case that resets on the 1st of the next month at 00:00 UTC (`litellm_settings.timezone` and `budget_reset_time` can move it), not every 30 days.
- **So on 2026-12-01** the $5.54 that `status.sh` showed was November's spend in the rolling window, not the counter that blocks calls, which should have gone to $0 with the teams and keys. Neither "never resets" nor "counted over 30 days" was quite right: the limit resets on the 1st, and the figure shown is a rolling 30 days. To see the enforced figure: `GET /user/info?user_id=litellm-proxy-budget` (master key, or since 2026-12-02 the scripts' key: "The scripts' routes" above), fields `spend` and `budget_reset_at`.
- **Seen at level 1 on 2026-12-01,** on both v1.106.6 and v1.110.4 with `budget_duration: 30d`: that row had `"budget_duration": "30d"` and `"budget_reset_at": "2027-01-01T00:00:00Z"`, and on v1.106.6 `GET /global/spend` gave the same spend as the row, as all the test stack's spend was from the last 30 days.

### Decision models through `/v1/systemone`, v1.110.4, level 1, 2026-12-05
Source: `tests/decisions.bats` on the branch `decisions-gate` (fake upstream, no real calls), and LiteLLM's code (`litellm/decisions/call.py`, `litellm/llms/base_llm/decisions/transformation.py`). LiteLLM has had native decision routes since v1.104.2: `/v1/systemone` takes OpenRouter's Decisions shape (`state`, a map of named `questions`, types `noul`, `choice`, `score`, `box`), `/v1/decisions` the OpenAI Decisions shape; the pass-through `/openrouter/...` records $0.
- **Upstream path:** `POST <api_base without /v1>/alpha/decisions`, that is OpenRouter's `https://openrouter.ai/api/alpha/decisions`.
- **The pin does not reach the upstream.** The body holds only `model`, `state` and `questions`: the entry's `extra_body.provider` (order, only, allow_fallbacks, zdr, data_collection) is dropped, as LiteLLM builds this route's request from the decision fields alone and reads no `extra_body` there. Fields a client sends (`provider`, `models`, `extra_body`) are dropped too, so a client cannot change routing, but the gateway cannot pin the host either.
- **What holds:** a key without the decision name in its models, without the route in its `allowed_routes`, or naming a model outside its list gets 403, and nothing reaches the upstream. Spend is recorded at the configured price (100 input tokens × $0.019 per million = 1.9e-06), not OpenRouter's `usage.cost` (0.01 in the test); LiteLLM's docs say spend follows `usage.cost` since v1.104.3, which this route did not do. A key's budget applies as on chat.
- **`max_tokens` is not forwarded.**
- **A decision model called on `/v1/chat/completions`** is sent as an ordinary chat call: an entry's `model_info.mode: decisions` does not stop it. Whether OpenRouter refuses it is not known.
- **OpenRouter's Decisions API** documents a `provider` object with `order`, `only`, `ignore` and `allow_fallbacks`, and no `zdr` or `data_collection` (read 2026-12-05). So even with the object forwarded, zero data retention would rest on the account's setting alone on this route.
- **The fake's answer shape** that LiteLLM parses for a yes/no question: `{"type":"noul","noul":0.9}`.

### LiteLLM for the configurator, v1.110.4, read in the wheel 2026-12-06
Source: `litellm-1.110.4-cp310-abi3-manylinux_2_28_x86_64.whl` from PyPI. Not yet tried at level 1.
- **Version:** `/health/readiness` returns `litellm_version` (`health_endpoints/_health_endpoints.py`).
- **The running global budget:** `GET /global/spend` returns `{"spend", "max_budget": litellm.max_budget}`, the value loaded at start (`spend_management_endpoints.py`), so a changed `max_budget` in the file shows as a difference until the gateway restarts. `GET /config/field/info?field_name=maximum_spend_logs_retention_period` returns the config's value as the proxy holds it (`proxy_server.py`; whether it rereads the file is to confirm at level 1).
- **The admin UI's session keys are filtered out of `/key/list`** by team: `_get_condition_to_filter_out_ui_session_tokens()` keeps rows whose `team_id` is null or not `litellm-dashboard` (`UI_SESSION_TOKEN_TEAM_ID`), as found on v1.106.6.
- **`/key/update` and `/key/info` accept the hash:** `hash_token_if_needed` hashes only a value starting `sk-` and uses anything else as the stored hash; `/key/update` also finds a key by `key_alias`.
- **`/key/list` pages:** `size` from 1 to 100.
- **Cache-write prices:** LiteLLM's cost code knows `cache_creation_input_token_cost`; whether it counts OpenRouter's cache-write tokens for an `openrouter/` model is not known.

## Open WebUI

### Checked in the docs, 2026-11-03
Source: https://docs.openwebui.com/reference/env-configuration
- Settings can be given as environment variables, among them `ENABLE_SIGNUP`, `ENABLE_OLLAMA_API`, `ENABLE_DIRECT_CONNECTIONS`, `ENABLE_TITLE_GENERATION`, `ENABLE_TAGS_GENERATION`, `ENABLE_FOLLOW_UP_GENERATION`, `ENABLE_AUTOCOMPLETE_GENERATION`, `ENABLE_SEARCH_QUERY_GENERATION`, `ENABLE_RETRIEVAL_QUERY_GENERATION`, `TASK_MODEL_EXTERNAL`, `ENABLE_WEB_SEARCH`, `ENABLE_IMAGE_GENERATION`, `ENABLE_EVALUATION_ARENA_MODELS`, `BYPASS_EMBEDDING_AND_RETRIEVAL`.
- With `ENABLE_PERSISTENT_CONFIG` set to `False`, settings can still be edited in the admin UI, but "these changes are NOT saved".
- `ghcr.io/open-webui/open-webui:v0.13.0` is published for `linux/amd64` and `linux/arm64`.

### Level 1 findings, v0.13.0, 2026-11-03
From `tests/chat.bats` against the gateway and the fake upstream.
- With `ENABLE_SIGNUP=False`, the first account can still be created on an empty volume and becomes admin; a second signup is refused.
- The model list shown is exactly the gateway's 11 names.
- Title, tags, follow-up, autocomplete and query generation are separate API calls (`/api/v1/tasks/<name>/completions`) made by the browser. With our settings, only the title call reaches the gateway, and it uses `TASK_MODEL_EXTERNAL` (`llama-3.1-8b-instruct@deepinfra`) whatever model the chat uses. With `ENABLE_FOLLOW_UP_GENERATION=True`, a follow-up call reaches the gateway (checked).
- With `ENABLE_PERSISTENT_CONFIG=False`, a setting changed through the admin API (`ENABLE_SIGNUP`) takes effect until restart, then returns to the environment's value.
- With `BYPASS_EMBEDDING_AND_RETRIEVAL=True`, the standard image still loads its bundled embedding model at every start (2026-11-06 below).
- The image has `curl`, used for its healthcheck (`/health`).

### Checked in the source, v0.13.0, 2026-11-06
Sources: `Dockerfile`, `backend/open_webui/main.py`, `env.py`, `config.py`, `retrieval/utils.py`, `routers/retrieval.py`, `routers/audio/__init__.py` and `routers/evaluations.py` at tag `v0.13.0` on GitHub; image indexes on `ghcr.io`.
- The standard image bundles models in `/app/backend/data/cache`, at build time: the embedding model (`sentence-transformers/all-MiniLM-L6-v2`), `TaylorAI/bge-micro-v2` (the arena leaderboard's), Whisper `base` and a tiktoken encoding. A named volume mounted there gets a copy of them when it is first created. Seen on a Pi: 1.1 GB of `cache/` in the first chat backup.
- At every start, `main.py` calls `get_ef`, which loads the embedding model whenever the embedding engine is the default (empty), whatever `BYPASS_EMBEDDING_AND_RETRIEVAL` says. `RAG_EMBEDDING_MODEL_AUTO_UPDATE` defaults to `True`, so `snapshot_download` checks Hugging Face and fetches the model's whole repository.
- Whisper is loaded on the first speech-to-text request, not at start. If it is not in the cache, it is downloaded even when auto-update is off.
- `OFFLINE_MODE=True` sets `HF_HUB_OFFLINE=1` and turns off all three auto-updates. A missing model then gives an error in the log, and start-up carries on.
- **The slim image** (`v0.13.0-slim`, built with `USE_SLIM=true`, which sets `USE_SLIM_DOCKER=true`) bundles no models, installs `requirements-slim.txt` without torch, and leaves out `git`, `pandoc`, `ffmpeg` and the build tools, but keeps `curl` and `jq`. In its code, `USE_SLIM` skips the local embedding model, the leaderboard's model and local Whisper (speech-to-text needs an outside engine, so a 503). tiktoken is not bundled; it is used to split documents in retrieval, and would be fetched into `cache/tiktoken` the first time.
- `ghcr.io/open-webui/open-webui:v0.13.0-slim` is published for `linux/arm64` (and amd64).

### Checked in the docs, 2026-11-08
For the roadmap's search and documents entries; read through a fetch helper, not yet tried on our version. Sources: https://docs.openwebui.com/features/workspace/models, `/features/workspace/knowledge`, `/features/chat-conversations/web-search` and its `providers/searxng` page, `/features/chat-conversations/rag/` and its `document-extraction` page.
- **Per model** (Workspace → Models, edit a model): capabilities Vision, Web Search, Code Interpreter, Terminal, Image Generation, Usage, Citations, Status Updates, Memory, Builtin Tools, File Upload and Preload files. File Upload off: "an upload in a chat using this model is refused". Web Search: "Enable the configured search provider"; the docs do not say outright that off removes the chat's toggle. Default Features (Web Search, Image Generation, Code Interpreter) start on in every new chat with that model, and users can turn them off per chat. A model's access can be limited to specific users or groups.
- **Web search:** SearXNG is a listed provider, on a page marked as a community contribution "not supported by the Open WebUI team". Its example uses `ENABLE_WEB_SEARCH`, `WEB_SEARCH_ENGINE: "searxng"`, `WEB_SEARCH_RESULT_COUNT`, `WEB_SEARCH_CONCURRENT_REQUESTS` and `SEARXNG_QUERY_URL`; SearXNG must allow JSON output, or answers 403. Search is switched on per chat; `ENABLE_WEB_SEARCH_CONFIRMATION` makes users confirm each search. Search queries are a background task, set under Task Models.
- **Documents:** embedding engines are the built-in SentenceTransformers (skipped by the slim image, 2026-11-06), Ollama, OpenAI and Azure OpenAI. Extraction engines include Tika, Docling, Mistral OCR and External, among others. "Using Entire Document" and "Always Use Full Text" put the whole file into every message, and files below the "Full Text Threshold" go in whole automatically. Changing the embedding model needs a re-index. With native function calling, knowledge is not injected automatically. The RAG page says the token splitter is unavailable on the slim image.
- Not found on the pages read: a global switch that turns file upload off for everyone, the names of the embedding base URL settings, and the default extraction engine.

### Hiding a model from the picker, v0.13.3, 2026-11-29
Sources: https://docs.openwebui.com/reference/env-configuration (`OPENAI_API_CONFIGS`, `TASK_MODEL_EXTERNAL`); `backend/open_webui/config.py`, `routers/openai.py`, `routers/tasks.py` and `utils/task.py` at tag `v0.13.3` on GitHub; `tests/chat.bats` in the sandbox.
- **Docs:** `OPENAI_API_CONFIGS` is "a JSON object keyed by the connection's index in `OPENAI_API_BASE_URLS`", each entry mirroring the admin UI's per-connection settings (`enable`, `prefix_id`, `model_ids`, `tags`, `connection_type`). `TASK_MODEL_EXTERNAL` is "the default model to use for tasks such as title and web search query generation when using OpenAI-compatible endpoints". The docs do not say whether the task model must be in the model list.
- **Source:** a non-empty `model_ids` replaces the connection's model list: the gateway's `/models` is not asked, and only those ids exist in Open WebUI. The title route picks the task model with `get_task_model_id`, which uses `TASK_MODEL_EXTERNAL` only `if task_model_external in models`, and otherwise keeps the chat's own model, silently.
- **Sandbox:** with `model_ids` set to the two chat vmodels, the picker showed those two, but a title for a chat on `vmodel-simple-chat` reached the upstream as `openai/gpt-oss-120b` (the chat model), not `meta-llama/llama-3.1-8b-instruct`. So the filter cannot hide the task model while titles keep using it.
- **What is done instead** (owner, 2026-11-29): no `OPENAI_API_CONFIGS`. `key-open-webui` may call only `vmodel-simple-chat` and `vmodel-advanced-chat`, so the picker shows exactly those two, and titles use `vmodel-simple-chat` (`TASK_MODEL_EXTERNAL`), the cheaper of the two. In the sandbox, a title for a chat on `vmodel-advanced-chat` reached the upstream as `openai/gpt-oss-120b`.
- Other settings looked at: `DEFAULT_MODEL_METADATA` applies to every model, not one. No environment variable was found that hides one model. Per-model settings (Workspace → Models, 2026-11-08 above) are kept in the database, not in the environment; not tried.

### Update to v0.13.5, checked in the changelog and the source, 2026-12-01
Sources: `CHANGELOG.md` (0.13.4 of 2026-11-17 and 0.13.5 of 2026-11-25) and `backend/open_webui/config.py` at the tags `v0.13.3` and `v0.13.5` in https://github.com/open-webui/open-webui.
- **Newest release:** `v0.13.5` (tag 2026-11-25); `ghcr.io/open-webui/open-webui:v0.13.5-slim` is published for `linux/amd64` and `linux/arm64` (`tests/check-arm64.sh`).
- **Still read, with the same defaults:** `OPENAI_API_BASE_URL`, `OPENAI_API_KEY`, `ENABLE_OLLAMA_API`, `WEBUI_SECRET_KEY`, `ENABLE_PERSISTENT_CONFIG`, `ENABLE_SIGNUP`, `ENABLE_TITLE_GENERATION`, `TASK_MODEL_EXTERNAL`, `ENABLE_TAGS_GENERATION`, `ENABLE_FOLLOW_UP_GENERATION`, `ENABLE_AUTOCOMPLETE_GENERATION`, `ENABLE_SEARCH_QUERY_GENERATION`, `ENABLE_RETRIEVAL_QUERY_GENERATION`, `ENABLE_WEB_SEARCH`, `ENABLE_IMAGE_GENERATION`, `BYPASS_EMBEDDING_AND_RETRIEVAL`. Neither release note mentions a change to `TASK_MODEL_EXTERNAL`, `ENABLE_PERSISTENT_CONFIG` or title generation, apart from titles for coding agent chats, which we do not use.
- **Removed, so no longer read:** `ENABLE_DIRECT_CONNECTIONS` (0.13.4: per-user direct connections are gone, replaced by the separate Tether app) and `ENABLE_EVALUATION_ARENA_MODELS` with `EVALUATION_ARENA_MODELS` (0.13.5: the arena becomes "router" models that pick a model at random, defined in `ROUTER_MODELS` or the admin UI; none by default).
- **Background calls:** no new one is on by default. `ENABLE_CONTEXT_COMPACTION`, `ENABLE_MEMORY_BACKGROUND_REVIEW` and `ENABLE_SUBAGENTS` are all `False` by default, as in v0.13.3. New in 0.13.5: `USER_PERMISSIONS_FEATURES_SUBAGENTS` (default `True`, a permission only, with `ENABLE_SUBAGENTS` off).
- **Tether** (0.13.4): a user's own computer can add models from Ollama, LM Studio or any OpenAI-compatible server, shown only to that user, through `/api/v1/tether`. No switch to turn it off was found in `config.py`; it needs a signed-in account (only the owner's here) and the Tether app on that person's computer, so it adds no path around the gateway that the owner does not set up.
- **With `ENABLE_PERSISTENT_CONFIG=False`,** the image environment variables are still read (0.13.4 turns image settings into connections, and reads the variables only when persistent config is off).
- **Database:** 0.13.5 stores each chat message separately and converts the existing chat history when it first starts. The release notes ask for a backup first; the old and new versions cannot share a database.
- **OpenAI connections:** a connection to OpenAI's own address now defaults to the Responses API (0.13.5). Ours points at the gateway, set by `OPENAI_API_BASE_URL`.

## ThinkRail

### Connected to the gateway, v0.5.0, 2026-11-30
Sources: https://github.com/JetBrains/thinkrail/blob/main/README.md, https://thinkrail.ai/docs/, https://pi.dev/schemas/models.schema.json and Pi's coding-agent docs (https://github.com/earendil-works/pi, `docs/usage.md`, `docs/security.md`), read 2026-11-30; and the first runs, on LiteLLM's Logs page.
- **Built on Pi.** A desktop app and a CLI. A custom server is added under Settings → Providers → Custom servers ("Any OpenAI-compatible server fits", LiteLLM included) and saved to Pi's `~/.pi/agent/models.json`, with the key as written there (the schema also allows `"$NAME"` and `"!command"`). Find models lists what the key may call.
- **Prices:** it stores 0 for a custom model's price unless set; left at 0, since the gateway records the real cost.
- **Reasoning:** it shows "effort off" for a model not marked `reasoning: true`, but DeepSeek V4.1 Flash reasons anyway at its default effort (reasoning tokens above 0 on the Logs page).
- **Background calls:** none while idle. A short call to set the chat's title, on the same model, was seen once.
- **Prompt-cache warming:** Settings → Models, off, only during a run (the default), or also between runs; Pi warms only models whose entry sets a cache lifetime (`promptCache`).
- **Analytics:** "Share additional usage data" (Settings → Privacy) can be turned off; basic usage events (launches, chats, messages sent, providers connected) and error reports are always sent, without prompts, code or files.
- **No approval for commands:** "Pi does not ask before every tool call" (`usage.md`): commands and file writes run as the user. ThinkRail asks only before MCP calls the server does not mark read-only.
- **MCP:** Settings → MCP servers, or Pi's `mcp.json`. No built-in web search was found; a built-in extension named `web-access` is reserved, with no description.

## opencode

### Its docs, read 2026-12-02
Sources: https://opencode.ai/docs/config/, https://opencode.ai/docs/providers/ and https://opencode.ai/docs/models/, read 2026-12-02. https://opencode.ai/docs/share/ answered 404. It replaces ThinkRail on `vmodel-coding` (`decisions.md`, 2026-12-02); it is set up in the owner's own repository.
- **Custom provider:** package `@opencode/ai/providers/openai-compatible`, with `settings.baseURL` and `env` (the names of the variables that hold the key), and at least one model under `models`.
- **Model catalogue:** opencode lists models from models.dev, provider integrations and its config. No setting to stop it fetching models.dev is documented.
- **Updates:** `update` is `"disable"`, `"notify"` (the default) or `"auto"`, set in the global config.
- **Not documented:** a separate model for titles or summaries (compaction has settings, `auto`, `keep` and `buffer`, but no model named), telemetry, and how sharing a session works. These are checked in practice: its key may call only `vmodel-coding`, so any call it makes by itself lands there, on LiteLLM's Logs page.

### Through the gateway, 2026-12-03
Seen on LiteLLM's Logs page, which groups calls by opencode's session id (`ses_…`) and shows its `User-Agent: opencode`.
- **Calls and cost:** two sessions on `vmodel-coding`, each call with a cost above 0: 15 calls, 268,983 input and 4,351 output tokens, $0.0081; and 3 calls, 25,167 and 652 tokens, $0.0020. About 18,000 input tokens a call in the longer session (ThinkRail: about 15,000).
- **The host's cache works for it:** worked back from the configured prices, about 86% of the longer session's input was read from the cache (52% in the short one). Uncached, the longer session would have cost about $0.040, five times as much.
- **Calls of its own:** not told apart, since the Logs page groups a session's calls. Its key may call only `vmodel-coding`, so any such call lands there at a known price.

## OpenRouter catalogue

### Price changes seen, 2026-11-03 and 2026-11-04
- `openai/gpt-oss-120b` at `primeintellect/fp4` had three prices within a day: $0.03 / $0.11, then $0.035 / $0.13, then $0.026 / $0.095 per million tokens. The price check caught the last change, and it moved again within hours ($0.035 / $0.129). The other ten pinned endpoints kept their prices. The entry was replaced by `gpt-oss-120b@coreweave` (`coreweave/fp4`, $0.03 / $0.17) on 2026-11-04.

### From OpenRouter's API, 2026-11-03
Sources: `GET https://openrouter.ai/api/v1/models` (453 models) and `GET https://openrouter.ai/api/v1/endpoints/zdr` (1,090 zero data retention endpoints).
- 141 open-weight models (with a Hugging Face id) have at least one paid zero data retention endpoint.
- 14 models end in `:free`. Only one free text model has a zero data retention endpoint (`xingchen-agi/xing4.0-29b-a4b:free` at Phala).
- `meta-llama/llama-3.2-1b-instruct` has a zero data retention endpoint at Cloudflare ($0.027 / $0.201 per million tokens).
- Endpoints are addressed by slugs that include the variant, e.g. `deepinfra/fp8` or `deepinfra/turbo` (https://openrouter.ai/docs/guides/routing/provider-selection). Routing fields include `order`, `only`, `allow_fallbacks`, `zdr`, `data_collection` and `quantizations`.
- Reasoning defaults: `gpt-oss-120b` and `gpt-oss-20b` reason always (default effort `medium`); `deepseek-v4.1-flash` by default (effort `high`); `qwen3.8-2.4t-a95b` always (default effort `xhigh`); `gemma-4-26b-a4b-it` optionally, off by default.

## Docker on Raspberry Pi OS

### On a Pi 5 with Raspberry Pi OS, 2026-11-04
Pi 5, 8 GB, Docker with cgroup v2.
- The kernel boots with `cgroup_disable=memory`, seen in `/proc/cmdline`, and `docker info` warns `No memory limit support` and `No swap limit support`.
- With that, Docker silently drops `mem_limit`: `docker inspect` shows `HostConfig.Memory` as 0. `tests/chat.bats` also failed on `docker stats`' memory figure, which fits this; the figure itself was not seen.

### Compose, 2026-11-05
- `docker compose up` attaches by default and stops the containers when it exits; `-d`, `--detach` or `--wait` detach it. The environment variables page lists no `COMPOSE_*` variable for it. The service attribute `attach: false` only stops Compose collecting that service's logs. The services page's attributes from `links` onward were read in summary, not verbatim. Sources: https://docs.docker.com/reference/cli/docker/compose/up/, https://docs.docker.com/compose/how-tos/environment-variables/envvars/, https://docs.docker.com/reference/compose-file/services/

### Compose pull and images built on the host, checked 2026-11-06
- `docker compose pull` also tries to pull the image of a service with a `build:` section. When that fails (an image of our own that is in no registry), Compose warns that the image must be built, and still returns the failure as an error unless `--ignore-pull-failures` is given. `--ignore-buildable` skips such services before any pull. A `pull_policy` of `build` or `never` also skips them. Sources: https://docs.docker.com/reference/cli/docker/compose/pull/ and `pkg/compose/pull.go` on Compose's `main` branch (read in summary).
- `docker compose up` builds a service's image only when it is missing, unless `--build` is given: with a fixed `image:` tag, `up` after a `git pull` keeps running the image built before.

### Finding versions and upgrading one service, checked 2026-11-13
- GitHub's `releases/latest` API gives a repository's newest release that is not a prerelease. Open WebUI's answer comes as minified JSON on one line, so a plain `grep tag_name` prints the whole release; `grep -o` prints only the tag. Seen: Open WebUI `v0.13.3`, LiteLLM `v1.109.1`, and `ghcr.io/berriai/litellm-database:v1.109.1` exists (its manifest answered 200 on `ghcr.io`).
- Docker Hub's tags API (`hub.docker.com/v2/repositories/library/postgres/tags?name=17.`) lists Postgres 17's tags; the newest Alpine tag seen was `17.12-alpine`.
- `docker compose up` recreates a container only when "the service's configuration or image was changed after the container's creation" (docs.docker.com, `docker compose up` reference). A dependent service is restarted after its dependency is updated when its `depends_on` sets `restart: true` (docs.docker.com, Compose file reference, `depends_on`); the page states no other rule, so without it a dependent keeps running. `docker-compose.yml` does not set it.
- Postgres: "Minor releases never change the internal storage format", while for major releases "the internal data storage format is subject to change". A major upgrade goes through `pg_dumpall` and a restore, `pg_upgrade`, or logical replication (postgresql.org, "Upgrading a PostgreSQL Cluster", version 18 docs).

## Docker in the cloud sandbox

### 2026-11-03
- Docker 29.9.2 and Compose v5.6.1 are installed. The daemon is not running at session start; started by hand with `dockerd`, it runs containers (`hello-world` confirmed). The cloud sandbox is `x86_64`.

## Model range

### 2026-11-02 (owner)
All sizes are reached through OpenRouter.
- **Smallest:** `llama-3.2-1b-instruct` (1B, served by Cloudflare), then a 1.8B translation model. General-purpose choices stay scarce until 3B.
- **Largest:** `qwen3.8-2.4t-a95b` (2.4T).
- **Same model on several hosts:** `gpt-oss-120b` has over 20, so hosts can be compared directly.
- **Zero data retention:** `lfm-2.5-2.6b` had no zero data retention host listed.
