#!/usr/bin/env bash
# Exercise the shipped client code against one disposable loopback API.
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
tmp=$(mktemp -d)
cleanup() {
  if [[ -n "${server:-}" ]]; then
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
  fi
  rm -rf -- "$tmp"
}
trap cleanup EXIT
export PYTHONPATH="$PWD/services/api" DOCUMENT_DIR="$tmp/files"
export DATABASE_URL="sqlite:///$tmp/check.db" FIXTURE="$tmp/account"
export FLUTTER_SUPPRESS_ANALYTICS=true NO_PROXY=localhost,127.0.0.1
unset TEST_DATABASE_URL
.venv/bin/alembic upgrade head
.venv/bin/uvicorn grove.main:app --host 127.0.0.1 --port 0 --no-access-log >"$tmp/service.log" 2>&1 &
server=$!
for attempt in {1..90}; do
  kill -0 "$server" || { echo 'Local API exited during startup' >&2; exit 1; }
  LOCAL_API=$(sed -nE 's/.*Uvicorn running on (http:\/\/127\.0\.0\.1:[0-9]+).*/\1/p' "$tmp/service.log")
  if [[ -n "$LOCAL_API" ]] && curl --silent --fail --max-time 3 "$LOCAL_API/health/ready" >/dev/null; then break; fi
  sleep 1
done
[[ "$LOCAL_API" =~ ^http://127\.0\.0\.1:[0-9]+$ ]]
export LOCAL_API
node --experimental-transform-types tests/connected/web.mjs seed
# Use the core's existing test dependencies in a copy. The application
# lockfiles, generated data, and local outbox stay untouched.
cp packages/mobile-core/pubspec.yaml "$tmp/"
cp -R packages/mobile-core/lib "$tmp/"
mkdir "$tmp/test"
cp tests/connected/clients_test.dart "$tmp/test/"
for role in merchant consumer; do
  cp "apps/mobile-$role/lib/main.dart" "$tmp/test/$role.dart"
done
(
  cd "$tmp"
  flutter pub get "$@"
  flutter test --no-pub --reporter expanded --dart-define="API_URL=$LOCAL_API" test/clients_test.dart
)
node --experimental-transform-types tests/connected/web.mjs verify
