#!/usr/bin/env sh
set -eu

TARGET_REV="${1:--1}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Step 1: Recording current Alembic revision ..."
alembic current

if [ "${SKIP_PRE_ROLLBACK_BACKUP:-0}" != "1" ]; then
  echo "Step 2: Creating safety pre-rollback PostgreSQL backup ..."
  "$SCRIPT_DIR/backup-postgres.sh"
fi

echo "Step 3: Rolling back Alembic schema to revision '$TARGET_REV' ..."
alembic downgrade "$TARGET_REV"

echo "Step 4: Post-rollback Alembic status:"
alembic current
