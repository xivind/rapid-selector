#!/usr/bin/env bats
# Level 1: how LiteLLM's /v1/systemone (OpenRouter's Decisions shape) treats an entry's pin, a key's
# models and routes, spend and budgets, against the fake upstream. Free: no real model call.

load helpers

FINDINGS="$ARTIFACTS/findings.txt"
CHAT_ROUTES='["/v1/chat/completions","/chat/completions","/v1/models","/models"]'
DECISION_ROUTES='["/v1/systemone","/systemone"]'
PINNED='{"order":["deepinfra/fp8"],"only":["deepinfra/fp8"],"allow_fallbacks":false,"zdr":true,"data_collection":"deny"}'

setup_file() {
  export RAPIDSELECTOR_GATEWAY_CONFIG="$REPO/tests/config.decisions.yaml"
  stack_up
  # A team for the temporary keys, made with the master key (setup-keys.sh is not used here).
  local master names
  master="$(test_env LITELLM_MASTER_KEY)"
  names="$(curl -sS -H "Authorization: Bearer $master" "$GATEWAY_URL/model/info" | jq -c '[.data[].model_name] | unique')"
  curl -sS -X POST -H "Authorization: Bearer $master" -H 'Content-Type: application/json' "$GATEWAY_URL/team/new" \
    -d "$(jq -nc --argjson m "$names" '{team_id:"team-experiments", team_alias:"team-experiments", models:$m, max_budget:5, budget_duration:"30d"}')" >/dev/null
}

teardown_file() {
  stack_down
}

setup() {
  MASTER="$(test_env LITELLM_MASTER_KEY)"
  upstream_reset
  upstream_mode 200
}

finding() {
  echo "$(date -u +%FT%TZ) decisions.bats: $*" >> "$FINDINGS"
}

last_request() {
  upstream_requests | jq '.[-1]'
}

# temp_key <models json> <routes json> [max_budget]: a new key in team-experiments; prints its value.
temp_key() {
  curl -sS -X POST -H "Authorization: Bearer $MASTER" -H 'Content-Type: application/json' "$GATEWAY_URL/key/generate" \
    -d "$(jq -nc --argjson m "$1" --argjson r "$2" --argjson b "${3:-null}" \
      '{team_id:"team-experiments", models:$m, allowed_routes:$r, max_budget:$b}')" | jq -r '.key'
}

@test "systemone reaches the upstream with the pinned provider" {
  sys1_call "$MASTER" vmodel-decision
  req="$(last_request)"
  finding "vmodel-decision on /v1/systemone: HTTP $GW_STATUS; upstream path $(jq -r '.path' <<<"$req");" \
    "max_tokens in body: $(jq -c '.body | has("max_tokens")' <<<"$req") ($(jq -c '.body.max_tokens' <<<"$req"));" \
    "provider $(jq -c '.body.provider' <<<"$req"); body keys $(jq -c '.body | keys' <<<"$req"); response $output"
  [ "$GW_STATUS" = "200" ]
  [ "$(jq -r '.body.model' <<<"$req")" = "cloudflare/clef-flash" ]
  [ "$(jq -c '.body.provider' <<<"$req")" = "$(jq -c . <<<"$PINNED")" ] || { echo "provider: $(jq -c '.body.provider' <<<"$req")"; false; }
}

@test "systemone strips routing fields the client sends" {
  sys1_call "$MASTER" vmodel-decision \
    '{"provider":{"order":["cloudflare"]},"models":["openai/gpt-4o"],"extra_body":{"provider":{"only":["cloudflare"]}}}'
  req="$(last_request)"
  finding "client routing fields on /v1/systemone: HTTP $GW_STATUS; upstream provider $(jq -c '.body.provider' <<<"$req"), models $(jq -c '.body.models' <<<"$req")"
  [ "$GW_STATUS" = "200" ]
  [ "$(jq -c '.body.provider' <<<"$req")" = "$(jq -c . <<<"$PINNED")" ]
  [ "$(jq -c '.body | has("models")' <<<"$req")" = "false" ]
}

@test "a key without the decision name is refused on systemone" {
  key="$(temp_key '["vmodel-simple-chat"]' "$(jq -c '. + '"$DECISION_ROUTES" <<<"$CHAT_ROUTES")")"
  sys1_call "$key" vmodel-decision
  finding "key without vmodel-decision in its models on /v1/systemone: HTTP $GW_STATUS, upstream requests $(upstream_requests | jq length)"
  [[ "$GW_STATUS" =~ ^40[13]$ ]]
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "a key without the route is refused on systemone" {
  key="$(temp_key '["vmodel-decision"]' "$CHAT_ROUTES")"
  sys1_call "$key" vmodel-decision
  finding "key without the decision routes on /v1/systemone: HTTP $GW_STATUS, upstream requests $(upstream_requests | jq length)"
  [[ "$GW_STATUS" =~ ^40[13]$ ]]
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "a key may not name a model outside its list on systemone" {
  key="$(temp_key '["vmodel-decision"]' "$DECISION_ROUTES")"
  sys1_call "$key" gpt-oss-120b@coreweave
  finding "key limited to vmodel-decision naming gpt-oss-120b@coreweave on /v1/systemone: HTTP $GW_STATUS, upstream requests $(upstream_requests | jq length)"
  [[ "$GW_STATUS" =~ ^40[13]$ ]]
  [ "$(upstream_requests | jq length)" = "0" ]
}

@test "systemone records spend above zero" {
  upstream_mode 200 0.01
  sys1_call "$MASTER" vmodel-decision
  finding "spend on /v1/systemone with upstream usage.cost 0.01 and 100 input tokens: x-litellm-response-cost=$GW_COST" \
    "(configured price gives $(jq -n '100 * 0.000000019'), upstream cost 0.01)"
  [ "$GW_STATUS" = "200" ]
  [ -n "$GW_COST" ]
  [ "$(jq -n --argjson c "$GW_COST" '$c > 0')" = "true" ]
}

@test "a key over its budget is refused on systemone" {
  # 1,000,000 input tokens at $0.019/M, and the same as upstream cost: $0.019 a call either way.
  curl -sS -X POST "$FAKE_UPSTREAM_URL/_mode" -d '{"status":200,"prompt_tokens":1000000,"completion_tokens":0,"cost":0.019}' >/dev/null
  key="$(temp_key '["vmodel-decision"]' "$DECISION_ROUTES" 0.03)"
  calls=0 status=""
  for _ in 1 2 3 4 5 6; do
    sys1_call "$key" vmodel-decision
    if [ "$GW_STATUS" != "200" ]; then status="$GW_STATUS"; break; fi
    calls=$((calls + 1))
    sleep 12
  done
  finding "key budget 0.03 on /v1/systemone at 0.019 a call: $calls calls succeeded, then HTTP $status; recorded spend $(key_spend "$key"); body $output"
  [ -n "$status" ]
  [ "$calls" -le 3 ]
}

@test "vmodel-decision on chat completions fails cleanly" {
  gw_call "$MASTER" vmodel-decision
  live="$(curl -sS -o /dev/null -w '%{http_code}' "$GATEWAY_URL/health/liveliness")"
  finding "vmodel-decision on /v1/chat/completions: HTTP $GW_STATUS; upstream paths $(upstream_requests | jq -c '[.[].path]'); body $output"
  [ "$GW_STATUS" -ge 400 ]
  [ "$live" = "200" ]
}
