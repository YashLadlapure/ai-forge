#!/usr/bin/env sh
# Dump the AI-FORGE database to ./backups and keep the newest N dumps.
#   COMPOSE_FILE=docker-compose.prod.yml ENV_FILE=.env.production ./infrastructure/backup/backup.sh
set -eu
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
OUT_DIR="${OUT_DIR:-backups}"
KEEP="${KEEP:-14}"
mkdir -p "$OUT_DIR"
file="$OUT_DIR/aiforge-$(date +%Y%m%d-%H%M%S).dump"
if [ -n "${ENV_FILE:-}" ]; then
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres pg_dump -U aiforge -d aiforge -Fc > "$file" || { rm -f "$file"; echo "Backup failed" >&2; exit 1; }
else
  docker compose -f "$COMPOSE_FILE" exec -T postgres pg_dump -U aiforge -d aiforge -Fc > "$file" || { rm -f "$file"; echo "Backup failed" >&2; exit 1; }
fi
[ -s "$file" ] || { rm -f "$file"; echo "Backup was empty" >&2; exit 1; }
echo "Wrote $file"
ls -1t "$OUT_DIR"/aiforge-*.dump | tail -n +$((KEEP + 1)) | xargs -r rm --
