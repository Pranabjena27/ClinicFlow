#!/bin/sh
# ClinicFlow Automated Encrypted PostgreSQL Backup & Retention Script
# Generates compressed pg_dump custom archive, AES-256-CBC (PBKDF2) encrypted bundle,
# SHA-256 verification digest, and enforces retention pruning.

set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
PGHOST="${PGHOST:-db}"
PGPORT="${PGPORT:-5432}"
PGUSER="${POSTGRES_USER:?POSTGRES_USER is required}"
PGDATABASE="${POSTGRES_DB:?POSTGRES_DB is required}"
PGPASSWORD="${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
BACKUP_ENCRYPTION_PASSPHRASE="${BACKUP_ENCRYPTION_PASSPHRASE:?BACKUP_ENCRYPTION_PASSPHRASE is required}"
RETENTION_DAILY_DAYS="${BACKUP_RETENTION_DAILY:-14}"

export PGPASSWORD
mkdir -p "${BACKUP_DIR}/daily" "${BACKUP_DIR}/weekly"

TIMESTAMP_UTC="$(date -u +%Y%m%d_%H%M%SZ)"
BASE_NAME="${PGDATABASE}_${TIMESTAMP_UTC}"
RAW_DUMP="${BACKUP_DIR}/daily/${BASE_NAME}.dump"
ENC_DUMP="${RAW_DUMP}.enc"
SHA_FILE="${ENC_DUMP}.sha256"

pg_dump \
  --host="${PGHOST}" \
  --port="${PGPORT}" \
  --username="${PGUSER}" \
  --dbname="${PGDATABASE}" \
  --format=custom \
  --compress=9 \
  --no-owner \
  --no-privileges \
  --file="${RAW_DUMP}"

# Encrypt archive before persisting; securely remove unencrypted dump
openssl enc -aes-256-cbc -salt -pbkdf2 -iter 100000 \
  -in "${RAW_DUMP}" \
  -out "${ENC_DUMP}" \
  -pass env:BACKUP_ENCRYPTION_PASSPHRASE

rm -f "${RAW_DUMP}"
chmod 600 "${ENC_DUMP}"
sha256sum "${ENC_DUMP}" > "${SHA_FILE}"
chmod 600 "${SHA_FILE}"

# Copy Sunday backup (day of week == 0 or 7) into weekly archive
DOW="$(date -u +%u)"
if [ "${DOW}" = "7" ]; then
  cp "${ENC_DUMP}" "${BACKUP_DIR}/weekly/"
  cp "${SHA_FILE}" "${BACKUP_DIR}/weekly/"
  chmod 600 "${BACKUP_DIR}/weekly/${BASE_NAME}.dump.enc"*
fi

# Enforce automated daily & weekly retention windows
find "${BACKUP_DIR}/daily" -type f -name "*.dump.enc*" -mtime "+${RETENTION_DAILY_DAYS}" -delete
find "${BACKUP_DIR}/weekly" -type f -name "*.dump.enc*" -mtime "+90" -delete

echo "[BACKUP OK] encrypted_file=${ENC_DUMP} sha256=$(cut -d' ' -f1 "${SHA_FILE}")"
