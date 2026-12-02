#!/usr/bin/env bats
# Level 1: scripts/status.sh and scripts/reconcile.sh through ./rapidselector.sh run-script,
# against the real gateway and the fake upstream's OpenRouter management API. Their logic is
# tested without Docker in tests/ops-logic.bats.

load helpers

setup_file() {
  stack_up
  run_setup_keys >/dev/null
}

teardown_file() {
  stack_down
}

setup() {
  upstream_reset
  upstream_mode 200
  openrouter_state '{}'
}

# run_ops <script> [args...]: run scripts/<script> through rapidselector.sh with the test
# settings and the fake OpenRouter; sets $status and $output (stdout and stderr).
run_ops() {
  local script="$1"
  shift
  run env RAPIDSELECTOR_ENV_FILE="$TEST_ENV_FILE" OPENROUTER_API_BASE_URL="$FAKE_UPSTREAM_URL/api/v1" \
    bash -c 'cd "$1" && shift && exec ./rapidselector.sh run-script "$@"' _ "$REPO" "scripts/$script" "$@"
  echo "$output"
}

# no_secret_in_output: none of the keys the scripts hold appears in $output.
no_secret_in_output() {
  local name
  for name in KEY_SYSTEM_SCRIPTS OPENROUTER_MANAGEMENT_KEY LITELLM_MASTER_KEY; do
    [[ "$output" != *"$(test_env "$name")"* ]] || { echo "$name in the output"; return 1; }
  done
}

STATUS_GAUGES="rapidselector_openrouter_balance_usd rapidselector_openrouter_key_limit_usd
  rapidselector_openrouter_key_remaining_usd rapidselector_openrouter_key_usage_month_usd
  rapidselector_openrouter_key_disabled rapidselector_status_warnings
  rapidselector_status_last_run_timestamp_seconds"

@test "status.sh shows the fake's balance and exits 0" {
  openrouter_state '{"credits":{"total_credits":20,"total_usage":1}}'
  run_ops status.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *'$19.00'* ]]
  # It read the inference key by its hash, found in the list by name, with disabled keys listed.
  [ "$(openrouter_requests | jq '[.[] | select(.path | test("^/api/v1/keys/.+"))] | length')" = "1" ]
  grep -q '^ *Team team-production' <<<"$output"
  grep -q '^ *Team team-experiments' <<<"$output"
  # Both figures for the global budget: the row that blocks calls, and the spend log's 30 days.
  global="$(awk '/^  max_budget:/ { printf "%.2f", $2 }' "$RAPIDSELECTOR_GATEWAY_CONFIG")"
  next="$(date -u -d "$(date -u +%Y-%m-01) +1 month" +%F)"
  grep -E "^  Global budget +\\\$[0-9.]+ of \\\$$global spent, resets $next\$" <<<"$output"
  grep -E '^  Spend, last 30 days +\$[0-9.]+ \(the spend log, not a limit\)$' <<<"$output"
}

@test "status.sh exits 1 with a balance below \$10" {
  openrouter_state '{"credits":{"total_credits":20,"total_usage":15}}'
  run_ops status.sh
  [ "$status" -eq 1 ]
  [[ "$output" == *"below \$10"* ]]
}

@test "status.sh exits 2 when OpenRouter's credits fail" {
  openrouter_state '{"fail":"credits"}'
  run_ops status.sh
  [ "$status" -eq 2 ]
  [[ "$output" == *"credits"* ]]
}

@test "status.sh exits 2 with a rejected management key" {
  OPENROUTER_MANAGEMENT_KEY=wrong run_ops status.sh
  [ "$status" -eq 2 ]
  [[ "$output" == *"management key rejected (expired?)"* ]]
  [[ "$output" != *'$0.00'* ]]
}

@test "status.sh --prometheus prints every gauge" {
  run_ops status.sh --prometheus
  [ "$status" -eq 0 ]
  for gauge in $STATUS_GAUGES; do
    [ "$(grep -c "^$gauge " <<<"$output")" = "1" ] || { echo "not once: $gauge"; false; }
    grep -q "^# TYPE $gauge gauge$" <<<"$output"
    grep -q "^# HELP $gauge " <<<"$output"
  done
  # No expiry is set in the test settings, so the days left are left out.
  ! grep -q "^rapidselector_management_key_days_left" <<<"$output"
  # Every sample line is a name and a number.
  [ "$(grep -v '^#' <<<"$output" | grep -cvE '^rapidselector_[a-z_]+ -?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$')" = "0" ]
}

@test "status.sh prints no secret" {
  run_ops status.sh
  no_secret_in_output
  OPENROUTER_MANAGEMENT_KEY=wrong run_ops status.sh
  no_secret_in_output
}

# todays_gateway_models: today's spend per model id from /user/daily/activity (master key),
# as [{"model": <id>, "usd": <spend>}], once both of this file's calls show.
todays_gateway_models() {
  local day deadline=$((SECONDS + 60)) body
  day="$(date -u +%F)"
  while :; do
    body="$(curl -sS -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" \
      "$GATEWAY_URL/user/daily/activity?start_date=$day&end_date=$day")"
    [ "$(jq '[.results[].breakdown.models[].metrics.successful_requests] | add // 0' <<<"$body")" -ge 2 ] && break
    [ "$SECONDS" -lt "$deadline" ] || { echo "no spend for today: $body" >&2; return 1; }
    sleep 2
  done
  jq -c '[.results[].breakdown.models | to_entries[] | {model: (.key | sub("^openrouter/"; "")), usd: .value.metrics.spend}]
    | group_by(.model) | map({model: .[0].model, usd: (map(.usd) | add)})' <<<"$body"
}

# activity_for_today <models json> <extra usd>: the fake's activity rows for today, matching
# those figures (plus the extra on the first), in the shape seen live (provider_name a tag).
activity_for_today() {
  jq -c --arg day "$(date -u +%F)" --argjson extra "$2" '{activity: [to_entries[] | .key as $i | .value
    | {date: $day, model, provider_name: "deepinfra/bf16", usage: (.usd + (if $i == 0 then $extra else 0 end)),
       byok_usage_inference: 0, requests: 1, prompt_tokens: 100, completion_tokens: 50, reasoning_tokens: 0}]}' <<<"$1"
}

@test "reconcile.sh matches the gateway's real spend" {
  # Calls cannot be made yesterday, so they are made today, and the script is told that
  # tomorrow is today (RECONCILE_TODAY, for tests only), which makes today the last completed day.
  gw_call "$(test_env KEY_SYSTEM_TESTS)" vmodel-simple-agent
  [ "$GW_STATUS" = "200" ]
  gw_call "$(test_env KEY_SYSTEM_TESTS)" gpt-oss-120b@coreweave
  [ "$GW_STATUS" = "200" ]
  models="$(todays_gateway_models)"
  echo "gateway: $models"
  [ "$(jq length <<<"$models")" -ge 2 ]
  openrouter_state "$(activity_for_today "$models" 0)"
  RECONCILE_TODAY="$(date -u -d tomorrow +%F)" run_ops reconcile.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"meta-llama/llama-3.1-8b-instruct"* ]]
  [[ "$output" == *"openai/gpt-oss-120b"* ]]
  # It asked OpenRouter for the inference key's activity only, by its hash.
  [ "$(openrouter_requests | jq '[.[] | select(.path == "/api/v1/activity")] | length')" = "1" ]
}

@test "reconcile.sh flags a difference" {
  models="$(todays_gateway_models)"
  openrouter_state "$(activity_for_today "$models" 1)"
  RECONCILE_TODAY="$(date -u -d tomorrow +%F)" run_ops reconcile.sh
  [ "$status" -eq 1 ]
  grep -q '^!' <<<"$output"
}

@test "reconcile.sh --days 31 exits 2" {
  run_ops reconcile.sh --days 31
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage"* ]]
}

@test "reconcile.sh --prometheus prints its gauges" {
  run_ops reconcile.sh --prometheus --days 3
  [ "$status" -eq 0 ]
  for gauge in rapidselector_reconcile_flagged_lines rapidselector_reconcile_max_abs_diff_usd \
      rapidselector_reconcile_window_days rapidselector_reconcile_last_run_timestamp_seconds; do
    [ "$(grep -c "^$gauge " <<<"$output")" = "1" ] || { echo "not once: $gauge"; false; }
    grep -q "^# TYPE $gauge gauge$" <<<"$output"
  done
  grep -qx "rapidselector_reconcile_window_days 3" <<<"$output"
}

@test "reconcile.sh prints no secret" {
  run_ops reconcile.sh
  no_secret_in_output
  OPENROUTER_MANAGEMENT_KEY=wrong run_ops reconcile.sh
  [ "$status" -eq 2 ]
  no_secret_in_output
}

# run_write_metrics <directory>: scripts/write-metrics.sh with the test settings and the fake.
run_write_metrics() {
  run env RAPIDSELECTOR_ENV_FILE="$TEST_ENV_FILE" OPENROUTER_API_BASE_URL="$FAKE_UPSTREAM_URL/api/v1" \
    "$REPO/scripts/write-metrics.sh" "$1"
  echo "$output"
}

@test "write-metrics.sh writes both .prom files, and nothing else is left" {
  dir="$BATS_TEST_TMPDIR/textfile"
  mkdir -p "$dir"
  openrouter_state '{"credits":{"total_credits":20,"total_usage":15}}'
  run_write_metrics "$dir"
  # A warning (exit 1 from status.sh) still writes the figures: they are what Grafana alerts on.
  [ "$status" -eq 0 ]
  [ "$(ls -A "$dir" | sort | tr '\n' ' ')" = "rapidselector_reconcile.prom rapidselector_status.prom " ]
  grep -q "^rapidselector_openrouter_balance_usd 5$" "$dir/rapidselector_status.prom"
  grep -q "^rapidselector_reconcile_window_days 7$" "$dir/rapidselector_reconcile.prom"
}

@test "write-metrics.sh keeps the old file when a script cannot run" {
  dir="$BATS_TEST_TMPDIR/textfile"
  mkdir -p "$dir"
  run_write_metrics "$dir"
  [ "$status" -eq 0 ]
  before="$(cat "$dir/rapidselector_status.prom")"
  openrouter_state '{"fail":"credits"}'
  run_write_metrics "$dir"
  [ "$status" -eq 2 ]
  [ "$(cat "$dir/rapidselector_status.prom")" = "$before" ]
  [ "$(ls -A "$dir" | wc -l)" = "2" ]
  [[ "$output" == *"status.sh"* ]]
}

@test "status.sh and reconcile.sh without the management key exit 3 and say why" {
  for script in status.sh reconcile.sh; do
    OPENROUTER_MANAGEMENT_KEY= run_ops "$script"
    [ "$status" -eq 3 ]
    [[ "$output" == *"the management key, which is optional"* ]]
    [[ "$output" == *'Without the management key'* ]]
  done
  # It never got as far as asking OpenRouter.
  [ "$(openrouter_requests | jq length)" = "0" ]
}
