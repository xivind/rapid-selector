#!/usr/bin/env bats
# Level 1: scripts/setup-keys.sh, the keys it registers, and rapidselector.sh run-script.

load helpers

setup_file() {
  stack_up
  run_setup_keys > "$ARTIFACTS/setup-keys-first.txt"
}

teardown_file() {
  stack_down
}

setup() {
  upstream_reset
  upstream_mode 200
}

# The fields setup-keys controls, plus spend and reset time, for comparison across runs.
key_state() {
  key_info "$1" | jq -S '.info | {key_alias, team_id, models, max_budget, budget_duration, rpm_limit, tpm_limit, allowed_routes, spend, budget_reset_at}'
}
team_state() {
  team_info "$1" | jq -S '.team_info | {team_alias, models, max_budget, budget_duration, spend, budget_reset_at}'
}
all_state() {
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_OPENCODE KEY_SYSTEM_TESTS; do key_state "$(test_env "$k")"; done
  for t in team-production team-experiments; do team_state "$t"; done
}

# wait_for_settled_state [quiet seconds] [ceiling seconds]: wait until all_state has not changed
# for longer than one spend write (every 10 s), so spend from earlier calls has reached the
# database. Defaults 15 and 120; fails at the ceiling, saying so.
wait_for_settled_state() {
  local quiet="${1:-15}" ceiling="${2:-120}" start=$SECONDS changed=$SECONDS last state
  last="$(all_state)"
  while [ $((SECONDS - changed)) -lt "$quiet" ]; do
    if [ $((SECONDS - start)) -ge "$ceiling" ]; then
      echo "spend still changing after $ceiling s: no $quiet s without a change" >&2
      return 1
    fi
    sleep 2
    state="$(all_state)"
    if [ "$state" != "$last" ]; then
      last="$state"
      changed=$SECONDS
    fi
  done
  echo "# state settled after $((SECONDS - start)) s, last change at $((changed - start)) s" >&3
}

@test "setup-keys registers our own key values" {
  for k in KEY_NODE_RED KEY_SYSTEM_TESTS; do
    gw_call "$(test_env "$k")" vmodel-simple-agent
    [ "$GW_STATUS" = "200" ] || { echo "$k -> $GW_STATUS $output"; false; }
  done
  gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-simple-chat
  [ "$GW_STATUS" = "200" ]
  gw_call "$(test_env KEY_OPENCODE)" vmodel-coding
  [ "$GW_STATUS" = "200" ]
  [ "$(key_state "$(test_env KEY_NODE_RED)" | jq -r '.team_id')" = "team-production" ]
  # Budgets and limits come from home.env (the example's values).
  [ "$(key_state "$(test_env KEY_NODE_RED)" | jq --argjson r "$(home_value NODE_RED_RPM)" --argjson t "$(home_value NODE_RED_TPM)" \
    --argjson b "$(home_value BUDGET_KEY_NODE_RED)" '.rpm_limit == $r and .tpm_limit == $t and .max_budget == $b')" = "true" ]
  [ "$(key_state "$(test_env KEY_SYSTEM_TESTS)" | jq --argjson b "$(home_value BUDGET_KEY_SYSTEM_TESTS)" '.max_budget == $b and .budget_duration == "30d"')" = "true" ]
  [ "$(team_state team-production | jq --argjson b "$(home_value BUDGET_TEAM_PRODUCTION)" '.max_budget == $b and .budget_duration == "30d"')" = "true" ]
  [ "$(team_state team-experiments | jq --argjson b "$(home_value BUDGET_TEAM_EXPERIMENTS)" '.max_budget == $b')" = "true" ]
  [ "$(key_state "$(test_env KEY_OPEN_WEBUI)" | jq -c '.allowed_routes')" = '["/v1/chat/completions","/chat/completions","/v1/models","/models"]' ]
  [ "$(team_state team-experiments | jq '.models | length')" = "$(config_count)" ]
  [ "$(team_state team-production | jq -c '.models | sort')" = "$(config_vmodels | jq -Rsc 'split("\n") | map(select(. != "")) | sort')" ]
}

@test "setup-keys prints a summary without key values" {
  out="$(cat "$ARTIFACTS/setup-keys-first.txt")"
  [[ "$out" == *key-open-webui* && "$out" == *key-opencode* && "$out" == *team-production* ]]
  # The limits per minute are shown: requests, then tokens.
  [ "$(grep '^ALIAS ' <<<"$out" | awk '{print $6, $7}')" = "RPM TPM" ]
  [ "$(grep '^key-opencode ' <<<"$out" | awk '{print $6, $7}')" = "$(home_value OPENCODE_RPM) $(home_value OPENCODE_TPM)" ]
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_OPENCODE KEY_SYSTEM_TESTS KEY_SYSTEM_SCRIPTS LITELLM_MASTER_KEY; do
    [[ "$out" != *"$(test_env "$k")"* ]]
  done
}

@test "second run changes nothing unexpected" {
  # Let spend from earlier calls reach the database first (written every 10 s).
  wait_for_settled_state
  before="$(all_state)"
  run_setup_keys >/dev/null
  after="$(all_state)"
  [ "$before" = "$after" ] || { diff <(echo "$before") <(echo "$after"); false; }
}

@test "setup-keys restores values edited outside the script" {
  master="$(test_env LITELLM_MASTER_KEY)"
  curl -sS -X POST "$GATEWAY_URL/key/update" -H "Authorization: Bearer $master" -H 'Content-Type: application/json' \
    -d "$(jq -nc --arg k "$(test_env KEY_NODE_RED)" '{key:$k, max_budget:100, models:["gpt-oss-120b@coreweave"], rpm_limit:1000}')" >/dev/null
  [ "$(key_state "$(test_env KEY_NODE_RED)" | jq '.max_budget == 100')" = "true" ]
  run_setup_keys >/dev/null
  state="$(key_state "$(test_env KEY_NODE_RED)")"
  [ "$(jq --argjson b "$(home_value BUDGET_KEY_NODE_RED)" --argjson r "$(home_value NODE_RED_RPM)" '.max_budget == $b and .rpm_limit == $r' <<<"$state")" = "true" ]
  [ "$(jq -c '.models | sort' <<<"$state")" = '["vmodel-advanced-agent","vmodel-simple-agent"]' ]
}

@test "node-red key may use its two vmodels only" {
  gw_call "$(test_env KEY_NODE_RED)" vmodel-advanced-agent
  [ "$GW_STATUS" = "200" ]
  upstream_reset
  gw_call "$(test_env KEY_NODE_RED)" vmodel-simple-chat
  [[ "$GW_STATUS" -ge 400 && "$GW_STATUS" -lt 500 ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "open webui key may use its two chat vmodels only" {
  gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-advanced-chat
  [ "$GW_STATUS" = "200" ]
  upstream_reset
  gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-simple-agent
  [[ "$GW_STATUS" -ge 400 && "$GW_STATUS" -lt 500 ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "virtual keys are refused on pass-through and admin routes" {
  # The body names a model the key may use, so only allowed_routes can refuse it.
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_OPENCODE KEY_SYSTEM_TESTS; do
    model=vmodel-simple-agent
    if [ "$k" = KEY_OPEN_WEBUI ]; then model=vmodel-simple-chat; fi
    if [ "$k" = KEY_OPENCODE ]; then model=vmodel-coding; fi
    for path in /openrouter/v1/chat/completions /anthropic/v1/messages /key/generate; do
      code="$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$GATEWAY_URL$path" \
        -H "Authorization: Bearer $(test_env "$k")" -H 'Content-Type: application/json' \
        -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}]}")"
      [ "$code" = "401" ] || [ "$code" = "403" ] || { echo "$k $path -> $code"; false; }
    done
  done
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "a request body cannot change the pin, zero data retention or the model list" {
  failures=()
  pin='{"order":["deepinfra/bf16"],"only":["deepinfra/bf16"],"allow_fallbacks":false,"zdr":true,"data_collection":"deny"}'
  for override in \
    '{"provider":{"order":["elsewhere"],"allow_fallbacks":true,"zdr":false}}' \
    '{"extra_body":{"provider":{"order":["elsewhere"],"zdr":false}}}' \
    '{"models":["openai/gpt-4o","anthropic/claude-3.5-sonnet"]}' \
    '{"route":"fallback","transforms":["middle-out"]}'; do
    upstream_reset
    gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-simple-chat "$override"
    body="$(upstream_requests | jq -c '.[-1].body')"
    [ "$(jq -cS '.provider' <<<"$body")" = "$(jq -cS . <<<"$pin")" ] || failures+=("$override -> provider $(jq -c .provider <<<"$body")")
    [ "$(jq -c '[has("models"), has("route"), has("transforms"), has("extra_body")]' <<<"$body")" = "[false,false,false,false]" ] \
      || failures+=("$override -> forwarded $(jq -c '{models, route, transforms}' <<<"$body")")
  done
  printf '%s\n' "${failures[@]}"
  [ "${#failures[@]}" -eq 0 ]
}

@test "a request body cannot turn on OpenRouter's server tools or plugins, and function tools pass" {
  upstream_reset
  fn='{"type":"function","function":{"name":"read_file","parameters":{"type":"object","properties":{}}}}'
  gw_call "$(test_env KEY_OPENCODE)" vmodel-coding "{\"plugins\":[{\"id\":\"web\"}],
    \"web_search_options\":{\"search_context_size\":\"high\"},\"x_search_filter\":{\"allowed_x_handles\":[\"a\"]},
    \"tools\":[{\"type\":\"openrouter:web_search\"},$fn,{\"type\":\"openrouter:subagent\"}]}"
  [ "$GW_STATUS" = "200" ] || { echo "status: $GW_STATUS $output"; false; }
  body="$(upstream_requests | jq -c '.[-1].body')"
  [ "$(jq -c '[has("plugins"), has("web_search_options"), has("x_search_filter")]' <<<"$body")" = "[false,false,false]" ] \
    || { echo "forwarded: $body"; false; }
  [ "$(jq -c '[.tools[].type]' <<<"$body")" = '["function"]' ] || { echo "tools: $(jq -c .tools <<<"$body")"; false; }
  [ "$(jq -r '.tools[0].function.name' <<<"$body")" = "read_file" ]
}

@test "node-red key is refused for an underlying model string" {
  upstream_reset
  gw_call "$(test_env KEY_NODE_RED)" openrouter/moonshotai/kimi-k3
  [[ "$GW_STATUS" -ge 400 && "$GW_STATUS" -lt 500 ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "run-script passes secrets to the script and not to docker" {
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/usr/bin/env bash\necho docker-was-called >> "%s/docker-called"\n' "$BATS_TEST_TMPDIR" > "$BATS_TEST_TMPDIR/bin/docker"
  chmod +x "$BATS_TEST_TMPDIR/bin/docker"
  printf '#!/usr/bin/env bash\n[ -n "$LITELLM_MASTER_KEY" ] && [ -n "$KEY_NODE_RED" ] && echo "got-secrets $1"\n' > "$BATS_TEST_TMPDIR/probe.sh"
  chmod +x "$BATS_TEST_TMPDIR/probe.sh"
  run env PATH="$BATS_TEST_TMPDIR/bin:$PATH" RAPIDSELECTOR_ENV_FILE="$TEST_ENV_FILE" \
    "$REPO/rapidselector.sh" run-script "$BATS_TEST_TMPDIR/probe.sh" arg1
  [ "$status" -eq 0 ]
  [ "$output" = "got-secrets arg1" ]
  [ ! -e "$BATS_TEST_TMPDIR/docker-called" ]
}

@test "scripts key exists with only its routes" {
  state="$(key_info "$(test_env KEY_SYSTEM_SCRIPTS)" | jq -c '.info')"
  [ "$(jq -r '.key_alias' <<<"$state")" = "key-system-scripts" ]
  [ "$(jq -r '.user_id' <<<"$state")" = "key-system-scripts" ]
  [ "$(jq '.team_id == null and .max_budget == null' <<<"$state")" = "true" ]
  # The route list and the role are read from setup-keys.sh, the one place they are defined.
  routes="$(sed -n "s/^SCRIPTS_ROUTES='\(.*\)'$/\1/p" "$REPO/scripts/setup-keys.sh")"
  role="$(sed -n 's/^SCRIPTS_ROLE=//p' "$REPO/scripts/setup-keys.sh")"
  [ -n "$routes" ]
  [ -n "$role" ]
  [ "$(jq -c '.allowed_routes' <<<"$state")" = "$(jq -c . <<<"$routes")" ]
  user="$(curl -sS -G -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" \
    --data-urlencode "user_id=key-system-scripts" "$GATEWAY_URL/user/info")"
  [ "$(jq -r '.user_info.user_role' <<<"$user")" = "$role" ]
  # After several runs, the user scripts still owns exactly one key: no key created by /user/new.
  [ "$(jq '.keys | length' <<<"$user")" = "1" ]
  [[ "$(cat "$ARTIFACTS/setup-keys-first.txt")" != *"$(test_env KEY_SYSTEM_SCRIPTS)"* ]]
}

@test "each production key gets exactly its vmodels" {
  [ "$(key_state "$(test_env KEY_OPEN_WEBUI)" | jq -c '.models | sort')" = '["vmodel-advanced-chat","vmodel-simple-chat"]' ]
  [ "$(key_state "$(test_env KEY_NODE_RED)" | jq -c '.models | sort')" = '["vmodel-advanced-agent","vmodel-simple-agent"]' ]
  [ "$(key_state "$(test_env KEY_OPENCODE)" | jq -c '.models')" = '["vmodel-coding"]' ]
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_OPENCODE; do
    [ "$(key_state "$(test_env "$k")" | jq -r '.team_id')" = "team-production" ]
  done
  [ "$(key_state "$(test_env KEY_SYSTEM_TESTS)" | jq -r '.team_id')" = "team-experiments" ]
  [ "$(key_state "$(test_env KEY_SYSTEM_TESTS)" | jq '.models | length')" = "$(config_count)" ]
}

@test "opencode key has its budget and limits from home.env" {
  [ "$(key_state "$(test_env KEY_OPENCODE)" | jq --argjson b "$(home_value BUDGET_KEY_OPENCODE)" \
    --argjson r "$(home_value OPENCODE_RPM)" --argjson t "$(home_value OPENCODE_TPM)" \
    '.max_budget == $b and .rpm_limit == $r and .tpm_limit == $t and .budget_duration == "30d"')" = "true" ]
  [ "$(key_state "$(test_env KEY_OPEN_WEBUI)" | jq --argjson b "$(home_value BUDGET_KEY_OPEN_WEBUI)" '.max_budget == $b and .rpm_limit == null')" = "true" ]
}
