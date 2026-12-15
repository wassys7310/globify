#!/usr/bin/env bash
# Globify backup: PostgreSQL dump + uploaded documents. Keeps 14 daily copies.
# Reads DATABASE_URL and UPLOAD_FOLDER from the environment (systemd loads them from .env).
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-/var/backups/globify}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
umask 077
mkdir -p "$BACKUP_DIR"

# pg_dump does not understand SQLAlchemy's "+psycopg" driver suffix.
PG_URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
pg_dump --format=custom --no-owner --file "$BACKUP_DIR/globify-db-$STAMP.dump" "$PG_URL"

if [ -n "${UPLOAD_FOLDER:-}" ] && [ -d "$UPLOAD_FOLDER" ]; then
  tar -czf "$BACKUP_DIR/globify-uploads-$STAMP.tar.gz" -C "$UPLOAD_FOLDER" .
fi

find "$BACKUP_DIR" -name 'globify-*' -type f -mtime +"$KEEP_DAYS" -delete
echo "Backup written to $BACKUP_DIR ($STAMP)"
