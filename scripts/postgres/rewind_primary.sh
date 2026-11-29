#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "$(id -u)" == "0" ]]; then
  exec gosu postgres bash "$0" "$@"
fi

: "${PGDATA:=/var/lib/postgresql/data}"
: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${REPLICATION_USER:?REPLICATION_USER is required}"
: "${REPLICATION_PASSWORD:?REPLICATION_PASSWORD is required}"
: "${SOURCE_HOST:?SOURCE_HOST is required}"
: "${SOURCE_PORT:=5432}"
: "${STANDBY_NAME:?STANDBY_NAME is required}"

if [[ -e "$PGDATA/postmaster.pid" ]]; then
  echo "The old primary must be stopped before pg_rewind." >&2
  exit 1
fi
if [[ ! -s "$PGDATA/PG_VERSION" ]]; then
  echo "The old primary data directory is missing or uninitialized." >&2
  exit 1
fi

escape_pgpass() {
  printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/:/\\:/g'
}

admin_password="$(escape_pgpass "$POSTGRES_PASSWORD")"
replication_password="$(escape_pgpass "$REPLICATION_PASSWORD")"
umask 077
{
  printf '%s:%s:%s:%s:%s\n' "$SOURCE_HOST" "$SOURCE_PORT" \
    "$POSTGRES_DB" "$POSTGRES_USER" "$admin_password"
  printf '%s:%s:replication:%s:%s\n' "$SOURCE_HOST" "$SOURCE_PORT" \
    "$REPLICATION_USER" "$replication_password"
} > "$PGDATA/.pgpass"
chmod 0600 "$PGDATA/.pgpass"

pg_rewind \
  --target-pgdata="$PGDATA" \
  --source-server="host=$SOURCE_HOST port=$SOURCE_PORT user=$POSTGRES_USER dbname=$POSTGRES_DB passfile=$PGDATA/.pgpass" \
  --progress

touch "$PGDATA/standby.signal"
rm -f "$PGDATA/.promoted"
sed -i '/^primary_conninfo = /d; /^recovery_target_timeline = /d' \
  "$PGDATA/postgresql.auto.conf"
cat >> "$PGDATA/postgresql.auto.conf" <<EOF
primary_conninfo = 'host=$SOURCE_HOST port=$SOURCE_PORT user=$REPLICATION_USER dbname=replication application_name=$STANDBY_NAME passfile=$PGDATA/.pgpass'
recovery_target_timeline = 'latest'
EOF
