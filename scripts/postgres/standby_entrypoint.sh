#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "$(id -u)" == "0" ]]; then
  mkdir -p "${PGDATA:-/var/lib/postgresql/data}"
  chown postgres:postgres "${PGDATA:-/var/lib/postgresql/data}"
  exec gosu postgres bash "$0" "$@"
fi

: "${PGDATA:=/var/lib/postgresql/data}"
: "${PRIMARY_HOST:?PRIMARY_HOST is required}"
: "${PRIMARY_PORT:=5432}"
: "${STANDBY_NAME:?STANDBY_NAME is required}"
: "${REPLICATION_USER:?REPLICATION_USER is required}"
: "${REPLICATION_PASSWORD:?Set the regional replication password in .env}"

escape_pgpass() {
  printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/:/\\:/g'
}

password_field="$(escape_pgpass "$REPLICATION_PASSWORD")"
bootstrap_passfile="/tmp/standby-pgpass"
umask 077
printf '%s:%s:replication:%s:%s\n' \
  "$PRIMARY_HOST" "$PRIMARY_PORT" "$REPLICATION_USER" "$password_field" \
  > "$bootstrap_passfile"
chmod 0600 "$bootstrap_passfile"

if [[ ! -s "$PGDATA/PG_VERSION" ]]; then
  until pg_isready -h "$PRIMARY_HOST" -p "$PRIMARY_PORT" >/dev/null; do
    sleep 2
  done

  PGPASSFILE="$bootstrap_passfile" pg_basebackup \
    --host="$PRIMARY_HOST" \
    --port="$PRIMARY_PORT" \
    --username="$REPLICATION_USER" \
    --pgdata="$PGDATA" \
    --wal-method=stream \
    --checkpoint=fast \
    --no-password \
    --progress

  printf '%s:%s:replication:%s:%s\n' \
    "$PRIMARY_HOST" "$PRIMARY_PORT" "$REPLICATION_USER" "$password_field" \
    > "$PGDATA/.pgpass"
  chmod 0600 "$PGDATA/.pgpass"
  touch "$PGDATA/standby.signal"
  cat >> "$PGDATA/postgresql.auto.conf" <<EOF
primary_conninfo = 'host=$PRIMARY_HOST port=$PRIMARY_PORT user=$REPLICATION_USER dbname=replication application_name=$STANDBY_NAME passfile=$PGDATA/.pgpass'
recovery_target_timeline = 'latest'
EOF
elif [[ ! -f "$PGDATA/standby.signal" && ! -f "$PGDATA/.promoted" ]]; then
  echo "Existing data directory is neither a standby nor a promoted primary; refusing to start." >&2
  exit 1
fi

rm -f "$bootstrap_passfile"
exec docker-entrypoint.sh "$@"
