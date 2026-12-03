# Backup & Disaster Recovery Guide
## ClinicFlow — Automated Backup, Retention, Verification & Recovery Runbook

**Version:** 1.0.0  
**Retention Policy:** `14` Days Daily (Local) • `90` Days Weekly • `12` Months Immutable Off-Host Archive  
**Verified By:** [test_backup_recovery.py](../backend/tests/test_backup_recovery.py)

---

## 1. Security & Backup Principles

- **Zero Unencrypted Off-Host Dumps:** Production PostgreSQL backups are compressed, encrypted with AES-256-CBC (PBKDF2, 100,000 iterations), restricted to `0600` POSIX file permissions, and SHA-256 checksummed before storage.
- **No Plaintext Staging Left Behind:** Temporary `.dump` files are removed immediately after `.enc` generation and cleaned up automatically via shell `trap` during restoration.
- **Point-in-Time Transactional Consistency:**
  - **PostgreSQL:** `pg_dump --format=custom` captures a consistent MVCC snapshot across all 28 tables without blocking ongoing read/write traffic; restoration uses `pg_restore --single-transaction --clean --if-exists`.
  - **SQLite (Dev / Single-Node):** [backup_restore.py](../backend/scripts/backup_restore.py) uses Python `sqlite3.Connection.backup()` to quiesce WAL frames safely, emits `.manifest.json` + `.sha256` + optional `BACKUP_HMAC_KEY` HMAC-SHA256 signatures, and refuses destructive overwrites without `--confirm-overwrite`.

---

## 2. Automated Production PostgreSQL Backup Schedule

[docker-compose.prod.yml](../docker-compose.prod.yml) includes the `db-backup` profile running [postgres_backup.sh](../backend/scripts/postgres_backup.sh) daily at `02:00 IST` (`20:30 UTC`):

```bash
# Enable automated nightly backup sidecar (requires human approval)
docker compose -f docker-compose.prod.yml --env-file .env.production --profile backup up -d db-backup

# Manual on-demand encrypted backup
docker compose -f docker-compose.prod.yml --env-file .env.production exec db \
  /bin/sh /usr/local/bin/postgres_backup.sh
```

### Automated Retention Rules (`postgres_backup.sh`)
- **`daily/`:** Archives created daily; backups older than `BACKUP_RETENTION_DAILY` days (default `14`) are automatically pruned.
- **`weekly/`:** Sunday snapshots (`date +%u == 7`) are copied to `weekly/` and retained for `90` days.
- **Off-Host Archival (Operator Scheduled):** Replicate `/backups/prod/**/*.dump.enc*` nightly to KMS-encrypted object storage (e.g., S3/GCS bucket with Object Lock and 365-day lifecycle rule) using a write-only backup service principal.

---

## 3. PostgreSQL Verification & Recovery Procedure

Whenever recovering from data corruption, failed migration, or host disk failure:

1. **Halt Application Writes:**
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.production stop backend
   ```
2. **Execute Verified Atomic Restore ([postgres_restore.sh](../backend/scripts/postgres_restore.sh)):**
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.production run --rm \
     -v "$(pwd)/backend/scripts/postgres_restore.sh:/usr/local/bin/postgres_restore.sh:ro" \
     db /bin/sh /usr/local/bin/postgres_restore.sh /backups/daily/<archive>.dump.enc --confirm-restore
   ```
   This script enforces:
   - SHA-256 verification against `<archive>.dump.enc.sha256`.
   - AES-256 decryption & `pg_restore --list` validation prior to touching PostgreSQL.
   - Pre-restore safety snapshot saved to `/backups/pre_restore_<timestamp>.dump`.
   - Single-transaction `pg_restore --single-transaction --clean --if-exists`.
3. **Verify Schema Version & Restart API:**
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.production run --rm backend alembic current
   docker compose -f docker-compose.prod.yml --env-file .env.production up -d backend
   ```

---

## 4. SQLite Local / Single-Node Backup & Recovery Utility

For local installations or pre-upgrade checkpoints on `backend/clinicflow.db`:

```bash
# 1. Create SHA-256 (+ optional BACKUP_HMAC_KEY) snapshot
python backend/scripts/backup_restore.py backup \
  --source backend/clinicflow.db \
  --output-dir backups/local

# 2. Verify checksum, HMAC, PRAGMA integrity_check, and PRAGMA foreign_key_check
python backend/scripts/backup_restore.py verify \
  --backup backups/local/<snapshot>.db

# 3. Restore (preserves automatic *.pre_restore_*.bak safety copy first)
python backend/scripts/backup_restore.py restore \
  --backup backups/local/<snapshot>.db \
  --target backend/clinicflow.db \
  --confirm-overwrite
```

**Automated Recovery Evidence:** [test_backup_recovery.py](../backend/tests/test_backup_recovery.py) proves tamper rejection (modified `.db` bytes or wrong HMAC key fail before restore), overwrite safety blocking, full recovery from simulated storage corruption, and intact post-restore prescription HMAC signatures, consultation flags, foreign keys, and audit logs (`2/2` tests passing).

---

## 5. Free-Tier & External Managed PostgreSQL Backup & Restore (Render)

> [!CAUTION]
> - **Render Free PostgreSQL 30-Day Expiration:** Free Render PostgreSQL databases **expire and are permanently deleted 30 days after creation** (with a 14-day grace period to upgrade), enforce a **1 GB** storage cap, and have **no automated backups**. **Do not store real clinic PHI on Free PostgreSQL.**
> - **Owner CSV/JSON Exports Are Not Database Backups:** The Owner Dashboard **`Export CSV`** / **`Export JSON`** feature exports **zero-PHI operational summary counts** only; it never exports patient records, EMR consultations, or prescriptions.

### Manual Encrypted `pg_dump` Backup (External / Render PostgreSQL)
Run from an operator workstation or CI vault with PostgreSQL 15+ client tools installed (`External Database URL` copied from Render Dashboard, TLS required):

```bash
# 1. Dump consistent MVCC snapshot (with SSL), encrypt with AES-256-CBC, and generate SHA-256
pg_dump "postgresql://<user>:<password>@<render-host>:5432/<db>?sslmode=require" \
  --format=custom --no-owner --no-privileges \
  --file="clinicflow_$(date -u +%Y%m%dT%H%M%SZ).dump"

openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -salt \
  -in "clinicflow_<ts>.dump" \
  -out "clinicflow_<ts>.dump.enc" \
  -pass env:BACKUP_ENCRYPTION_PASSPHRASE

sha256sum "clinicflow_<ts>.dump.enc" > "clinicflow_<ts>.dump.enc.sha256"
rm -f "clinicflow_<ts>.dump"   # Never leave unencrypted dump on local disk
```

### Restore Procedure (`pg_restore`) Into a New/Upgraded PostgreSQL Database

```bash
# 1. Verify archive integrity before touching target database
sha256sum -c "clinicflow_<ts>.dump.enc.sha256"

# 2. Decrypt to temporary file and validate archive table-of-contents
openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 \
  -in "clinicflow_<ts>.dump.enc" \
  -out "/tmp/clinicflow_restore.dump" \
  -pass env:BACKUP_ENCRYPTION_PASSPHRASE

pg_restore --list "/tmp/clinicflow_restore.dump" > /dev/null

# 3. Restore atomically inside a single transaction into the target PostgreSQL DB
pg_restore --dbname="postgresql://<user>:<password>@<new-host>:5432/<new-db>?sslmode=require" \
  --single-transaction --clean --if-exists --no-owner --no-privileges \
  "/tmp/clinicflow_restore.dump"

rm -f "/tmp/clinicflow_restore.dump"

# 4. Run forward-only schema check and verify backend health
cd backend && python -m alembic current && python -m alembic upgrade head
```
