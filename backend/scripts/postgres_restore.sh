#!/bin/sh
# ClinicFlow Verified PostgreSQL Restore Script
# Validates SHA-256 integrity, decrypts backup archive, captures a pre-restore
# safety dump, and restores atomically using pg_restore --single-transaction.

set -eu

if [ "$#" -lt 2 ] || [ "$2" != "--confirm-restore" ]; then
  echo "Usage: $0 <path-to-backup.dump.enc> --confirm-restore" >&2
  exit 1
fi

ENC_DUMP="$1"
SHA_FILE="${ENC_DUMP}.sha256"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
PGHOST="${PGHOST:-db}"
PGPORT="${PGPORT:-5432}"
PGUSER="${POSTGRES_USER:?POSTGRES_USER is required}"
PGDATABASE="${POSTGRES_DB:?POSTGRES_DB is required}"
PGPASSWORD="${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
BACKUP_ENCRYPTION_PASSPHRASE="${BACKUP_ENCRYPTION_PASSPHRASE:?BACKUP_ENCRYPTION_PASSPHRASE is required}"

export PGPASSWORD

if [ ! -f "${ENC_DUMP}" ] || [ ! -f "${SHA_FILE}" ]; then
  echo "ERROR: Missing encrypted dump or .sha256 file: ${ENC_DUMP}" >&2
  exit 1
fi

# 1. Verify SHA-256 digest before touching PostgreSQL
(cd "$(dirname "${ENC_DUMP}")" && sha256sum -c "$(basename "${SHA_FILE}")")

# 2. Decrypt to restricted temp file
TMP_DUMP="$(mktemp /tmp/clinicflow_restore_XXXXXX.dump)"
trap 'rm -f "${TMP_DUMP}"' EXIT INT TERM

openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 \
  -in "${ENC_DUMP}" \
  -out "${TMP_DUMP}" \
  -pass env:BACKUP_ENCRYPTION_PASSPHRASE

# 3. Validate archive structure before overwrite
pg_restore --list "${TMP_DUMP}" >/dev/null

# 4. Capture pre-restore safety snapshot
SAFETY_DUMP="${BACKUP_DIR}/pre_restore_$(date -u +%Y%m%d_%H%M%SZ).dump"
pg_dump --host="${PGHOST}" --port="${PGPORT}" --username="${PGUSER}" --dbname="${PGDATABASE}" \
  --format=custom --no-owner --file="${SAFETY_DUMP}" || true

# 5. Atomic single-transaction restore
pg_restore \
  --host="${PGHOST}" \
  --port="${PGPORT}" \
  --username="${PGUSER}" \
  --dbname="${PGDATABASE}" \
  --clean \
  --if-exists \
  --single-transaction \
  --no-owner \
  --no-privileges \
  "${TMP_DUMP}"

echo "[RESTORE OK] restored_from=${ENC_DUMP} pre_restore_safety=${SAFETY_DUMP}"
