#!/usr/bin/env bash
# Load settings and secrets, then run docker compose.
#   ./rapidselector.sh up | down | logs -f | ps | <any docker compose command>
#   (up always runs detached)
#   ./rapidselector.sh update   (pull new images, build the configurator, then recreate what changed)
#   ./rapidselector.sh run-script scripts/try-key.sh <name>   (run one of our scripts with the secrets)
#   ./rapidselector.sh restart gateway   (picks up the config/gateway.yaml the configurator wrote;
#                                         it checked the rules before writing)
# Settings come from .env (or $RAPIDSELECTOR_ENV_FILE). Secrets come from .env or,
# with SECRETS_SOURCE=secrets-service, from the secret "rapidselector" in secrets-service.
# Every command but run-script needs config/gateway.yaml (config/README.md), and refuses with
# exit 2 without it.
set -euo pipefail

RAPIDSELECTOR_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export RAPIDSELECTOR_ROOT
# shellcheck source=SCRIPTDIR/scripts/lib.sh
. "$RAPIDSELECTOR_ROOT/scripts/lib.sh"

load_settings_and_secrets

# For the configurator: it runs as this user, so config/gateway.yaml stays the owner's, and shows
# the commit it was built from.
RAPIDSELECTOR_UID="$(id -u)"
RAPIDSELECTOR_GID="$(id -g)"
RAPIDSELECTOR_COMMIT="$(git -C "$RAPIDSELECTOR_ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
export RAPIDSELECTOR_UID RAPIDSELECTOR_GID RAPIDSELECTOR_COMMIT

if [ "${1:-}" = "run-script" ]; then
  shift
  [ "$#" -ge 1 ] || die 2 "usage: rapidselector.sh run-script <script> [args...]"
  exec "$@"
fi

# A missing bind mount source would make Docker create a directory named gateway.yaml.
set_config_paths "$RAPIDSELECTOR_ROOT"
[ -f "$GATEWAY_CONFIG" ] \
  || die 2 "$GATEWAY_CONFIG not found: copy config/gateway.example.yaml to config/gateway.yaml and edit it (see config/README.md)"

if [ "${1:-}" = "up" ]; then
  shift
  [ "${1:-}" != "-d" ] || shift
  exec docker compose up -d "$@"
fi

if [ "${1:-}" = "update" ]; then
  shift
  # The configurator is built here from the clone, not pulled: --build rebuilds it after a git pull.
  docker compose "$@" pull --ignore-buildable
  exec docker compose "$@" up -d --build
fi

exec docker compose "$@"
