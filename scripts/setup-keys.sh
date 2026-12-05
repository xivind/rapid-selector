#!/usr/bin/env bash
# Create or update the teams and virtual keys in the gateway, so that budgets, allowed names,
# rate limits and routes are what this file and config/home.env say. Safe to run again: it
# creates what is missing and resets the rest. Run it at first setup, after a name is added to
# or removed from config/gateway.yaml, and after a budget or limit in config/home.env changed.
# Run:     ./rapidselector.sh run-script scripts/setup-keys.sh
# Secrets: LITELLM_MASTER_KEY, KEY_OPEN_WEBUI, KEY_NODE_RED, KEY_OPENCODE, KEY_SYSTEM_TESTS,
#          KEY_SYSTEM_SCRIPTS, and KEY_<APP> for each app listed in config/home.env (APP_KEYS).
# Cost:    nothing (no model call).
# Exit:    0 done (prints the teams and keys), 1 a rule in config/ is broken (nothing changed),
#          or the gateway refused or could not be read, 2 config/home.env not found, 3 a missing
#          value.
#
# The budgets (USD, reset on the 1st of the month, 00:00 UTC) and the limits of Node-RED and opencode come from
# config/home.env. A BUDGET_* already in the environment wins, for tests only (level 1, and
# step D8 of docs/test-procedures/initial-setup-walkthrough.md).
# Each app in APP_KEYS gets key-<app> in team-production, with the budget, vmodels and limits its
# APP_<APP>_* lines give (read from the file alone, as the rules check judged them) and the same
# routes as the other keys. A key in team-production that is none of these is listed as unknown,
# never deleted: an app taken out of APP_KEYS keeps its key until you delete it in the admin UI.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=SCRIPTDIR/lib.sh
. "$ROOT/scripts/lib.sh"

BUDGET_DURATION="30d"
# Virtual keys may only call chat completions and list models: no pass-through or admin routes.
ALLOWED_ROUTES='["/v1/chat/completions","/chat/completions","/v1/models","/models"]'
# The scripts' key (user key-system-scripts) may only read what scripts/status.sh and scripts/reconcile.sh need:
#   /global/spend          status.sh, the spend log's rolling 30-day sum (a trend, not a limit)
#   /team/info             status.sh, each team's spend, budget and reset date
#   /user/daily/activity   reconcile.sh, spend per day and model (every user's, so the role must see them all)
#   /user/info             status.sh, the global budget that blocks calls: the user litellm-proxy-budget's
#                          spend, budget and reset date. It also reads any user, and without user_id every
#                          key's hash, alias and budget, but no key value (level 1, 2026-12-02).
# LiteLLM also lets a key call routes under these (prefix match, e.g. /global/spend/reset, which it
# refuses separately as master-key-only, and /user/daily/activity/aggregated); tests/gateway-api.bats
# lists every one (docs/provider-facts.md, "The scripts' routes").
# The role is proxy_admin_viewer: level 1 showed on 2026-11-08 that it reads every user's daily activity,
# and on 2026-12-02 the litellm-proxy-budget row (docs/provider-facts.md, "The scripts' routes").
# proxy_admin would be the fallback.
SCRIPTS_ROLE=proxy_admin_viewer
SCRIPTS_ROUTES='["/global/spend","/team/info","/user/daily/activity","/user/info"]'

require_env LITELLM_MASTER_KEY RAPIDSELECTOR_LAN_ADDRESS GATEWAY_PORT KEY_OPEN_WEBUI KEY_NODE_RED KEY_OPENCODE KEY_SYSTEM_TESTS KEY_SYSTEM_SCRIPTS
set_config_paths "$ROOT"
load_home_env "$HOME_ENV"
# The rules restart gateway and copy-config.sh to check, here too, where the budgets are applied
# (team budgets within the global budget, numbers that are numbers).
"$ROOT/scripts/check-prices.sh" --rules-only "$GATEWAY_CONFIG" \
  || die 1 "teams and keys not changed: config/gateway.yaml or config/home.env breaks a rule"

# Every listed app's secret, before the first change.
mapfile -t APPS < <(home_app_names "$HOME_ENV")
for app in "${APPS[@]}"; do require_env "$(app_secret_name "$app")"; done

model_info="$(api GET /model/info)" || die 1 "cannot read /model/info from the gateway"
ALL_NAMES="$(jq -c '[.data[].model_name] | unique' <<<"$model_info")"
VMODELS="$(jq -c '[.data[] | select(.model_info.rapidselector_kind == "vmodel") | .model_name] | unique' <<<"$model_info")"
[ "$(jq length <<<"$VMODELS")" -gt 0 ] || die 1 "no entry of kind vmodel in config/gateway.yaml"
# What each production key may call. The rules check has made sure all five vmodels exist.
MODELS_OPEN_WEBUI='["vmodel-simple-chat","vmodel-advanced-chat"]'
MODELS_NODE_RED='["vmodel-simple-agent","vmodel-advanced-agent"]'
MODELS_OPENCODE='["vmodel-coding"]'

# key_hash <key value>: the hash LiteLLM stores for a key, so the value is never in a URL.
key_hash() { printf '%s' "$1" | sha256sum | cut -d' ' -f1; }

# ensure_team <team_id> <max_budget> <models json>
ensure_team() {
  local payload
  payload="$(jq -nc --arg id "$1" --argjson b "$2" --argjson m "$3" --arg d "$BUDGET_DURATION" \
    '{team_id:$id, team_alias:$id, models:$m, max_budget:$b, budget_duration:$d}')"
  if api GET "/team/info?team_id=$1" >/dev/null 2>&1; then
    api POST /team/update "$payload" >/dev/null || die 1 "could not update team $1"
  else
    api POST /team/new "$payload" >/dev/null || die 1 "could not create team $1"
  fi
}

# ensure_key <alias> <key value> <team_id> <max_budget or null> <models json> <rpm_limit or null> <tpm_limit or null>
ensure_key() {
  local duration=null payload
  [ "$4" != "null" ] && duration="\"$BUDGET_DURATION\""
  # The key value reaches jq through its environment, not argv.
  payload="$(K="$2" jq -nc --arg a "$1" --arg t "$3" --argjson b "$4" --argjson m "$5" \
    --argjson r "$6" --argjson tpm "$7" --argjson d "$duration" --argjson routes "$ALLOWED_ROUTES" \
    '{key:env.K, key_alias:$a, team_id:$t, models:$m, max_budget:$b, budget_duration:$d, rpm_limit:$r, tpm_limit:$tpm, allowed_routes:$routes}')"
  if api GET "/key/info?key=$(key_hash "$2")" >/dev/null 2>&1; then
    api POST /key/update "$payload" >/dev/null || die 1 "could not update key $1"
  else
    api POST /key/generate "$payload" >/dev/null || die 1 "could not create key $1"
  fi
}

# ensure_scripts_key: the user key-system-scripts ($SCRIPTS_ROLE) and its key, with no team and no budget.
# Its routes, $SCRIPTS_ROUTES, leave out chat completions, so it can make no model call.
ensure_scripts_key() {
  local user key
  user="$(jq -nc --arg role "$SCRIPTS_ROLE" '{user_id:"key-system-scripts", user_alias:"key-system-scripts", user_role:$role}')"
  if api GET "/user/info?user_id=key-system-scripts" >/dev/null 2>&1; then
    api POST /user/update "$user" >/dev/null || die 1 "could not update user key-system-scripts"
  else
    # auto_create_key false: /user/new would otherwise create a second, unrestricted key.
    api POST /user/new "$(jq -c '. + {auto_create_key:false}' <<<"$user")" >/dev/null || die 1 "could not create user key-system-scripts"
  fi
  key="$(K="$KEY_SYSTEM_SCRIPTS" jq -nc --argjson routes "$SCRIPTS_ROUTES" \
    '{key:env.K, key_alias:"key-system-scripts", user_id:"key-system-scripts", team_id:null, max_budget:null, budget_duration:null, allowed_routes:$routes}')"
  if api GET "/key/info?key=$(key_hash "$KEY_SYSTEM_SCRIPTS")" >/dev/null 2>&1; then
    api POST /key/update "$key" >/dev/null || die 1 "could not update key-system-scripts"
  else
    api POST /key/generate "$key" >/dev/null || die 1 "could not create key-system-scripts"
  fi
}

ensure_team team-production "$BUDGET_TEAM_PRODUCTION" "$VMODELS"
ensure_team team-experiments "$BUDGET_TEAM_EXPERIMENTS" "$ALL_NAMES"
ensure_key key-open-webui "$KEY_OPEN_WEBUI" team-production "$BUDGET_KEY_OPEN_WEBUI" "$MODELS_OPEN_WEBUI" null null
ensure_key key-node-red "$KEY_NODE_RED" team-production "$BUDGET_KEY_NODE_RED" "$MODELS_NODE_RED" "$NODE_RED_RPM" "$NODE_RED_TPM"
ensure_key key-opencode "$KEY_OPENCODE" team-production "$BUDGET_KEY_OPENCODE" "$MODELS_OPENCODE" "$OPENCODE_RPM" "$OPENCODE_TPM"
ensure_key key-system-tests "$KEY_SYSTEM_TESTS" team-experiments "$BUDGET_KEY_SYSTEM_TESTS" "$ALL_NAMES" null null
for app in "${APPS[@]}"; do
  secret="$(app_secret_name "$app")"
  models="$(home_env_value "$HOME_ENV" "$(app_setting_name "$app" MODELS)" | jq -Rc '[splits("\\s+") | select(. != "")]')"
  ensure_key "key-$app" "${!secret}" team-production "$(home_env_value "$HOME_ENV" "$(app_setting_name "$app" BUDGET)")" \
    "$models" "$(home_env_value "$HOME_ENV" "$(app_setting_name "$app" RPM)")" "$(home_env_value "$HOME_ENV" "$(app_setting_name "$app" TPM)")"
done
ensure_scripts_key

printf '%-22s %-16s %-10s %-8s %-6s %-6s %s\n' ALIAS TEAM BUDGET_USD RESETS NAMES RPM TPM
for team in team-production team-experiments; do
  api GET "/team/info?team_id=$team" | jq -r '.team_info | [.team_alias, "-", (.max_budget // "none"), (.budget_duration // "-"), (.models | length), "-", "-"] | @tsv'
done | while IFS=$'\t' read -r a t b d n r m; do printf '%-22s %-16s %-10s %-8s %-6s %-6s %s\n' "team:$a" "$t" "$b" "$d" "$n" "$r" "$m"; done
app_keys=()
for app in "${APPS[@]}"; do secret="$(app_secret_name "$app")"; app_keys+=("${!secret}"); done
for key in "$KEY_OPEN_WEBUI" "$KEY_NODE_RED" "$KEY_OPENCODE" "${app_keys[@]}" "$KEY_SYSTEM_TESTS" "$KEY_SYSTEM_SCRIPTS"; do
  api GET "/key/info?key=$(key_hash "$key")" | jq -r '.info | [.key_alias, (.team_id // "-"), (.max_budget // (if .team_id then "team" else "none" end)), (.budget_duration // "-"), (.models | length), (.rpm_limit // "-"), (.tpm_limit // "-")] | @tsv'
done | while IFS=$'\t' read -r a t b d n r m; do printf '%-22s %-16s %-10s %-8s %-6s %-6s %s\n' "$a" "$t" "$b" "$d" "$n" "$r" "$m"; done

# Keys in team-production that are none of the built-in keys or listed apps: named, not deleted.
known=(key-open-webui key-node-red key-opencode)
for app in "${APPS[@]}"; do known+=("key-$app"); done
api GET "/team/info?team_id=team-production" | jq -r '.keys[]? | .key_alias // "(a key without alias)"' | while IFS= read -r alias; do
  [[ " ${known[*]} " == *" $alias "* ]] \
    || echo "unknown key in team-production: $alias (not in config/home.env; delete it in LiteLLM's admin UI if it is no longer used)"
done
