# Shared helpers for rapidselector.sh: settings and secrets.
# Run:     source it, do not run it (rapidselector.sh does, and so do tests/drain-balance.sh and the tests).
# Secrets: RAPIDSELECTOR_SECRETS and RAPIDSELECTOR_OPTIONAL_SECRETS below are the only lists of
#          their names; they come from .env (SECRETS_SOURCE=env) or from the secret
#          "rapidselector" in secrets-service.
# Cost:    nothing.
# Exit:    through die: 2 no settings file or a wrong SECRETS_SOURCE, 3 a missing value,
#          4 secrets-service unreachable or refusing.
# shellcheck shell=bash

# The secrets every installation needs. Nothing starts without them.
RAPIDSELECTOR_SECRETS=(
  POSTGRES_PASSWORD
  LITELLM_MASTER_KEY
  LITELLM_SALT_KEY
  LITELLM_UI_PASSWORD
  RAPIDSELECTOR_OPENROUTER_KEY
  WEBUI_SECRET_KEY
  KEY_OPEN_WEBUI
  KEY_SYSTEM_TESTS
  CONFIGURATOR_PASSWORD
  CONFIGURATOR_SECRET_KEY
)

# Optional secrets: loaded when set, never required to start. Without the management key the
# configurator shows OpenRouter's figures as not set up; the rest of the system works.
RAPIDSELECTOR_OPTIONAL_SECRETS=(
  OPENROUTER_MANAGEMENT_KEY
)

# die <exit_code> <message>
die() {
  echo "rapidselector: $2" >&2
  exit "$1"
}

# require_env <name...>: exit 3 naming the first variable that is unset or empty.
require_env() {
  local name
  for name in "$@"; do
    [ -n "${!name:-}" ] || die 3 "missing value for $name"
  done
}

# load_env_file <file>: export KEY=VALUE lines literally, without shell evaluation.
# A variable already set in the environment wins, as it does for docker compose.
load_env_file() {
  local file="$1" line key value
  [ -f "$file" ] || die 2 "settings file not found: $file (copy .env.example to .env)"
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
    [[ "$line" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    [ -n "${!key+set}" ] && continue
    export "$key=$value"
  done < "$file"
}

# set_config_paths <repo root>: set GATEWAY_CONFIG, this home's config/gateway.yaml.
# RAPIDSELECTOR_GATEWAY_CONFIG overrides it, for the tests only.
set_config_paths() {
  GATEWAY_CONFIG="${RAPIDSELECTOR_GATEWAY_CONFIG:-$1/config/gateway.yaml}"
}

# load_secrets_from_service: fetch the secret "rapidselector" and export each required field.
load_secrets_from_service() {
  require_env SECRETS_SERVICE_URL SECRETS_SERVICE_TOKEN_FILE
  [ -r "$SECRETS_SERVICE_TOKEN_FILE" ] || die 4 "cannot read the secrets-service token file $SECRETS_SERVICE_TOKEN_FILE"
  local token response http_status body name value
  token="$(tr -d '[:space:]' < "$SECRETS_SERVICE_TOKEN_FILE")"
  if ! response="$(curl -sS --max-time 15 -w '\n%{http_code}' \
      -H "Authorization: Bearer $token" "$SECRETS_SERVICE_URL/secrets/rapidselector" 2>/dev/null)"; then
    die 4 "secrets-service unreachable at $SECRETS_SERVICE_URL"
  fi
  http_status="${response##*$'\n'}"
  body="${response%$'\n'*}"
  [ "$http_status" = "200" ] || die 4 "secrets-service returned HTTP $http_status for the secret rapidselector"
  jq -e '.blob | type == "object"' <<<"$body" >/dev/null 2>&1 \
    || die 4 "secrets-service returned no fields for the secret rapidselector"
  for name in "${RAPIDSELECTOR_SECRETS[@]}"; do
    value="$(jq -r --arg k "$name" '.blob[$k] // empty' <<<"$body")"
    [ -n "$value" ] || die 3 "the secret rapidselector has no field $name"
    export "$name=$value"
  done
  # Optional secrets for every command: the configurator holds the (read-only) management key.
  for name in "${RAPIDSELECTOR_OPTIONAL_SECRETS[@]}"; do
    value="$(jq -r --arg k "$name" '.blob[$k] // empty' <<<"$body")"
    export "$name=$value"
  done
}

# load_settings_and_secrets: read the settings file, then the secrets from the configured source,
# the optional ones included.
load_settings_and_secrets() {
  load_env_file "${RAPIDSELECTOR_ENV_FILE:-$RAPIDSELECTOR_ROOT/.env}"
  case "${SECRETS_SOURCE:-env}" in
    env) require_env "${RAPIDSELECTOR_SECRETS[@]}" ;;
    secrets-service) load_secrets_from_service ;;
    *) die 2 "SECRETS_SOURCE must be env or secrets-service" ;;
  esac
}
