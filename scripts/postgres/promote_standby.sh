#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "$(id -u)" == "0" ]]; then
  exec gosu postgres bash "$0" "$@"
fi

: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${PGDATA:=/var/lib/postgresql/data}"

in_recovery="$(psql --no-psqlrc --tuples-only --no-align \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --command='SELECT pg_is_in_recovery();' | tr -d '[:space:]')"
if [[ "$in_recovery" != "t" ]]; then
  echo "This server is already primary; promotion was not run." >&2
  exit 1
fi

# The physical backup copied the former primary's sync-standby setting.
# Remove it before promotion so writes can resume until the old primary rejoins.
if [[ -f "$PGDATA/postgresql.auto.conf" ]]; then
  sed -i '/^[[:space:]]*synchronous_standby_names[[:space:]]*=/d' \
    "$PGDATA/postgresql.auto.conf"
fi

psql --no-psqlrc --set=ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --command='SELECT pg_reload_conf();' >/dev/null

promoted="$(psql --no-psqlrc --tuples-only --no-align \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --command='SELECT pg_promote(wait => true, wait_seconds => 60);' \
  | tr -d '[:space:]')"
if [[ "$promoted" != "t" ]]; then
  echo "PostgreSQL did not confirm standby promotion." >&2
  exit 1
fi

touch "$PGDATA/.promoted"
