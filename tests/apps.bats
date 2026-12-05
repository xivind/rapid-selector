#!/usr/bin/env bats
# Level 1: scripts/setup-keys.sh makes a key for each app a home lists in config/home.env
# (APP_KEYS), here test-app from tests/fixtures/home.apps.env.

load helpers

# After helpers, which points every suite at the example home.env.
export RAPIDSELECTOR_HOME_ENV="$REPO/tests/fixtures/home.apps.env"
CHAT_ROUTES='["/v1/chat/completions","/chat/completions","/v1/models","/models"]'

setup_file() {
  stack_up
  run_setup_keys > "$ARTIFACTS/setup-keys-apps.txt"
}

teardown_file() {
  stack_down
}

setup() {
  upstream_reset
  upstream_mode 200
}

# The fields setup-keys controls, for comparison across runs.
key_state() {
  key_info "$1" | jq -S '.info | {key_alias, team_id, models, max_budget, budget_duration, rpm_limit, tpm_limit, allowed_routes}'
}
all_state() {
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_OPENCODE KEY_SYSTEM_TESTS KEY_TEST_APP; do key_state "$(test_env "$k")"; done
  for t in team-production team-experiments; do team_info "$t" | jq -S '.team_info | {models, max_budget, budget_duration}'; done
}
# production_keys: the aliases of the keys in team-production, sorted, one per line.
production_keys() {
  team_info team-production | jq -r '[.keys[].key_alias] | sort[]'
}
# apps_home <sed expression>: a copy of the fixture with the expression applied; prints its path.
apps_home() {
  sed -e "$1" "$RAPIDSELECTOR_HOME_ENV" > "$BATS_TEST_TMPDIR/home.env"
  echo "$BATS_TEST_TMPDIR/home.env"
}

@test "setup-keys makes a key for each app" {
  state="$(key_state "$(test_env KEY_TEST_APP)")"
  echo "$state"
  [ "$(jq -r '.key_alias' <<<"$state")" = "key-test-app" ]
  [ "$(jq -r '.team_id' <<<"$state")" = "team-production" ]
  [ "$(jq '.max_budget == 1' <<<"$state")" = "true" ]
  [ "$(jq -r '.budget_duration' <<<"$state")" = "30d" ]
  [ "$(jq -c '.models' <<<"$state")" = '["vmodel-simple-chat","vmodel-simple-agent"]' ]
  [ "$(jq '.rpm_limit' <<<"$state")" = "60" ]
  [ "$(jq '.tpm_limit' <<<"$state")" = "100000" ]
  [ "$(jq -c '.allowed_routes' <<<"$state")" = "$(key_state "$(test_env KEY_OPEN_WEBUI)" | jq -c '.allowed_routes')" ]
  [ "$(jq -c '.allowed_routes' <<<"$state")" = "$CHAT_ROUTES" ]
}

@test "an app's key calls its vmodels and nothing else" {
  gw_call "$(test_env KEY_TEST_APP)" vmodel-simple-chat
  [ "$GW_STATUS" = "200" ]
  upstream_reset
  gw_call "$(test_env KEY_TEST_APP)" vmodel-coding
  [[ "$GW_STATUS" =~ ^40[13]$ ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "setup-keys prints a summary without key values" {
  out="$(cat "$ARTIFACTS/setup-keys-apps.txt")"
  echo "$out"
  [ "$(grep '^key-test-app ' <<<"$out" | awk '{print $2, $3 + 0, $6, $7}')" = "team-production 1 60 100000" ]
  ! grep -q "unknown key" <<<"$out"
  for k in KEY_TEST_APP KEY_OPEN_WEBUI LITELLM_MASTER_KEY; do
    [[ "$out" != *"$(test_env "$k")"* ]]
  done
}

@test "a missing app secret stops setup-keys before any change" {
  before="$(all_state)"
  run run_setup_keys KEY_TEST_APP= BUDGET_KEY_NODE_RED=0.5
  echo "$output"
  [ "$status" -eq 3 ]
  [[ "$output" == *KEY_TEST_APP* ]]
  [ "$(all_state)" = "$before" ]
}

@test "a second run updates the app's key, not a new one" {
  keys_before="$(production_keys)"
  run run_setup_keys RAPIDSELECTOR_HOME_ENV="$(apps_home 's/^APP_TEST_APP_BUDGET=.*/APP_TEST_APP_BUDGET=0.5/; s/^APP_TEST_APP_MODELS=.*/APP_TEST_APP_MODELS=vmodel-simple-chat/')"
  echo "$output"
  [ "$status" -eq 0 ]
  state="$(key_state "$(test_env KEY_TEST_APP)")"
  [ "$(jq '.max_budget == 0.5' <<<"$state")" = "true" ]
  [ "$(jq -c '.models' <<<"$state")" = '["vmodel-simple-chat"]' ]
  # Still the one key, with the same value: /team/info lists each key's token, the sha256 of its value.
  [ "$(team_info team-production | jq -r '[.keys[] | select(.key_alias == "key-test-app") | .token] | join(" ")')" \
    = "$(printf '%s' "$(test_env KEY_TEST_APP)" | sha256sum | cut -d' ' -f1)" ]
  [ "$(production_keys)" = "$keys_before" ]
}

@test "an app taken out of the list is named, not deleted" {
  run run_setup_keys RAPIDSELECTOR_HOME_ENV="$(apps_home 's/^APP_KEYS=.*/APP_KEYS=/')"
  echo "$output"
  [ "$status" -eq 0 ]
  grep -qF "unknown key in team-production: key-test-app (not in config/home.env; delete it in LiteLLM's admin UI if it is no longer used)" <<<"$output"
  [ "$(grep -c "unknown key" <<<"$output")" = "1" ]
  gw_call "$(test_env KEY_TEST_APP)" vmodel-simple-chat
  [ "$GW_STATUS" = "200" ]
}
