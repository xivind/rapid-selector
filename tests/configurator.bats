#!/usr/bin/env bats
# Level 1: the configurator in the full stack, against the fake upstream (cloud sandbox only).
# It works in a copy of config/ (tests/compose.configurator.yml), and the gateway reads the file it writes.

load helpers

CONFIG_DIR="$ARTIFACTS/config"
FINDINGS="$ARTIFACTS/findings.txt"

# docker compose for this file's stack.
stack_compose() {
  RAPIDSELECTOR_GATEWAY_CONFIG="$CONFIG_DIR/gateway.yaml" docker compose --project-directory "$REPO" \
    --env-file "$TEST_ENV_FILE" -f "$REPO/docker-compose.yml" -f "$REPO/tests/compose.fakes.yml" \
    -f "$REPO/tests/compose.test.yml" -f "$REPO/tests/compose.configurator.yml" "$@"
}

setup_file() {
  rm -rf "$CONFIG_DIR"
  mkdir -p "$CONFIG_DIR"
  cp "$REPO/config/gateway.example.yaml" "$REPO/config/model-findings.example.md" "$CONFIG_DIR/"
  # The gateway needs a file to start with; the first Apply replaces it.
  cp "$REPO/config/gateway.example.yaml" "$CONFIG_DIR/gateway.yaml"
  RAPIDSELECTOR_GATEWAY_CONFIG="$CONFIG_DIR/gateway.yaml" stack_up tests/compose.configurator.yml
}

teardown_file() {
  stack_down
}

setup() {
  upstream_reset
  upstream_mode 200
}

finding() {
  echo "$(date -u +%FT%TZ) configurator.bats: $*" >> "$FINDINGS"
}

# api <method> <path> [json]: call the configurator's API with the password; sets $output and $API_STATUS.
api() {
  local args=(-sS -o "$BATS_TEST_TMPDIR/api-body" -w '%{http_code}' -X "$1"
    -H "Authorization: Bearer $(test_env CONFIGURATOR_PASSWORD)")
  [ -z "${3:-}" ] || args+=(-H 'Content-Type: application/json' -d "$3")
  API_STATUS="$(curl "${args[@]}" "$CONFIGURATOR_URL/api$2")"
  output="$(cat "$BATS_TEST_TMPDIR/api-body")"
}

# restart_gateway: restart it and wait until it is healthy again on the file it now reads.
restart_gateway() {
  stack_compose restart gateway >/dev/null
  local deadline=$((SECONDS + 240)) health
  while [ "$SECONDS" -lt "$deadline" ]; do
    health="$(docker inspect -f '{{.State.Health.Status}}' rapidselector-gateway)"
    [ "$health" = "healthy" ] && return 0
    sleep 3
  done
  stack_compose logs --tail 40 gateway >&2
  echo "the gateway is $health after the restart" >&2
  return 1
}

model_info() {
  curl -sS -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" "$GATEWAY_URL/model/info"
}

@test "the image builds and the configurator is healthy, running as the host user" {
  [ "$(docker inspect -f '{{.State.Health.Status}}' rapidselector-configurator)" = "healthy" ]
  [ "$(docker inspect -f '{{.Config.User}}' rapidselector-configurator)" = "$(id -u):$(id -g)" ]
  [ "$(curl -sS "$CONFIGURATOR_URL/health" | jq -r .status)" = "ok" ]
}

@test "the page needs the password, and the first start says Not applied yet" {
  [ "$(curl -sS -o /dev/null -w '%{http_code}' "$CONFIGURATOR_URL/")" = "303" ]
  [ "$(curl -sS -o /dev/null -w '%{http_code}' --data-urlencode password=wrong "$CONFIGURATOR_URL/login")" = "401" ]
  [ "$(curl -sS -o /dev/null -w '%{http_code}' "$CONFIGURATOR_URL/api/configuration")" = "401" ]
  jar="$BATS_TEST_TMPDIR/jar"
  curl -sS -c "$jar" -o /dev/null --data-urlencode "password=$(test_env CONFIGURATOR_PASSWORD)" "$CONFIGURATOR_URL/login"
  run curl -sS -b "$jar" "$CONFIGURATOR_URL/"
  [[ "$output" == *"Not applied yet"* ]]
  # The footer names the commit the image was built from (rapidselector.sh passes it).
  [[ "$output" == *"$(git -C "$REPO" rev-parse --short HEAD)"* ]]
}

@test "Apply writes config/gateway.yaml as the host user, and LiteLLM gets the teams and keys" {
  api POST /apply
  echo "$output"
  [ "$API_STATUS" = "200" ]
  [ "$(jq -r .file_changed <<<"$output")" = "true" ]
  [ "$(jq -c .missing <<<"$output")" = "[]" ]
  [ "$(stat -c %u "$CONFIG_DIR/gateway.yaml")" = "$(id -u)" ]
  [ "$(team_info team-production | jq -r '.team_info.max_budget')" = "6.0" ]
  [ "$(team_info team-experiments | jq -r '.team_info.max_budget')" = "2.0" ]
  [ "$(key_info "$(test_env KEY_OPEN_WEBUI)" | jq -r '.info.key_alias + " " + .info.team_id')" = "key-open-webui team-production" ]
  [ "$(key_info "$(test_env KEY_SYSTEM_TESTS)" | jq -r '.info.key_alias + " " + .info.team_id')" = "key-system-tests team-experiments" ]
  # The gateway starts on the file the configurator wrote.
  restart_gateway
  [ "$(model_info | jq '[.data[].model_name] | unique | length')" = "$(config_count)" ]
}

@test "a changed model reaches the gateway after a restart" {
  api POST /models/vmodel-simple-agent/change '{"model_id":"openai/gpt-oss-120b","tag":"coreweave/fp4"}'
  echo "$output"
  [ "$API_STATUS" = "200" ]
  [ "$(jq -r .applied.file_changed <<<"$output")" = "true" ]
  # Written through a temporary file and a rename: the single-file mount sees it after a restart.
  restart_gateway
  [ "$(model_info | jq -r '.data[] | select(.model_name == "vmodel-simple-agent") | .litellm_params.model')" \
    = "openrouter/openai/gpt-oss-120b" ]
  gw_call "$(test_env KEY_SYSTEM_TESTS)" vmodel-simple-agent
  [ "$GW_STATUS" = "200" ]
  [ "$(upstream_requests | jq -r '.[-1].body.provider.order[0]')" = "coreweave/fp4" ]
}

@test "a client's own reasoning_effort against the configured one" {
  # kimi-k3@deepinfra is configured with high; the call asks for low.
  gw_call "$(test_env KEY_SYSTEM_TESTS)" kimi-k3@deepinfra '{"reasoning_effort":"low"}'
  [ "$GW_STATUS" = "200" ]
  body="$(upstream_requests | jq '.[-1].body')"
  effort="$(jq -r '.reasoning_effort // .reasoning.effort // empty' <<<"$body")"
  finding "kimi-k3 configured high, client sent low, upstream got: $(jq -c '{reasoning_effort, reasoning}' <<<"$body")"
  [ "$effort" = "low" ] || [ "$effort" = "high" ]
}

@test "a client made through the API calls its vmodel and is refused another" {
  api POST /clients '{"name":"test-app","team":"production","budget":"0.5","rpm":30,"tpm":100000,"models":["vmodel-simple-agent"]}'
  echo "$output"
  [ "$API_STATUS" = "201" ]
  key="$(jq -r .key <<<"$output")"
  echo "$key" > "$BATS_FILE_TMPDIR/test-app-key"
  gw_call "$key" vmodel-simple-agent
  [ "$GW_STATUS" = "200" ]
  gw_call "$key" vmodel-coding
  [ "$GW_STATUS" -ge 400 ] && [ "$GW_STATUS" -lt 500 ]
}

@test "a budget that does not fit is refused, and LiteLLM keeps the old one" {
  api PUT /budgets '{"global":"1","production":"6","experiments":"2"}'
  echo "$output"
  [ "$API_STATUS" = "422" ]
  [ "$(jq '.problems | length' <<<"$output")" -ge 1 ]
  [ "$(team_info team-production | jq -r '.team_info.max_budget')" = "6.0" ]
}

@test "the backup command gives a readable copy" {
  stack_compose exec -T configurator python -m app.storage.backup > "$BATS_TEST_TMPDIR/copy.sqlite"
  run python3 - "$BATS_TEST_TMPDIR/copy.sqlite" <<'PY'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print(db.execute("pragma integrity_check").fetchone()[0])
print(" ".join(sorted(r[0] for r in db.execute("select name from clientrow"))))
PY
  echo "$output"
  [ "${lines[0]}" = "ok" ]
  [ "${lines[1]}" = "open-webui system-tests test-app" ]
}

@test "the configurator's log holds no secret, in the agreed line format" {
  logs="$(stack_compose logs --no-log-prefix configurator 2>&1)"
  for name in CONFIGURATOR_PASSWORD CONFIGURATOR_SECRET_KEY LITELLM_MASTER_KEY KEY_OPEN_WEBUI KEY_SYSTEM_TESTS \
              OPENROUTER_MANAGEMENT_KEY; do
    value="$(test_env "$name")"
    [ -n "$value" ]
    [[ "$logs" != *"$value"* ]] || { echo "$name is in the log"; false; }
  done
  app_key="$(cat "$BATS_FILE_TMPDIR/test-app-key" 2>/dev/null || true)"
  [[ "$app_key" == sk-* ]] || { echo "no key from the client test to look for"; false; }
  [[ "$logs" != *"$app_key"* ]] || { echo "test-app's key is in the log"; false; }
  # YYYY-MM-DD HH:MM:SS LEVEL message, uvicorn's lines too.
  bad="$(grep -Ev '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} [A-Z]+ ' <<<"$logs" || true)"
  [ -z "$bad" ] || { echo "lines in another format:"; echo "$bad"; false; }
}
