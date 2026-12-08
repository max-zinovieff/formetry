#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/.."

image=${1:-}
if [[ $# != 1 || ! "$image" =~ ^ghcr\.io/max-zinovieff/formetry@sha256:[0-9a-f]{64}$ ]]; then
  echo "Usage: $0 ghcr.io/max-zinovieff/formetry@sha256:<64 hex digits>" >&2
  exit 2
fi
if [[ ! -f .env ]]; then
  echo "Create the production .env before deploying." >&2
  exit 2
fi
export FORMETRY_IMAGE="$image"
compose=(docker compose --env-file .env -f compose.yaml -f compose.production.yaml)
mkdir -p backups
exec 9>backups/deploy.lock
flock -n 9 || { echo "A deployment is already running." >&2; exit 1; }

backup=
paused=0
migration_started=0
new_web_attempted=0
on_failure() {
  status=$?
  if (( paused && ! migration_started )); then
    "${compose[@]}" start web >&2 || true
  elif (( migration_started )); then
    if (( new_web_attempted )); then
      "${compose[@]}" stop web >&2 || true
    fi
    printf 'Release failed after the migration step began. Check the schema before restarting the old image. Backup: %s\n' "$backup" >&2
  fi
  exit "$status"
}
trap on_failure ERR

"${compose[@]}" pull web migrate
"${compose[@]}" up -d --wait db

running_web=$("${compose[@]}" ps -q web)
if [[ -n "$running_web" ]]; then
  previous=$(docker inspect -f '{{.Config.Image}}' "$running_web")
  backup=$(mktemp -d "backups/release-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
  printf '%s\n' "$previous" > "$backup/previous-image"
  paused=1
  "${compose[@]}" stop web
  "${compose[@]}" exec -T db pg_dump -U formetry -d formetry -Fc > "$backup/database.dump"
  "${compose[@]}" run --rm --no-deps -T --entrypoint tar web -C /data/media -cf - . > "$backup/media.tar"
  "${compose[@]}" exec -T db pg_restore --list < "$backup/database.dump" >/dev/null
  tar -tf "$backup/media.tar" >/dev/null
  printf 'Saved database and media backup in %s\n' "$backup"
elif [[ $("${compose[@]}" exec -T db psql -U formetry -d formetry -Atc "SELECT to_regclass('public.alembic_version') IS NOT NULL") == t ]]; then
  echo "The database already contains Formetry data and web is stopped. Start the previous release or make an offline backup before retrying." >&2
  exit 1
fi

migration_started=1
"${compose[@]}" run --rm --no-deps -T migrate
new_web_attempted=1
"${compose[@]}" up -d --no-build --no-deps --wait --wait-timeout 90 web
"${compose[@]}" exec -T web flask --app formetry db check
"${compose[@]}" exec -T web flask --app formetry audit-links
printf '%s\n' "$image" > backups/deployed-image.tmp
mv backups/deployed-image.tmp backups/deployed-image
printf 'Deployed %s\n' "$image"
