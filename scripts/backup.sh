#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP_DAYS=7

mkdir -p "$BACKUP_DIR"
umask 077
FILE="$BACKUP_DIR/chirpstack-$(date +%F_%H%M).sql.gz"

docker compose exec -T postgres pg_dump -U chirpstack chirpstack | gzip > "$FILE"

# Supprime les sauvegardes de plus de 7 jours
find "$BACKUP_DIR" -name 'chirpstack-*.sql.gz' -mtime +"$KEEP_DAYS" -delete

echo "OK: $FILE"
