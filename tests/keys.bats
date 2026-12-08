#!/usr/bin/env bats
# Level 1: the keys the configurator makes, and what the gateway lets a client key do with them:
# each key's names and team, the routes it is refused, and a request body that tries to change
# the pin or turn on OpenRouter's paid extras (gateway/request_guard.py).

load helpers

setup_file() {
  configured_stack_up
  configure
  # A production client of the home's own, as made in the page: its key is shown once.
  api POST /clients '{"name":"test-agent","team":"production","budget":"0.5","rpm":30,"tpm":1000000,"models":["vmodel-simple-agent","vmodel-coding"]}'
  [ "$API_STATUS" = "201" ] || { echo "New client: HTTP $API_STATUS $output" >&2; return 1; }
  CLIENT_KEY="$(jq -r .key <<<"$output")"
  export CLIENT_KEY
}

teardown_file() {
  stack_down
}

setup() {
  upstream_reset
  upstream_mode 200
}

# key_state <key value>: the fields the configurator sets on a key.
key_state() {
  key_info "$1" | jq -S '.info | {key_alias, team_id, models, max_budget, budget_duration, rpm_limit, tpm_limit, allowed_routes}'
}

@test "each key gets exactly its names, team, budget and routes" {
  routes='["/chat/completions","/models","/v1/chat/completions","/v1/models"]'
  state="$(key_state "$(test_env KEY_OPEN_WEBUI)")"
  [ "$(jq -c '.models | sort' <<<"$state")" = '["vmodel-advanced-chat","vmodel-simple-chat"]' ]
  [ "$(jq -r '.key_alias + " " + .team_id' <<<"$state")" = "key-open-webui team-production" ]
  [ "$(jq '.rpm_limit == null and .tpm_limit == null and .budget_duration == "30d"' <<<"$state")" = "true" ]
  state="$(key_state "$(test_env KEY_SYSTEM_TESTS)")"
  [ "$(jq -r '.key_alias + " " + .team_id' <<<"$state")" = "key-system-tests team-experiments" ]
  [ "$(jq '.models | length' <<<"$state")" = "$(config_count)" ]
  state="$(key_state "$CLIENT_KEY")"
  [ "$(jq -c '.models | sort' <<<"$state")" = '["vmodel-coding","vmodel-simple-agent"]' ]
  [ "$(jq -r '.key_alias + " " + .team_id' <<<"$state")" = "key-test-agent team-production" ]
  [ "$(jq '.max_budget == 0.5 and .rpm_limit == 30 and .tpm_limit == 1000000 and .budget_duration == "30d"' <<<"$state")" = "true" ]
  for k in "$(test_env KEY_OPEN_WEBUI)" "$(test_env KEY_SYSTEM_TESTS)" "$CLIENT_KEY"; do
    [ "$(key_state "$k" | jq -c '.allowed_routes | sort')" = "$routes" ] || { key_state "$k" | jq -c .allowed_routes; false; }
  done
}

@test "open webui key may use its two chat vmodels only" {
  gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-advanced-chat
  [ "$GW_STATUS" = "200" ]
  upstream_reset
  gw_call "$(test_env KEY_OPEN_WEBUI)" vmodel-simple-agent
  [[ "$GW_STATUS" -ge 400 && "$GW_STATUS" -lt 500 ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "a production client may use its own vmodels only" {
  gw_call "$CLIENT_KEY" vmodel-simple-agent
  [ "$GW_STATUS" = "200" ]
  upstream_reset
  gw_call "$CLIENT_KEY" vmodel-simple-chat
  [[ "$GW_STATUS" -ge 400 && "$GW_STATUS" -lt 500 ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "a production client is refused an underlying model string" {
  gw_call "$CLIENT_KEY" openrouter/moonshotai/kimi-k3
  [[ "$GW_STATUS" -ge 400 && "$GW_STATUS" -lt 500 ]] || { echo "status: $GW_STATUS"; false; }
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "virtual keys are refused on pass-through and admin routes" {
  # The body names a model the key may use, so only allowed_routes can refuse it.
  for k in "open-webui vmodel-simple-chat" "system-tests vmodel-simple-agent" "test-agent vmodel-simple-agent"; do
    read -r client model <<<"$k"
    case "$client" in
      open-webui) key="$(test_env KEY_OPEN_WEBUI)" ;;
      system-tests) key="$(test_env KEY_SYSTEM_TESTS)" ;;
      test-agent) key="$CLIENT_KEY" ;;
    esac
    for path in /openrouter/v1/chat/completions /anthropic/v1/messages /key/generate; do
      code="$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$GATEWAY_URL$path" \
        -H "Authorization: Bearer $key" -H 'Content-Type: application/json' \
        -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}]}")"
      [ "$code" = "401" ] || [ "$code" = "403" ] || { echo "$client $path -> $code"; false; }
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
  fn='{"type":"function","function":{"name":"read_file","parameters":{"type":"object","properties":{}}}}'
  gw_call "$CLIENT_KEY" vmodel-coding "{\"plugins\":[{\"id\":\"web\"}],
    \"web_search_options\":{\"search_context_size\":\"high\"},\"x_search_filter\":{\"allowed_x_handles\":[\"a\"]},
    \"tools\":[{\"type\":\"openrouter:web_search\"},$fn,{\"type\":\"openrouter:subagent\"}]}"
  [ "$GW_STATUS" = "200" ] || { echo "status: $GW_STATUS $output"; false; }
  body="$(upstream_requests | jq -c '.[-1].body')"
  [ "$(jq -c '[has("plugins"), has("web_search_options"), has("x_search_filter")]' <<<"$body")" = "[false,false,false]" ] \
    || { echo "forwarded: $body"; false; }
  [ "$(jq -c '[.tools[].type]' <<<"$body")" = '["function"]' ] || { echo "tools: $(jq -c .tools <<<"$body")"; false; }
  [ "$(jq -r '.tools[0].function.name' <<<"$body")" = "read_file" ]
}
