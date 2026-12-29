#!/usr/bin/env bash
# Starts the DashHub Server image with no screen and checks what a home lab relies on: it comes up healthy,
# prints its setup code, keeps the editor behind HTTPS and a password, and keeps its data across a restart.
# Usage: deploy/docker/smoke.sh [image]   (default dashhub-server:ci)
set -euo pipefail
IMAGE="${1:-dashhub-server:ci}"
NAME="dashhub-smoke-$$"
VOLUME="dashhub-smoke-$$"
PORT=18770
TLS=18771
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; docker volume rm "$VOLUME" >/dev/null 2>&1 || true; }
trap cleanup EXIT
fail() { echo "::error::$*"; docker logs "$NAME" 2>&1 | tail -40; exit 1; }
start() {
  docker run -d --name "$NAME" --network host --health-interval 2s -e DASHHUB_PORT=$PORT -e DASHHUB_TLS_PORT=$TLS -v "$VOLUME:/data" "$IMAGE" >/dev/null
}
wait_healthy() {
  for _ in $(seq 1 60); do
    # /healthz answers as soon as the screens' port opens, the editor's HTTPS port a moment later on a slow runner.
    curl -fs --noproxy '*' "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 \
      && curl -fsk --noproxy '*' -o /dev/null "https://127.0.0.1:$TLS/login" 2>/dev/null && return 0
    sleep 1
  done
  fail "the server never answered /healthz"
}
web() { curl -s --noproxy '*' -o /dev/null -w "%{http_code}" "$@"; }

start
wait_healthy
health() { docker inspect -f '{{.State.Health.Status}}' "$NAME"; }
for _ in $(seq 1 20); do [ "$(health)" = "healthy" ] && break; sleep 1; done
[ "$(health)" = "healthy" ] || fail "the health check of the image fails on a server that answers"
# The banner comes just after the port opens, a moment later on a slow arm64 runner. grep reads the whole log: with -q it
# stops at the banner, docker logs dies writing the lines after it, and pipefail calls that a failure.
banner() { docker logs "$NAME" 2>&1 | grep "DashHub server is running" >/dev/null; }
for _ in $(seq 1 30); do banner && break; sleep 1; done
banner || fail "no start banner"
code=$(docker exec "$NAME" cat /data/server/setup-code.txt) || fail "no setup code file"
[ "$(docker exec "$NAME" id -u)" != "0" ] || fail "the server runs as root"
[ "$(web "http://127.0.0.1:$PORT/edit")" = "302" ] || fail "the editor is served over plain HTTP"
[ "$(web -k "https://127.0.0.1:$TLS/api/admin/hosting")" = "401" ] || fail "the admin API answers without a session"
[ "$(web -k "https://127.0.0.1:$TLS/login")" = "200" ] || fail "no login page"
fingerprint=$(curl -fsk --noproxy '*' "https://127.0.0.1:$TLS/link/ca" | openssl x509 -noout -fingerprint -sha256)
jar=$(mktemp)
[ "$(web -k -c "$jar" -H "Origin: https://127.0.0.1:$TLS" -H 'Content-Type: application/json' \
  -d "{\"code\":\"$code\",\"password\":\"a long smoke password\"}" "https://127.0.0.1:$TLS/api/login")" = "200" ] || fail "setup with the code failed"
[ "$(web -k -b "$jar" "https://127.0.0.1:$TLS/api/admin/hosting")" = "200" ] || fail "the session does not open the admin API"
version=$(tr -d '[:space:]' < "$(dirname "$0")/../../apps/server/VERSION")
curl -fsk --noproxy '*' -b "$jar" "https://127.0.0.1:$TLS/api/admin/updates" | grep "\"current\": \"$version\"" >/dev/null || fail "the Updates tab does not show the server version $version"

started=$(date +%s)
docker stop -t 20 "$NAME" >/dev/null
[ $(( $(date +%s) - started )) -lt 15 ] || fail "the server took too long to stop"
[ "$(docker inspect -f '{{.State.ExitCode}}' "$NAME")" = "0" ] || fail "the server did not stop cleanly"
docker start "$NAME" >/dev/null
wait_healthy
[ "$(web -k -b "$jar" "https://127.0.0.1:$TLS/api/admin/hosting")" = "200" ] || fail "the session was lost after a restart"
[ "$(curl -fsk --noproxy '*' "https://127.0.0.1:$TLS/link/ca" | openssl x509 -noout -fingerprint -sha256)" = "$fingerprint" ] || fail "the certificate changed after a restart"
docker exec "$NAME" test ! -e /data/server/setup-code.txt || fail "the setup code is still on disk after setup"
echo "DashHub Server image: all smoke checks passed."
