#!/usr/bin/env bash
# For testing only. Check that every pinned image exists for linux/arm64 (the Raspberry Pi 5),
# without pulling, so an image change cannot break the Pi. Run it before changing an image tag.
# Run:     tests/check-arm64.sh [compose files and Dockerfiles...]
#          (default: docker-compose.yml, the test fakes and configurator/Dockerfile)
# Secrets: none.
# Cost:    nothing (registry reads; Docker Hub's rate limit applies).
# Exit:    0 every image has linux/arm64, 1 one does not or cannot be read.
set -uo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
[ "$#" -gt 0 ] || set -- "$repo/docker-compose.yml" "$repo/tests/compose.fakes.yml" "$repo/configurator/Dockerfile"

# The images Compose pulls, and the base image (FROM) of the ones we build; those themselves
# (rapidselector-*) are built on the host, so there is nothing to look up.
mapfile -t images < <({ grep -hE '^[[:space:]]+image:' "$@" | awk '{ print $2 }'
                        grep -hE '^FROM[[:space:]]' "$@" | awk '{ print $2 }'; } \
                      | tr -d '"' | grep -v '^rapidselector-' | sort -u)
failed=0
for image in "${images[@]}"; do
  out=""
  for attempt in 1 2 3; do
    # Docker Hub may answer 429 (rate limit); wait and try again.
    if out="$(docker buildx imagetools inspect "$image" 2>&1)"; then break; fi
    [[ "$out" == *"429"* ]] || break
    sleep $((attempt * 10))
  done
  if grep -qE 'Platform:[[:space:]]+linux/arm64' <<<"$out"; then
    echo "ok $image"
  else
    echo "MISSING linux/arm64: $image ($(head -c 200 <<<"$out" | tr '\n' ' '))"
    failed=1
  fi
done
exit "$failed"
