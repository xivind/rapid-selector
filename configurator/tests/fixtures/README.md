# Test fixtures

Saved responses for the configurator's in-process fakes (`configurator/tests/fakes.py`).
Key values and hashes are replaced with placeholders.

| File | Source | Shape |
|---|---|---|
| `gateway-daily-activity.json` | LiteLLM v1.106.6 `GET /user/daily/activity`, level 1, 2026-11-06; team, key and model names changed by hand to the current ones | seen live (level 1) |
| `gateway-team-info.json` | LiteLLM v1.106.6 `GET /team/info?team_id=team-experiments`, level 1, 2026-11-06; team, key and model names changed by hand to the current ones | seen live (level 1) |
| `gateway-global-spend.json` | LiteLLM v1.106.6 `GET /global/spend`, values chosen | as in `docs/provider-facts.md`, "The scripts' routes" |
| `gateway-user-info-proxy-budget.json` | LiteLLM v1.110.4 `GET /user/info?user_id=litellm-proxy-budget` with `key-system-scripts`, level 1, 2026-12-02; spend, budget, reset and dates chosen | seen live (level 1) |
| `openrouter-credits.json` | OpenRouter `GET /api/v1/credits`, values chosen | from the docs; the balance matched OpenRouter's dashboard on 2026-11-07, on the owner's account |
| `gateway-daily-activity-page2.json` | `gateway-daily-activity.json` as page 2 (`has_more` false) with one other model, made by hand | as page 1 |
| `openrouter-activity.json` | OpenRouter `GET /api/v1/activity`: the owner's account's figures for 2026-11-05 and 11-06, plus a row outside the window | `model` and `provider_name` (the full endpoint tag) seen live on 2026-11-07; `date` as `YYYY-MM-DD` and the token fields from the docs, not yet seen live |
| `openrouter-keys.json`, `openrouter-key.json` | OpenRouter `GET /api/v1/keys`, `GET /api/v1/keys/{hash}`, values chosen | from the docs; limit and usage matched the dashboard on 2026-11-07, on the owner's account |

`tests/gateway-api.bats` saves fresh LiteLLM responses in `tests/.artifacts/gateway-api/` on every level 1 run; refresh the gateway files here from there by hand, with key values replaced, when LiteLLM is upgraded. The OpenRouter live list files (`openrouter-models.json`, `openrouter-zdr.json`, `openrouter-endpoints-kimi-k3.json`) come from that list as fetched on 2026-12-06 (`docs/provider-facts.md`, "OpenRouter's live list for the configurator").
