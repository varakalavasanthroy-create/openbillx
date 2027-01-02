#!/usr/bin/env bash
# Local certificate authority, synthetic secrets and an isolated Compose project.
set -euo pipefail
umask 077
tmp=$(mktemp -d)
project="obxtls-$(openssl rand -hex 6)"
unset POSTGRES_PASSWORD GROVE_DB_PASSWORD MFA_ENCRYPTION_KEY SITE_HOST PUBLIC_WEB_URL METRICS_BEARER_TOKEN SANDBOX_WEBHOOK_SECRET CLAMAV_SOCKET
cat >"$tmp/settings" <<CONFIG
POSTGRES_PASSWORD=$(openssl rand -hex 32)
GROVE_DB_PASSWORD=$(openssl rand -hex 32)
MFA_ENCRYPTION_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
SITE_HOST=shop.example.org
PUBLIC_WEB_URL=https://shop.example.org
CONFIG
sed '/admin off/a\    local_certs' infra/Caddyfile > "$tmp/Caddyfile"
cat >"$tmp/test.yaml" <<CONFIG
services:
  caddy:
    ports: !override ["127.0.0.1:8443:443"]
    volumes:
      - $tmp/Caddyfile:/etc/caddy/Caddyfile:ro
CONFIG
stack() {
  docker compose --env-file "$tmp/settings" -p "$project" -f compose.yaml \
    -f compose.production.yaml -f compose.tls.yaml -f "$tmp/test.yaml" "$@"
}
cleanup() {
  stack down -v --remove-orphans
  rm -rf -- "$tmp"
}
trap cleanup EXIT
stack config --quiet
stack up -d --build --wait --wait-timeout 420
stack exec -T api python - <<'PY'
import os, urllib.request
assert os.environ['TRUSTED_PROXY_CIDRS'] == '172.30.247.2/32'
assert os.environ['COOKIE_SECURE'] == 'true'
assert os.environ['APP_ENV'] == 'production'
with urllib.request.urlopen('http://localhost:8004/health/ready', timeout=10) as reply:
    assert reply.status == 200
PY
for attempt in {1..30}; do
  if stack cp caddy:/data/caddy/pki/authorities/local/root.crt "$tmp/root.crt" 2>/dev/null; then break; fi
  sleep 1
done
fetch() {
  curl -sS --max-time 15 --noproxy '*' --cacert "$tmp/root.crt" \
    --connect-to shop.example.org:443:127.0.0.1:8443 "https://shop.example.org$1" \
    -D "$tmp/headers" -o /dev/null -w '%{http_code}'
}
test "$(fetch /)" = 200
grep -Eiq "^content-security-policy: .*script-src .*'nonce-" "$tmp/headers"
grep -Eiq '^strict-transport-security: max-age=31536000; includeSubDomains' "$tmp/headers"
test "$(fetch /api/v1/me)" = 401
grep -Eiq '^strict-transport-security: max-age=31536000; includeSubDomains' "$tmp/headers"
echo "Production overlays passed with an isolated local CA, secure cookies and a private gateway."
