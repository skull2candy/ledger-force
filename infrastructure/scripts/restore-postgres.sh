#!/usr/bin/env sh
set -eu

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup-file.sql.gz | backup-file.sql.gz.enc>"
  exit 1
fi

BACKUP_FILE="$1"
POSTGRES_HOST="${POSTGRES_HOST:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-ledgerforge}"
POSTGRES_USER="${POSTGRES_USER:-ledgerforge}"
BACKUP_ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"

if [ -f "${BACKUP_FILE}.sha256" ]; then
  echo "Verifying SHA-256 checksum manifest ..."
  sha256sum -c "${BACKUP_FILE}.sha256"
fi

echo "Restoring $BACKUP_FILE into $POSTGRES_DB on $POSTGRES_HOST:$POSTGRES_PORT ..."
case "$BACKUP_FILE" in
  *.enc)
    if [ -z "$BACKUP_ENCRYPTION_KEY" ]; then
      echo "ERROR: BACKUP_ENCRYPTION_KEY must be set to decrypt $BACKUP_FILE"
      exit 1
    fi
    openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 \
      -in "$BACKUP_FILE" -pass env:BACKUP_ENCRYPTION_KEY \
      | gunzip -c \
      | psql \
        --host="$POSTGRES_HOST" \
        --port="$POSTGRES_PORT" \
        --username="$POSTGRES_USER" \
        --dbname="$POSTGRES_DB" \
        --single-transaction \
        --set ON_ERROR_STOP=1
    ;;
  *)
    gunzip -c "$BACKUP_FILE" | psql \
      --host="$POSTGRES_HOST" \
      --port="$POSTGRES_PORT" \
      --username="$POSTGRES_USER" \
      --dbname="$POSTGRES_DB" \
      --single-transaction \
      --set ON_ERROR_STOP=1
    ;;
esac

echo "Restore completed successfully."
