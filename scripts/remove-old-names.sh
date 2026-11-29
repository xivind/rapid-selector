#!/usr/bin/env bash
# One-off: delete the keys, teams and user that setup-keys.sh no longer creates, from before the
# names changed: the keys aliased chat, node-red, smoke-test and scripts, the teams permanent and
# experiments, and the user scripts. Run it during the switch to the new names, before
# setup-keys.sh (docs/superpowers/specs/2026-11-29-names-and-keys-design.md), and remove it after.
# It lists what exists, then asks for "yes" on stdin; anything else deletes nothing. Safe to run
# again: a name already gone is skipped, and with nothing left it says so and does not ask.
# Run:     ./rapidselector.sh run-script scripts/remove-old-names.sh
# Secrets: LITELLM_MASTER_KEY.
# Cost:    nothing (no model call).
# Exit:    0 done or nothing to delete, 1 the gateway refused or could not be read, or the answer was
#          not yes (nothing deleted), 3 a missing value.
#
# The old names cannot match a new one: keys are found by their exact alias (the old node-red is not
# key-node-red), teams and the user by their exact id (the old experiments is not team-experiments).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=SCRIPTDIR/lib.sh
. "$ROOT/scripts/lib.sh"

require_env LITELLM_MASTER_KEY RAPIDSELECTOR_LAN_ADDRESS GATEWAY_PORT

OLD_KEY_ALIASES=(chat node-red smoke-test scripts)
OLD_TEAMS=(permanent experiments)
OLD_USER=scripts

# exists <path>: whether the gateway answers 200 (it answers 404 for a name that is gone).
# Anything else is an error, so a gateway that cannot be read is never taken for "already gone".
exists() {
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' -G -H @<(printf 'Authorization: Bearer %s\n' "$LITELLM_MASTER_KEY") \
    "http://${RAPIDSELECTOR_LAN_ADDRESS}:${GATEWAY_PORT}$1" --data-urlencode "$2")" || die 1 "cannot read $1 from the gateway"
  case "$code" in
    200) return 0 ;;
    404) return 1 ;;
    *) die 1 "GET $1 returned HTTP $code" ;;
  esac
}

# /key/list pages its answer: 10 keys by default, 100 at most (v1.106.6, docs/provider-facts.md).
PAGE_SIZE=100

keys=() teams=() users=()
for alias in "${OLD_KEY_ALIASES[@]}"; do
  # key_alias on /key/list matches exactly.
  list="$(api GET "/key/list?return_full_object=true&size=$PAGE_SIZE&key_alias=$alias")" || die 1 "cannot list keys from the gateway"
  count="$(jq -e --arg a "$alias" '[.keys[] | select(.key_alias == $a)] | length' <<<"$list")" || die 1 "the gateway's key list for $alias has no keys field"
  [ "$count" -gt 0 ] && keys+=("$alias")
done
for team in "${OLD_TEAMS[@]}"; do
  if exists /team/info "team_id=$team"; then teams+=("$team"); fi
done
if exists /user/info "user_id=$OLD_USER"; then users+=("$OLD_USER"); fi

# Deleting a team or a user also deletes every key in it (docs/provider-facts.md), so refuse when
# one holds a key other than the old aliases: it would go without being listed here.
check_holds_only_old_keys() { # <what> <list query>
  local list stray
  list="$(api GET "/key/list?return_full_object=true&size=$PAGE_SIZE&$2")" || die 1 "cannot list keys from the gateway"
  # A key on a later page would go unseen, so refuse unless this page holds every key.
  jq -e '(.total_count // 0) <= (.keys | length)' <<<"$list" >/dev/null \
    || die 1 "$1 holds more keys than one page of $PAGE_SIZE, so they cannot all be checked. Nothing deleted; move or delete the keys that are not old ones in LiteLLM's admin UI first"
  stray="$(jq -er --argjson old "$(printf '%s\n' "${OLD_KEY_ALIASES[@]}" | jq -Rsc 'split("\n") | map(select(. != ""))')" \
    '[.keys[] | select(.key_alias as $a | $old | index($a) | not) | (.key_alias // "(no alias)")] | join(", ")' <<<"$list")" || die 1 "the gateway's key list for $1 has no keys field"
  [ -z "$stray" ] || die 1 "$1 holds a key that is not one of the old ones: $stray. Deleting it would delete that key too. Nothing deleted; move or delete it in LiteLLM's admin UI first"
}
for team in "${teams[@]}"; do check_holds_only_old_keys "team $team" "team_id=$team"; done
for user in "${users[@]}"; do check_holds_only_old_keys "user $user" "user_id=$user"; done

if [ $((${#keys[@]} + ${#teams[@]} + ${#users[@]})) -eq 0 ]; then
  echo "The old keys, teams and user are already gone: nothing to delete."
  exit 0
fi

for alias in "${keys[@]}"; do echo "key aliased $alias"; done
for team in "${teams[@]}"; do echo "team $team"; done
for user in "${users[@]}"; do echo "user $user"; done
echo "Type yes to delete these:"
read -r answer || answer=""
[ "$answer" = "yes" ] || die 1 "answer was not yes: nothing deleted"

# Keys first, by alias: deleting a team or the user deletes its keys too, and this way each key goes by what was listed.
if [ "${#keys[@]}" -gt 0 ]; then
  api POST /key/delete "$(printf '%s\n' "${keys[@]}" | jq -Rsc '{key_aliases: split("\n") | map(select(. != ""))}')" >/dev/null \
    || die 1 "could not delete the keys"
fi
if [ "${#teams[@]}" -gt 0 ]; then
  api POST /team/delete "$(printf '%s\n' "${teams[@]}" | jq -Rsc '{team_ids: split("\n") | map(select(. != ""))}')" >/dev/null \
    || die 1 "could not delete the teams"
fi
if [ "${#users[@]}" -gt 0 ]; then
  api POST /user/delete "$(printf '%s\n' "${users[@]}" | jq -Rsc '{user_ids: split("\n") | map(select(. != ""))}')" >/dev/null \
    || die 1 "could not delete the user"
fi
echo "Deleted."
