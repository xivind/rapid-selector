#!/usr/bin/env bats
# Level 1, without the network: check-arm64.sh with a stand-in docker, checks of the files
# themselves, and the test settings helpers.bash writes. The live arm64 check is run by hand (README, "For developers"), because Docker
# Hub's rate limit must not break the regression suite.

load helpers

setup() {
  # A stand-in docker: arm64 for every image except those containing "amd64-only".
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  cat > "$BATS_TEST_TMPDIR/bin/docker" <<'STUB'
#!/usr/bin/env bash
image="${@: -1}"
echo "Name: $image"
echo "  Platform:    linux/amd64"
[[ "$image" == *amd64-only* ]] || echo "  Platform:    linux/arm64/v8"
STUB
  chmod +x "$BATS_TEST_TMPDIR/bin/docker"
  export PATH="$BATS_TEST_TMPDIR/bin:$PATH"
}

@test "check-arm64 passes for the pinned images" {
  run "$REPO/tests/check-arm64.sh"
  echo "$output"
  [ "$status" -eq 0 ]
  # The pinned images, read from the compose files and the configurator's base image, so an
  # upgrade changes only those files. The configurator's own image is built here.
  mapfile -t images < <({ sed -nE 's/^[[:space:]]+image:[[:space:]]*"?([^"[:space:]]+)"?.*/\1/p' \
    "$REPO/docker-compose.yml" "$REPO/tests/compose.fakes.yml"
    sed -nE 's/^FROM[[:space:]]+([^[:space:]]+).*/\1/p' "$REPO/configurator/Dockerfile"; } \
    | grep -v '^rapidselector-' | sort -u)
  [ "${#images[@]}" -ge 5 ]
  for image in "${images[@]}"; do
    grep -qx "ok $image" <<<"$output" || { echo "no line for $image"; false; }
  done
  [ "$(grep -c '^ok ' <<<"$output")" = "${#images[@]}" ]
}

@test "config/: a home's own files are ignored by git, its README and examples are not" {
  # config/README.md: config/ is what is yours, ignored by git. Listing file names missed the procedure's
  # copy, config/gateway.before-configurator.yaml; in a public repo the next new file must not be missed.
  cd "$REPO"
  for f in gateway.yaml home.env notes.md model-findings.md gateway.before-configurator.yaml anything-new.txt; do
    git check-ignore -q --no-index "config/$f" || { echo "not ignored: config/$f"; false; }
  done
  for f in README.md gateway.example.yaml notes.example.md model-findings.example.md; do
    if git check-ignore -q --no-index "config/$f"; then echo "ignored: config/$f"; false; fi
  done
}

@test "the configurator's image makes its files readable whatever modes the checkout has" {
  # A git pull under umask 077 wrote files only their owner could read; the image kept those modes, and the
  # container, run as the host user's UID with another group, could not import them.
  run awk '/^COPY/ { copy = NR } /chmod -R a\+rX \/app/ { readable = NR } END { exit !(readable > copy) }' \
    "$REPO/configurator/Dockerfile"
  [ "$status" -eq 0 ]
}

@test "check-arm64 fails for an image without arm64" {
  printf 'services:\n  x:\n    image: example/amd64-only:1.0\n' > "$BATS_TEST_TMPDIR/compose.yml"
  run "$REPO/tests/check-arm64.sh" "$BATS_TEST_TMPDIR/compose.yml"
  [ "$status" -eq 1 ]
  grep -q "MISSING linux/arm64: example/amd64-only:1.0" <<<"$output"
}

@test "the config owns store_prompts_in_spend_logs, set to false" {
  # Declared in the file, the setting is the file's: LiteLLM v1.106.6 ignores the admin UI's
  # "Store Prompts in Spend Logs" switch (owned_by_config), so no click stores chat contents.
  run sed -n '/^general_settings:/,/^[^ #]/p' "$RAPIDSELECTOR_GATEWAY_CONFIG"
  grep -qx '  store_prompts_in_spend_logs: false' <<<"$output"
}

@test "test settings gain the secret names added since they were written" {
  TEST_ENV_FILE="$BATS_TEST_TMPDIR/test.env"
  printf '%s\n' "RAPIDSELECTOR_LAN_ADDRESS=127.0.0.1" "KEY_OPEN_WEBUI=sk-test-old" > "$TEST_ENV_FILE"
  ensure_test_env
  grep -qx "KEY_OPEN_WEBUI=sk-test-old" "$TEST_ENV_FILE"
  for name in "${RAPIDSELECTOR_SECRETS[@]}" "${RAPIDSELECTOR_OPTIONAL_SECRETS[@]}"; do
    [ "$(grep -c "^$name=." "$TEST_ENV_FILE")" = "1" ] || { echo "not once: $name"; false; }
  done
}
