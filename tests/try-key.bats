#!/usr/bin/env bats
# Level 1: scripts/try-key.sh, tested without the network. A stand-in curl plays the gateway:
# it records its arguments and what it read on stdin, answers 200 with a cost for
# vmodel-simple-agent and 401 without one for anything else.

load helpers

setup() {
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  cat > "$BATS_TEST_TMPDIR/bin/curl" <<'STUB'
#!/usr/bin/env bash
{ echo "ARGS=$*"; echo "STDIN=$(cat)"; } >> "$CURL_LOG"
case "$*" in
  *'"model":"vmodel-simple-agent"'*) printf '200 0.0000123' ;;
  *) printf '401 ' ;;
esac
STUB
  chmod +x "$BATS_TEST_TMPDIR/bin/curl"
  export PATH="$BATS_TEST_TMPDIR/bin:$PATH"
  export CURL_LOG="$BATS_TEST_TMPDIR/curl-log"
  export RAPIDSELECTOR_LAN_ADDRESS=192.0.2.10 GATEWAY_PORT=4000
}

@test "one line per name: the HTTP status and the recorded cost" {
  run bash -c 'echo sk-secret-test-key | "$REPO/scripts/try-key.sh" vmodel-simple-agent vmodel-coding 2>/dev/null'
  echo "$output"
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "vmodel-simple-agent: HTTP 200, cost 0.0000123" ]
  [ "${lines[1]}" = "vmodel-coding: HTTP 401, cost none" ]
  grep -q "http://192.0.2.10:4000/v1/chat/completions" "$CURL_LOG"
}

@test "the key goes to curl on stdin, never as an argument, and is never printed" {
  run bash -c 'echo sk-secret-test-key | "$REPO/scripts/try-key.sh" vmodel-simple-agent 2>&1'
  [ "$status" -eq 0 ]
  [[ "$output" != *sk-secret-test-key* ]]
  grep -q "^STDIN=Authorization: Bearer sk-secret-test-key$" "$CURL_LOG"
  ! grep "^ARGS=" "$CURL_LOG" | grep -q sk-secret-test-key
}

@test "without a name or without a key it exits 2 and calls nothing" {
  run bash -c 'echo sk-secret-test-key | "$REPO/scripts/try-key.sh"'
  [ "$status" -eq 2 ]
  run bash -c 'echo | "$REPO/scripts/try-key.sh" vmodel-simple-agent'
  [ "$status" -eq 2 ]
  [ ! -e "$CURL_LOG" ]
}

@test "run without rapidselector.sh it says how to run it, exits 2 and asks for no key" {
  run bash -c 'unset RAPIDSELECTOR_LAN_ADDRESS; echo sk-secret-test-key | "$REPO/scripts/try-key.sh" vmodel-simple-agent'
  echo "$output"
  [ "$status" -eq 2 ]
  [[ "$output" == *"./rapidselector.sh run-script scripts/try-key.sh"* ]]
  [[ "$output" != *"unbound variable"* ]]
  [[ "$output" != *"Paste the key"* ]]
  [ ! -e "$CURL_LOG" ]
}
