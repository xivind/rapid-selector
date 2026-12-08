#!/usr/bin/env bats
# Level 1: key and team budgets block, and recorded spend survives a gateway restart.
# Every fake answer reports 100 prompt and 500000 completion tokens, so one vmodel-simple-agent call
# costs 100 x $0.02/M + 500000 x $0.04/M, about $0.02, at the example config's price.

load helpers

FINDINGS="$ARTIFACTS/findings.txt"

setup_file() {
  configured_stack_up
  # team-production at $0.03, its one client's budget lowered first to fit within it (rule 10).
  configure system-tests 0.03 open-webui 0.03 budgets 10 0.03 2
  # A key in team-production with no budget of its own, made with the master key, so the team's
  # budget is what blocks it. The configurator never makes one (every client has a budget within
  # its team's), and lists it as an unknown key.
  TEAM_KEY="sk-test-$(openssl rand -hex 16)"
  export TEAM_KEY
  K="$TEAM_KEY" jq -nc '{key: env.K, key_alias: "key-team-budget-test", team_id: "team-production",
      models: ["vmodel-simple-agent"]}' \
    | curl -sSf -o /dev/null -X POST -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" \
        -H 'Content-Type: application/json' --data-binary @- "$GATEWAY_URL/key/generate"
}

teardown_file() {
  stack_down
}

setup() {
  fake_tokens 100 500000
}

# call_until_refused <key> <model> <max_calls>: sets CALLS (successful calls before the refusal),
# REFUSED_STATUS and REFUSED_BODY. Waits after each call so batched spend reaches the database.
call_until_refused() {
  CALLS=0
  REFUSED_STATUS=""
  local i
  for ((i = 1; i <= $3; i++)); do
    gw_call "$1" "$2"
    if [ "$GW_STATUS" != "200" ]; then
      REFUSED_STATUS="$GW_STATUS"
      REFUSED_BODY="$output"
      return 0
    fi
    CALLS=$((CALLS + 1))
    sleep 12
  done
}

@test "key budget blocks" {
  call_until_refused "$(test_env KEY_SYSTEM_TESTS)" vmodel-simple-agent 6
  spend="$(key_info "$(test_env KEY_SYSTEM_TESTS)" | jq -r '.info.spend')"
  echo "$(date -u +%FT%TZ) budgets.bats: key budget 0.03: $CALLS calls succeeded, then HTTP $REFUSED_STATUS; recorded spend $spend; body $REFUSED_BODY" >> "$FINDINGS"
  # Refused by the budget itself (docs/provider-facts.md: 422 budget_exceeded), not by a rate limit.
  [ "$REFUSED_STATUS" = "422" ]
  [ "$(jq -r '.error.type' <<<"$REFUSED_BODY")" = "budget_exceeded" ]
  [ "$CALLS" -le 4 ]
}

@test "team budget blocks" {
  call_until_refused "$TEAM_KEY" vmodel-simple-agent 6
  spend="$(team_info team-production | jq -r '.team_info.spend')"
  echo "$(date -u +%FT%TZ) budgets.bats: team budget 0.03: $CALLS calls succeeded, then HTTP $REFUSED_STATUS; team spend $spend; body $REFUSED_BODY" >> "$FINDINGS"
  # Refused by the team budget itself: the key has no budget or rate limits of its own.
  [ "$REFUSED_STATUS" = "422" ]
  [ "$(jq -r '.error.type' <<<"$REFUSED_BODY")" = "budget_exceeded" ]
  [ "$CALLS" -le 4 ]
}

@test "spend survives a gateway restart" {
  gw_call "$(test_env KEY_SYSTEM_TESTS)" vmodel-simple-agent
  [ "$GW_STATUS" != "200" ]
  sleep 15
  (cd "$REPO" && RAPIDSELECTOR_ENV_FILE="$TEST_ENV_FILE" ./rapidselector.sh \
    -f docker-compose.yml -f tests/compose.fakes.yml -f tests/compose.test.yml restart gateway >/dev/null 2>&1)
  for _ in $(seq 1 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' rapidselector-gateway)" = "healthy" ] && break
    sleep 3
  done
  gw_call "$(test_env KEY_SYSTEM_TESTS)" vmodel-simple-agent
  [ "$GW_STATUS" != "200" ] || { echo "a spent key was accepted after restart"; false; }
}
