#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

project="formetry-release-test-$$"
scratch=$(mktemp -d)
compose=(docker compose --project-name "$project" --env-file "$scratch/.env" -f compose.yaml -f compose.production.yaml)
cleanup() {
  "${compose[@]}" down -v >/dev/null 2>&1 || true
  rm -f "$scratch/.env"
  rmdir "$scratch"
}
trap cleanup EXIT

: "${FORMETRY_IMAGE:=formetry-local:app}"
export FORMETRY_IMAGE
unset DATABASE_URL DB_PASSWORD SECRET_KEY SITE_URL SITE_INDEXABLE TRUSTED_HOSTS COOKIE_SECURE PROXY_HTTPS FORMETRY_PORT
umask 077
{
  printf 'DB_PASSWORD=%s\n' "$(openssl rand -hex 24)"
  printf 'SECRET_KEY=%s\n' "$(openssl rand -hex 32)"
  printf 'FORMETRY_PORT=0\n'
} > "$scratch/.env"

"${compose[@]}" up -d --wait db
"${compose[@]}" run --rm --no-deps -T migrate sh -ec '
  pytest -q -p no:cacheprovider
  FORMETRY_TEST_DATABASE_URL="$DATABASE_URL" pytest -q -p no:cacheprovider
'
"${compose[@]}" up -d --no-build --wait --wait-timeout 90
"${compose[@]}" exec -T web flask --app formetry db check
"${compose[@]}" exec -T web flask --app formetry audit-links

address=$("${compose[@]}" port web 8000)
curl -fsS --noproxy '*' "http://$address/healthz" | grep -q '"status":"ok"'
curl -fsS --noproxy '*' "http://$address/" | grep -F 'Measure.<br>Transform.<br>Thrive.' >/dev/null
test "$(curl -sS --noproxy '*' -o /dev/null -w '%{http_code}' "http://$address/admin/articles/1/preview/")" = 302
echo "Release smoke checks passed"
