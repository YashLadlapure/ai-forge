#!/usr/bin/env sh
# Restore a dump into a NEW database so nothing live is overwritten.
#   ./infrastructure/backup/restore.sh backups/aiforge-20260101-020000.dump aiforge_restore
set -eu
FILE="${1:?usage: restore.sh <dump file> [database]}"
DB="${2:-aiforge_restore}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
[ -f "$FILE" ] || { echo "No such file: $FILE" >&2; exit 1; }
case "$DB" in aiforge) echo "Restore into a new database, not the live one" >&2; exit 1;; esac
echo "$DB" | grep -Eq '^[a-z_][a-z0-9_]*$' || { echo "Use a simple lowercase database name" >&2; exit 1; }
set -- docker compose -f "$COMPOSE_FILE"
[ -n "${ENV_FILE:-}" ] && set -- "$@" --env-file "$ENV_FILE"
"$@" exec -T postgres psql -U aiforge -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $DB"
"$@" exec -T postgres pg_restore -U aiforge -d "$DB" --no-owner < "$FILE"
echo "Restored into database $DB"
