#!/usr/bin/env bats
# Level 1: scripts/remove-old-names.sh, the one-off script that deletes the old key, team and user names.

load helpers

setup_file() {
  stack_up
  for t in permanent experiments; do
    post /team/new "$(jq -nc --arg t "$t" '{team_id:$t, team_alias:$t}')"
  done
  # chat has no team and no user, so only the delete by alias can remove it.
  post /key/generate '{"key_alias":"chat"}'
  post /key/generate '{"key_alias":"smoke-test","team_id":"experiments"}'
  post /key/generate '{"key_alias":"node-red","team_id":"permanent"}'
  post /user/new '{"user_id":"scripts","user_alias":"scripts","auto_create_key":false}'
  post /key/generate '{"key_alias":"scripts","user_id":"scripts"}'
  # Made by hand in an old team: deleting the team would delete it too.
  post /key/generate '{"key_alias":"hand-made","team_id":"experiments"}'
  run_setup_keys > "$ARTIFACTS/setup-keys-old-names.txt"
}

teardown_file() {
  stack_down
}

# post <path> <json>: master-key POST to the gateway; fails if it is refused.
post() {
  curl -sSf -X POST "$GATEWAY_URL$1" -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" \
    -H 'Content-Type: application/json' -d "$2" >/dev/null
}

# old_names_left: how many of the four old key aliases, two old teams and the old user still exist.
old_names_left() {
  local master n=0 a t
  master="$(test_env LITELLM_MASTER_KEY)"
  for a in chat node-red smoke-test scripts; do
    n=$((n + $(curl -sS -G -H "Authorization: Bearer $master" --data-urlencode "key_alias=$a" --data-urlencode return_full_object=true \
      "$GATEWAY_URL/key/list" | jq --arg a "$a" '[.keys[] | select(.key_alias == $a)] | length')))
  done
  for t in permanent experiments; do
    curl -sSf -G -H "Authorization: Bearer $master" --data-urlencode "team_id=$t" "$GATEWAY_URL/team/info" >/dev/null 2>&1 && n=$((n + 1))
  done
  curl -sSf -G -H "Authorization: Bearer $master" --data-urlencode "user_id=scripts" "$GATEWAY_URL/user/info" >/dev/null 2>&1 && n=$((n + 1))
  echo "$n"
}

# run_remove <answer>: run the script with the answer on stdin.
run_remove() {
  run bash -c "echo $1 | RAPIDSELECTOR_ENV_FILE='$TEST_ENV_FILE' '$REPO/rapidselector.sh' run-script scripts/remove-old-names.sh"
}

@test "a key with another alias in an old team makes it refuse and delete nothing" {
  run_remove yes
  echo "$output"
  [ "$status" -eq 1 ]
  [[ "$output" == *"hand-made"* && "$output" == *"experiments"* ]]
  [ "$(old_names_left)" = "7" ]
  [ "$(curl -sS -G -H "Authorization: Bearer $(test_env LITELLM_MASTER_KEY)" --data-urlencode key_alias=hand-made \
    --data-urlencode return_full_object=true "$GATEWAY_URL/key/list" | jq '.keys | length')" = "1" ]
  # The owner removes it, as the message says.
  post /key/delete '{"key_aliases":["hand-made"]}'
}

@test "an old team with more keys than one page makes it refuse and delete nothing" {
  # With smoke-test, the team holds 101 keys: one more than a page of 100.
  for i in $(seq 1 100); do
    post /key/generate "$(jq -nc --arg a "bulk-$i" '{key_alias:$a, team_id:"experiments"}')"
  done
  run_remove yes
  echo "$output"
  [ "$status" -eq 1 ]
  [[ "$output" == *"more keys than one page"* && "$output" == *"experiments"* ]]
  [ "$(old_names_left)" = "7" ]
  post /key/delete "$(seq 1 100 | jq -Rsc '{key_aliases: (split("\n") | map(select(. != "") | "bulk-" + .))}')"
}

@test "anything but yes deletes nothing" {
  run_remove no
  echo "$output"
  [ "$status" -eq 1 ]
  [ "$(old_names_left)" = "7" ]
}

@test "yes deletes exactly the old names" {
  run_remove yes
  echo "$output"
  [ "$status" -eq 0 ]
  [ "$(old_names_left)" = "0" ]
  for t in team-production team-experiments; do
    [ "$(team_info "$t" | jq -r '.team_info.team_id')" = "$t" ]
  done
  for k in KEY_OPEN_WEBUI KEY_NODE_RED KEY_THINKRAIL KEY_SYSTEM_TESTS KEY_SYSTEM_SCRIPTS; do
    [ "$(key_info "$(test_env "$k")" | jq -r '.info.key_alias')" != "null" ]
    [[ "$output" != *"$(test_env "$k")"* ]]
  done
}

@test "a second run finds nothing and succeeds" {
  run_remove yes
  echo "$output"
  [ "$status" -eq 0 ]
  [[ "$output" == *"nothing to delete"* ]]
  [ "$(old_names_left)" = "0" ]
}
