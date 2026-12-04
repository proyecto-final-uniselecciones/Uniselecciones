#!/usr/bin/env bash
set -Eeuo pipefail

: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${REPLICATION_USER:?REPLICATION_USER is required}"
: "${REPLICATION_PASSWORD:?Set the regional replication password in .env}"
: "${REPLICATION_CIDR:?Set the allowed replication network in .env}"
: "${SYNC_STANDBY_NAME:?SYNC_STANDBY_NAME is required}"
: "${PGDATA:?PGDATA is required}"

if [[ ! "$REPLICATION_USER" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
  echo "REPLICATION_USER must contain only letters, digits, and underscores." >&2
  exit 1
fi

if [[ ! "$SYNC_STANDBY_NAME" =~ ^[A-Za-z0-9_.-]+$ ]]; then
  echo "SYNC_STANDBY_NAME contains unsupported characters." >&2
  exit 1
fi

psql --no-psqlrc --set=ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=replication_user="$REPLICATION_USER" \
  --set=replication_password="$REPLICATION_PASSWORD" <<'SQL'
SELECT format(
    'CREATE ROLE %I WITH LOGIN REPLICATION PASSWORD %L',
    :'replication_user',
    :'replication_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'replication_user'
)
\gexec

SELECT format(
    'ALTER ROLE %I WITH LOGIN REPLICATION PASSWORD %L',
    :'replication_user',
    :'replication_password'
)
WHERE EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'replication_user'
)
\gexec
SQL

IFS=',' read -r -a allowed_cidrs <<< "$REPLICATION_CIDR"
for cidr in "${allowed_cidrs[@]}"; do
  cidr="${cidr//[[:space:]]/}"
  if [[ -z "$cidr" ]]; then
    continue
  fi
  rule="host replication $REPLICATION_USER $cidr scram-sha-256"
  if ! grep -Fqx -- "$rule" "$PGDATA/pg_hba.conf"; then
    printf '\n# Physical replication from the regional standby.\n%s\n' "$rule" \
      >> "$PGDATA/pg_hba.conf"
  fi
done

psql --no-psqlrc --set=ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --command='SELECT pg_reload_conf();' >/dev/null

# Write the synchronous settings without reloading them. On a new volume,
# PostgreSQL reads them on its final startup. On an existing volume, start the
# standby first and then restart the primary so it can connect before commits
# begin waiting for synchronous replication.
psql --no-psqlrc --set=ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=standby_name="$SYNC_STANDBY_NAME" <<'SQL'
SELECT format(
    'ALTER SYSTEM SET synchronous_standby_names = %L',
    format('FIRST 1 (%s)', :'standby_name')
)
\gexec

ALTER SYSTEM SET synchronous_commit = 'on';
SQL
