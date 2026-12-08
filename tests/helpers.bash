# Shared helpers for the level 1 bats tests. Load with `load helpers`.
# shellcheck shell=bash

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARTIFACTS="$REPO/tests/.artifacts"
TEST_ENV_FILE="$ARTIFACTS/test.env"
FAKE_UPSTREAM_URL="http://127.0.0.1:18000"
FAKE_SECRETS_URL="http://127.0.0.1:18002"
GATEWAY_PORT="${GATEWAY_PORT:-4000}"
GATEWAY_URL="http://127.0.0.1:${GATEWAY_PORT}"
CONFIGURATOR_PORT="${CONFIGURATOR_PORT:-4020}"
CONFIGURATOR_URL="http://127.0.0.1:${CONFIGURATOR_PORT}"
export REPO ARTIFACTS TEST_ENV_FILE FAKE_UPSTREAM_URL FAKE_SECRETS_URL GATEWAY_PORT GATEWAY_URL CONFIGURATOR_PORT CONFIGURATOR_URL

# Every suite runs against the example config, so a fresh clone and the owner's machine test the
# same thing. rapidselector.sh and Compose read this variable (for tests only).
export RAPIDSELECTOR_GATEWAY_CONFIG="$REPO/config/gateway.example.yaml"
# The configurator's copy of config/ in the stack tests: it writes there, never in the repository's config/.
CONFIG_COPY="$ARTIFACTS/config"
export CONFIG_COPY

# config_count: the number of entries in the gateway config.
config_count() {
  grep -c '^  - model_name:' "$RAPIDSELECTOR_GATEWAY_CONFIG"
}

# config_vmodels: the names of the entries of kind vmodel, one per line.
config_vmodels() {
  awk '/^  - model_name:/ { name = $3 } /^      rapidselector_kind: vmodel$/ { print name }' "$RAPIDSELECTOR_GATEWAY_CONFIG"
}

mkdir -p "$ARTIFACTS"

# RAPIDSELECTOR_SECRETS and RAPIDSELECTOR_OPTIONAL_SECRETS: the names the test env file gets random values for.
# shellcheck source=SCRIPTDIR/../scripts/lib.sh
. "$REPO/scripts/lib.sh"

# Write tests/.artifacts/test.env with test settings and random secrets. A file from an older
# run keeps its values and gains any secret name added since, so the stack tests do not fail
# on a missing value.
ensure_test_env() {
  local name
  if [ ! -f "$TEST_ENV_FILE" ]; then
    {
      echo "RAPIDSELECTOR_LAN_ADDRESS=127.0.0.1"
      echo "GATEWAY_PORT=${GATEWAY_PORT}"
      echo "CHAT_PORT=4010"
      echo "SECRETS_SOURCE=env"
    } > "$TEST_ENV_FILE"
  fi
  grep -q '^CONFIGURATOR_PORT=' "$TEST_ENV_FILE" || echo "CONFIGURATOR_PORT=${CONFIGURATOR_PORT}" >> "$TEST_ENV_FILE"
  # The optional management key too: the configurator and the fake OpenRouter need it.
  for name in "${RAPIDSELECTOR_SECRETS[@]}" "${RAPIDSELECTOR_OPTIONAL_SECRETS[@]}"; do
    grep -q "^$name=." "$TEST_ENV_FILE" && continue
    sed -i "/^$name=\$/d" "$TEST_ENV_FILE"
    case "$name" in
      KEY_*) echo "$name=sk-test-$(openssl rand -hex 16)" ;;
      *) echo "$name=$(openssl rand -hex 24)" ;;
    esac >> "$TEST_ENV_FILE"
  done
}

# Read one value from the test env file.
test_env() {
  grep -m1 "^$1=" "$TEST_ENV_FILE" | cut -d= -f2-
}

# docker compose with the fakes overlay only (no gateway stack).
compose_fakes() {
  docker compose --project-directory "$REPO" -f "$REPO/tests/compose.fakes.yml" "$@"
}

fakes_up() {
  [ -f "$ARTIFACTS/secrets.json" ] || echo '{}' > "$ARTIFACTS/secrets.json"
  compose_fakes up -d --wait fake-upstream fake-secrets >/dev/null
}

fakes_down() {
  compose_fakes down -v >/dev/null 2>&1 || true
}

# Start the full test stack, with optional overlay files (paths relative to the repository).
stack_up() {
  ensure_test_env
  [ -f "$ARTIFACTS/secrets.json" ] || echo '{}' > "$ARTIFACTS/secrets.json"
  local files=(-f "$REPO/docker-compose.yml" -f "$REPO/tests/compose.fakes.yml" -f "$REPO/tests/compose.test.yml")
  local overlay
  for overlay in "$@"; do files+=(-f "$REPO/$overlay"); done
  if [ -x "$REPO/rapidselector.sh" ]; then
    (cd "$REPO" && RAPIDSELECTOR_ENV_FILE="$TEST_ENV_FILE" ./rapidselector.sh "${files[@]}" up -d --build --wait)
  else
    docker compose --project-directory "$REPO" --env-file "$TEST_ENV_FILE" "${files[@]}" up -d --build --wait
  fi
}

# configured_stack_up [overlays...]: the full stack with the configurator working in a fresh copy of
# config/ (tests/compose.configurator.yml); the gateway reads the file the configurator writes there.
configured_stack_up() {
  rm -rf "$CONFIG_COPY"
  mkdir -p "$CONFIG_COPY"
  cp "$REPO/config/gateway.example.yaml" "$REPO/config/model-findings.example.md" "$CONFIG_COPY/"
  # The gateway needs a file to start with; the first Apply replaces it.
  cp "$REPO/config/gateway.example.yaml" "$CONFIG_COPY/gateway.yaml"
  RAPIDSELECTOR_GATEWAY_CONFIG="$CONFIG_COPY/gateway.yaml" stack_up tests/compose.configurator.yml "$@"
}

# api <method> <path> [json]: call the configurator's API with the password; sets $output and $API_STATUS.
api() {
  local body args
  body="$(mktemp)"
  args=(-sS -o "$body" -w '%{http_code}' -X "$1" -H "Authorization: Bearer $(test_env CONFIGURATOR_PASSWORD)")
  [ -z "${3:-}" ] || args+=(-H 'Content-Type: application/json' -d "$3")
  API_STATUS="$(curl "${args[@]}" "$CONFIGURATOR_URL/api$2")"
  output="$(cat "$body")"
  rm -f "$body"
}

# configure [<client> <budget>]... [budgets <global> <production> <experiments>]: Apply the example
# configuration through the configurator, so LiteLLM has the two teams and the built-in clients' keys
# (KEY_OPEN_WEBUI, KEY_SYSTEM_TESTS), then change the budgets given, in order, each applied at once.
# Lowering a team's budget needs its clients' budgets lowered first (rule 10), raising it the reverse.
configure() {
  api POST /apply
  [ "$API_STATUS" = "200" ] && [ "$(jq -c .missing <<<"$output")" = "[]" ] \
    || { echo "Apply: HTTP $API_STATUS $output" >&2; return 1; }
  while [ "$#" -gt 0 ]; do
    if [ "$1" = "budgets" ]; then
      api PUT /budgets "$(jq -nc --arg g "$2" --arg p "$3" --arg e "$4" '{global: $g, production: $p, experiments: $e}')"
      shift 4
    else
      api PATCH "/clients/$1" "$(jq -nc --arg b "$2" '{budget: $b}')"
      shift 2
    fi
    [ "$API_STATUS" = "200" ] && [ "$(jq -c .applied.missing <<<"$output")" = "[]" ] \
      || { echo "configure: HTTP $API_STATUS $output" >&2; return 1; }
  done
}

stack_down() {
  docker compose --project-directory "$REPO" --env-file "$TEST_ENV_FILE" \
    -f "$REPO/docker-compose.yml" -f "$REPO/tests/compose.fakes.yml" -f "$REPO/tests/compose.test.yml" down -v >/dev/null 2>&1 || true
}

upstream_requests() {
  curl -sS "$FAKE_UPSTREAM_URL/_requests"
}

upstream_reset() {
  curl -sS -X DELETE "$FAKE_UPSTREAM_URL/_requests" >/dev/null
}

# upstream_mode <status> [cost] [delay_ms]
upstream_mode() {
  local cost="${2:-null}" delay="${3:-0}"
  curl -sS -X POST "$FAKE_UPSTREAM_URL/_mode" \
    -d "{\"status\":$1,\"cost\":$cost,\"delay_ms\":$delay}" >/dev/null
}

# gw_call <key> <model> [extra_json]
# Sets $output (body), $GW_STATUS (HTTP status) and $GW_COST (x-litellm-response-cost).
gw_call() {
  local key="$1" model="$2" extra="${3:-{\}}" headers
  headers="$(mktemp)"
  local body
  body="$(jq -nc --arg m "$model" --argjson x "$extra" \
    '{model:$m, messages:[{role:"user",content:"Reply with the word ok."}]} + $x')"
  output="$(curl -sS -D "$headers" -o - -w '\n%{http_code}' -X POST "$GATEWAY_URL/v1/chat/completions" \
    -H "Authorization: Bearer $key" -H 'Content-Type: application/json' -d "$body")"
  GW_STATUS="${output##*$'\n'}"
  output="${output%$'\n'*}"
  GW_COST="$(grep -i '^x-litellm-response-cost:' "$headers" | tail -1 | cut -d: -f2- | tr -d ' \r')"
  rm -f "$headers"
  export GW_STATUS GW_COST
}

# host_limits_memory: whether this host's kernel enforces and reports container memory.
# Raspberry Pi OS ships without it (cgroup_disable=memory).
host_limits_memory() {
  [ "$(docker info --format '{{.MemoryLimit}}')" = "true" ]
}

# metric <name> [label_regex]: sum of the matching samples on the gateway's /metrics.
metric() {
  curl -sS "$GATEWAY_URL/metrics/" \
    | grep -E "^$1(\{[^}]*\})? " \
    | grep -E "${2:-.}" \
    | awk '{ s += $NF } END { printf "%.10g\n", s + 0 }'
}

# key_info <key value>: LiteLLM's /key/info for that key, as JSON (master key).
key_info() {
  curl -sS -G -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" \
    --data-urlencode "key=$1" "$GATEWAY_URL/key/info"
}

# team_info <team id>: LiteLLM's /team/info, as JSON (master key).
team_info() {
  curl -sS -G -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" \
    --data-urlencode "team_id=$1" "$GATEWAY_URL/team/info"
}

# fake_tokens <prompt> <completion>: make every upstream answer report these token counts.
fake_tokens() {
  curl -sS -X POST "$FAKE_UPSTREAM_URL/_mode" \
    -d "{\"status\":200,\"prompt_tokens\":$1,\"completion_tokens\":$2}" >/dev/null
}

# key_spend <key value>: the key's recorded spend in USD (0 when none).
key_spend() {
  key_info "$1" | jq '.info.spend // 0'
}

# wait_for_key_spend_above <key value> <amount> [seconds]: wait until LiteLLM's recorded spend
# for the key exceeds the amount. Spend is written in batches (every 10 s by default).
wait_for_key_spend_above() {
  local deadline=$((SECONDS + ${3:-40})) spend
  while [ "$SECONDS" -lt "$deadline" ]; do
    spend="$(key_spend "$1")"
    [ "$(jq -n --argjson a "$spend" --argjson b "$2" '$a > $b')" = "true" ] && return 0
    sleep 2
  done
  echo "spend for the key stayed at $spend (needed more than $2)" >&2
  return 1
}

# openrouter_state <json>: reset the fake OpenRouter's management state to its defaults plus
# these fields (keys, credits, activity, zdr, fail: "keys"|"key"|"credits"|"activity"|"zdr"|"patch").
openrouter_state() {
  curl -sS -X POST "$FAKE_UPSTREAM_URL/_openrouter" -d "$1" >/dev/null
}

# openrouter_requests: the management calls the fake OpenRouter received (method, path, authorised).
openrouter_requests() {
  curl -sS "$FAKE_UPSTREAM_URL/_openrouter/requests"
}
