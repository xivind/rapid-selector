#!/usr/bin/env bats
# Level 1: the LiteLLM API the configurator's checks read, called with the master key, as the
# configurator does. A probe written for v1.106.6, kept as a guard against LiteLLM upgrades.
# Findings are in docs/provider-facts.md, "The scripts' routes".
# Raw responses are saved under tests/.artifacts/gateway-api/ (they hold test key values), so a
# later run can refresh configurator/tests/fixtures/ by hand, with the key values replaced.

load helpers

SAMPLES="$ARTIFACTS/gateway-api"

setup_file() {
  configured_stack_up
  configure
  mkdir -p "$SAMPLES"
}

teardown_file() {
  stack_down
}

setup() {
  upstream_reset
  upstream_mode 200
}

# mk <method> <path> [json]: call the gateway with the master key.
# Sets $output (body) and $MK_STATUS (HTTP status).
mk() {
  local args=(-sS -X "$1" -w '\n%{http_code}' -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)")
  [ -n "${3:-}" ] && args+=(-H 'Content-Type: application/json' -d "$3")
  output="$(curl "${args[@]}" "$GATEWAY_URL$2")"
  MK_STATUS="${output##*$'\n'}"
  output="${output%$'\n'*}"
}

# save <name>: keep the last response, to refresh configurator/tests/fixtures/ by hand.
save() {
  printf '%s\n' "$output" > "$SAMPLES/$1.json"
}

# token_hash <key value>: the hash LiteLLM stores and lists for a key (sha256, hex).
token_hash() {
  printf '%s' "$1" | sha256sum | cut -d' ' -f1
}

# activity <name> <token hash>: today's figures for one name and key from /user/daily/activity.
activity() {
  local day
  day="$(date -u +%F)"
  mk GET "/user/daily/activity?start_date=$day&end_date=$day"
  jq -c --arg n "$1" --arg h "$2" '
    [.results[].breakdown.model_groups[$n].api_key_breakdown[$h] // empty] | first
    | {alias: (.metadata.key_alias // null), requests: (.metrics.successful_requests // 0),
       tokens_in: (.metrics.prompt_tokens // 0), tokens_out: (.metrics.completion_tokens // 0),
       spend: (.metrics.spend // 0)}' <<<"$output"
}

@test "spend per name, key and day is readable" {
  chat="$(token_hash "$(test_env KEY_OPEN_WEBUI)")"
  smoke="$(token_hash "$(test_env KEY_SYSTEM_TESTS)")"
  # Let spend from earlier tests' calls reach the database first (written every 10 s).
  sleep 12
  before_c="$(activity vmodel-simple-chat "$chat")"
  before_g="$(activity gpt-oss-120b@coreweave "$smoke")"
  gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-simple-chat
  [ "$GW_STATUS" = "200" ]
  cost_c="$GW_COST"
  gw_call "$(test_env KEY_SYSTEM_TESTS)" gpt-oss-120b@coreweave
  [ "$GW_STATUS" = "200" ]
  cost_g="$GW_COST"
  # Daily figures are written in batches; wait for both calls to show.
  deadline=$((SECONDS + 60))
  while :; do
    after_c="$(activity vmodel-simple-chat "$chat")"
    after_g="$(activity gpt-oss-120b@coreweave "$smoke")"
    [ "$(jq -n --argjson b "$before_c" --argjson a "$after_c" '$a.requests > $b.requests')" = "true" ] \
      && [ "$(jq -n --argjson b "$before_g" --argjson a "$after_g" '$a.requests > $b.requests')" = "true" ] && break
    [ "$SECONDS" -lt "$deadline" ] || { echo "daily activity did not change: $after_c $after_g"; false; }
    sleep 2
  done
  mk GET "/user/daily/activity?start_date=$(date -u +%F)&end_date=$(date -u +%F)"
  save daily-activity
  # One call each: 100 tokens in and 50 out (the fake's default), at the cost the gateway reported.
  check='($a.requests - $b.requests) == 1 and ($a.tokens_in - $b.tokens_in) == 100
    and ($a.tokens_out - $b.tokens_out) == 50 and ((($a.spend - $b.spend) - $c) | fabs) < 1e-12'
  echo "vmodel-simple-chat: $before_c -> $after_c ($cost_c); gpt: $before_g -> $after_g ($cost_g)"
  [ "$(jq -n --argjson b "$before_c" --argjson a "$after_c" --argjson c "$cost_c" "$check")" = "true" ]
  [ "$(jq -n --argjson b "$before_g" --argjson a "$after_g" --argjson c "$cost_g" "$check")" = "true" ]
  [ "$(jq -r .alias <<<"$after_c")" = "key-open-webui" ]
  [ "$(jq -r .alias <<<"$after_g")" = "key-system-tests" ]
}

@test "team info shows budget and reset time" {
  # The budget the configurator applied.
  api GET /configuration
  experiments="$(jq -r .budgets.experiments <<<"$output")"
  mk GET '/team/info?team_id=team-experiments'
  [ "$MK_STATUS" = "200" ]
  save team-info
  [ "$(jq --argjson b "$experiments" '.team_info | .max_budget == $b and .budget_duration == "30d" and (.budget_reset_at | type) == "string"' <<<"$output")" = "true" ]
}

@test "global budget readable" {
  mk GET /global/spend
  [ "$MK_STATUS" = "200" ]
  global="$(awk '/^  max_budget:/ { print $2 }' "$RAPIDSELECTOR_GATEWAY_CONFIG")"
  [ "$(jq --argjson g "$global" '.max_budget == $g' <<<"$output")" = "true" ]
}

@test "the global budget's row is readable" {
  # The figure that blocks calls (docs/provider-facts.md, "Does the global budget reset?").
  mk GET '/user/info?user_id=litellm-proxy-budget'
  [ "$MK_STATUS" = "200" ] || { echo "status $MK_STATUS: $output"; false; }
  save user-info-proxy-budget
  global="$(awk '/^  max_budget:/ { print $2 }' "$RAPIDSELECTOR_GATEWAY_CONFIG")"
  [ "$(jq --argjson g "$global" '.user_info | .max_budget == $g and (.spend | type) == "number"
    and .budget_duration == "30d" and (.budget_reset_at | type) == "string"' <<<"$output")" = "true" ]
}
