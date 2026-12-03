#!/usr/bin/env sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
POSTGRES_HOST="${POSTGRES_HOST:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-ledgerforge}"
POSTGRES_USER="${POSTGRES_USER:-ledgerforge}"
BACKUP_ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"

mkdir -p "$BACKUP_DIR"
RAW_FILE="$BACKUP_DIR/ledgerforge_${POSTGRES_DB}_${TIMESTAMP}.sql.gz"
FINAL_FILE="$RAW_FILE"

echo "Creating consistent compressed backup at $RAW_FILE ..."
pg_dump \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --format=plain \
  --no-owner \
  --no-privileges \
  --lock-wait-timeout=10000 \
  "$POSTGRES_DB" | gzip -9 > "$RAW_FILE"

if [ -n "$BACKUP_ENCRYPTION_KEY" ]; then
  ENC_FILE="${RAW_FILE}.enc"
  echo "Encrypting backup with AES-256-CBC PBKDF2 ..."
  openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -salt \
    -in "$RAW_FILE" -out "$ENC_FILE" -pass env:BACKUP_ENCRYPTION_KEY
  rm -f "$RAW_FILE"
  FINAL_FILE="$ENC_FILE"
fi

sha256sum "$FINAL_FILE" > "${FINAL_FILE}.sha256"

echo "Pruning backups older than ${RETENTION_DAYS} days in $BACKUP_DIR ..."
find "$BACKUP_DIR" -type f -name "ledgerforge_${POSTGRES_DB}_*" -mtime "+${RETENTION_DAYS}" -delete || true

echo "Backup completed with SHA-256 manifest: $FINAL_FILE"
