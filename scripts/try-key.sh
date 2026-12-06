#!/usr/bin/env bash
# One tiny call per name with a client's key, which you paste and which never shows:
# prints each name's HTTP status and the cost the gateway recorded.
# Run:     ./rapidselector.sh run-script scripts/try-key.sh <name> [name...]
#          (rapidselector.sh gives it RAPIDSELECTOR_LAN_ADDRESS and GATEWAY_PORT)
# Cost:    a fraction of a cent for each name answered 200; a refused name costs nothing.
# Exit:    0 the calls were made (read the lines), 2 no name or no key.
set -euo pipefail

[ "$#" -ge 1 ] || { echo "usage: try-key.sh <name> [name...]" >&2; exit 2; }
printf 'Paste the key, then press Enter (nothing shows): ' >&2
IFS= read -rs key || true
echo >&2
[ -n "$key" ] || { echo "no key given" >&2; exit 2; }

url="http://${RAPIDSELECTOR_LAN_ADDRESS}:${GATEWAY_PORT:-4000}/v1/chat/completions"
for name in "$@"; do
  body="$(jq -nc --arg m "$name" '{model: $m, max_tokens: 16, messages: [{role: "user", content: "hi"}]}')"
  # The header goes on stdin, so the key is never on a command line.
  result="$(printf 'Authorization: Bearer %s\n' "$key" \
    | curl -s -H @- -H 'Content-Type: application/json' -o /dev/null \
        -w '%{http_code} %header{x-litellm-response-cost}' -d "$body" "$url" || true)"
  cost="${result#* }"
  printf '%s: HTTP %s, cost %s\n' "$name" "${result%% *}" "${cost:-none}"
done | sed -E 's/sk-[A-Za-z0-9_-]+/sk-REDACTED/g'
