# Deployment, Operations & Production Readiness Guide
## ClinicFlow — Containerized Staging & Production Operations

**Document Version:** 2.0.0  
**Stack:** Docker Compose, Nginx TLS Edge Proxy, React Production Build, FastAPI + Uvicorn, PostgreSQL 15  
**Last Updated:** 2026-12-03 (IST `Asia/Kolkata`)  
**Human Approval Gate:** No automated deployment may run without explicit human authorization (`AGENTS.md` Rule 22).

---

## 1. Production Architecture

```
Internet (HTTPS :443 / WSS :443)
        │  [TLS 1.2/1.3, HSTS, CSP, Rate Limit]
        ▼
┌───────────────────────────────────────────────────────┐
│  reverse-proxy (nginx:1.27-alpine, clinicflow-edge)   │
│  Config: nginx/nginx.prod.conf                        │
└──────────────┬────────────────────────┬───────────────┘
               │ static SPA HTTP :8080  │ REST & WS HTTP :8000
               ▼                        ▼
┌──────────────────────────┐  ┌─────────────────────────────────────┐
│ frontend (non-root)      │  │ backend (non-root user: clinicflow) │
│ frontend/Dockerfile      │  │ backend/Dockerfile                  │
│ React prod bundle        │  │ FastAPI + Uvicorn (--proxy-headers) │
└──────────────────────────┘  └─────────────────┬───────────────────┘
                                                │ clinicflow-internal ONLY
                                                │ (no host ports published)
                                                ▼
                              ┌─────────────────────────────────────┐
                              │ db (postgres:15-alpine) + db-backup │
                              │ persistent pgdata_prod + /backups   │
                              └─────────────────────────────────────┘
```

### Network & Container Isolation Guarantees
- **Zero Public Database Access:** `postgres:15-alpine` in [docker-compose.staging.yml](../docker-compose.staging.yml) and [docker-compose.prod.yml](../docker-compose.prod.yml) is attached exclusively to an `internal: true` bridge network (`clinicflow-internal`) with zero host `ports:` bindings.
- **Zero Public Backend Port:** FastAPI (`8000`) is reachable only inside the Docker bridge network from the edge reverse proxy (`reverse-proxy`), never directly over HTTP.
- **Unprivileged Execution:** Backend runs under system user `clinicflow` ([backend/Dockerfile](../backend/Dockerfile)); Frontend runs under `nginxinc/nginx-unprivileged` ([frontend/Dockerfile](../frontend/Dockerfile)); all services apply `no-new-privileges:true`.
- **Single-Worker WebSocket Note:** The default Compose runtime launches 1 Uvicorn worker so ClinicFlow's in-memory `ws_manager` broadcasts queue updates to every connected TV/doctor/patient client cleanly. Horizontal multi-worker scaling requires adding Redis pub/sub fan-out first.

---

## 2. Environment Separation & Validation

| Environment | Env File Template | Compose File | Database | Cookies & TLS | Debug / Swagger UI |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Development** | [.env.development.example](../.env.development.example) | [docker-compose.yml](../docker-compose.yml) | SQLite or local Postgres | `COOKIE_SECURE=false`, `SameSite=strict` | `DEBUG=true`, `/docs` enabled |
| **Staging** | [.env.staging.example](../.env.staging.example) | [docker-compose.staging.yml](../docker-compose.staging.yml) | Isolated internal PostgreSQL 15 | `COOKIE_SECURE=true`, HTTPS + WSS | `DEBUG=false`, JSON logs |
| **Production** | [.env.production.example](../.env.production.example) | [docker-compose.prod.yml](../docker-compose.prod.yml) | Isolated internal PostgreSQL 15 | `COOKIE_SECURE=true`, `SameSite=strict`, HTTPS + WSS | `DEBUG=false`, `DB_ECHO=false`, `/docs` disabled |

### Fail-Fast Startup Configuration Validation ([backend/app/core/config.py](../backend/app/core/config.py))
`validate_settings()` aborts startup (`RuntimeError`) if `staging` or `production` violates any invariant:
1. Default `DEFAULT_DEV_SECRET_KEY` or `SECRET_KEY` shorter than 32 characters.
2. `COOKIE_SECURE != true` or `COOKIE_SAMESITE != strict` or `ACCESS_TOKEN_EXPIRE_MINUTES > 15`.
3. `DATABASE_URL` pointing to SQLite, `asyncpg://`, or containing development passwords (`clinicflow_secret`, `changeme`, `postgres123`, `admin123`).
4. In `production`: `DEBUG=true`, `DB_ECHO=true`, wildcard CORS (`*`), or non-`https://` `CORS_ORIGINS`.

Validate an environment file before starting containers:
```bash
CLINICFLOW_ENV_FILE=.env.production PYTHONPATH=backend python backend/app/core/config.py --validate
```

---

## 3. Safe First-Owner Account Provisioning (Zero Default Credentials)

**ClinicFlow MUST NOT be seeded with `backend/app/database/seed.py` in staging or production.** Staging and production start with zero default/public admin passwords.

Use [backend/scripts/provision_owner.py](../backend/scripts/provision_owner.py) after migrations complete:
- Reads the passphrase interactively via `getpass` (or `OWNER_INITIAL_PASSWORD` injected transiently via secret manager).
- Enforces `>= 12` characters with uppercase, lowercase, numeric, and special characters; explicitly rejects `ClinicFlow@2026` and weak/common passphrases.
- Hashes with Argon2id, atomically creates the `Clinic`, `ClinicSetting`, RBAC `Role` baseline, first `OWNER` user + `UserRole`, and records an `INITIAL_OWNER_PROVISIONED` entry in `audit_logs`.
- Refuses execution if the clinic already has an active `OWNER` account.

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend \
  python scripts/provision_owner.py \
    --clinic-name "Kalinga Multi-Specialty Health Centre" \
    --clinic-reg-no "OD-BBSR-2026-MED-0091" \
    --clinic-phone "+916742500000" \
    --clinic-address "Plot 42, Janpath, Saheed Nagar, Bhubaneswar" \
    --owner-name "Dr. Clinic Owner" \
    --owner-phone "+919900000001" \
    --owner-email "owner@clinic.example.com"
```
Once signed in as the provisioned Owner, create doctors, receptionists, and restricted `TV_DISPLAY` accounts from **Owner Dashboard → Settings**.

---

## 4. Logging, Health Probes & Error Monitoring

- **Structured JSON Logs ([backend/app/core/logging.py](../backend/app/core/logging.py)):** In `staging` and `production`, every HTTP request logs `timestamp`, `level`, `environment`, `request_id`, `method`, `path`, `status_code`, `duration_ms`, and `client_ip` to `stdout`. Cookies, auth headers, passwords, and PHI are never logged.
- **Error Sanitization & Monitoring Hook ([backend/app/main.py](../backend/app/main.py)):** Unhandled exceptions log full server tracebacks with `request_id` (and initialize Sentry when `SENTRY_DSN` is set in `.env.production` with `send_default_pii=False`) while returning a clean generic HTTP `500` envelope containing only `meta.request_id`.
- **Health Checks:**
  - `GET /api/v1/health` and `GET /health` verify database connectivity (`SELECT 1`), returning HTTP `200` when healthy or HTTP `503` when degraded.
  - Configured on `db` (`pg_isready`), `backend` (`curl /api/v1/health`), and `frontend` (`wget 127.0.0.1:8080`) in Dockerfiles and Compose files.

---

## 5. Automated Backup, Retention & Restore Procedures

### 5.1 Automated Encrypted PostgreSQL Backups ([backend/scripts/postgres_backup.sh](../backend/scripts/postgres_backup.sh))
- Running `docker compose -f docker-compose.prod.yml --profile backup --env-file .env.production up -d db-backup` schedules a nightly `02:00 IST` (`20:30 UTC`) cron job inside the internal network.
- **Steps executed per run:**
  1. `pg_dump --format=custom --compress=9 --no-owner --no-privileges`
  2. Encrypts archive via `openssl enc -aes-256-cbc -salt -pbkdf2 -iter 100000` using `BACKUP_ENCRYPTION_PASSPHRASE`, deletes plaintext `.dump`.
  3. Restricts file mode (`chmod 600`) and writes `.sha256` verification checksum.
  4. Replicate encrypted `.dump.enc` + `.sha256` off-host to KMS-encrypted object storage (`aws s3 cp --sse aws:kms` / off-site vault).
- **Retention Schedule:**
  - **Daily:** Retained locally for `14` days (`BACKUP_RETENTION_DAILY=14`).
  - **Weekly (Sunday snapshots):** Retained for `90` days (`backups/weekly/`).
  - **Monthly (off-host object lifecycle):** Retain encrypted monthly snapshots for `12` months in immutable object storage per hospital record policy.

### 5.2 Database Migration Procedure (Alembic)
Always take a verified pre-migration backup before running migrations against persistent data:
```bash
# Step A: Run immediate pre-migration encrypted backup
docker compose -f docker-compose.prod.yml --env-file .env.production exec db \
  /bin/sh /usr/local/bin/postgres_backup.sh

# Step B: Inspect current Alembic revision vs target head
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend \
  alembic current

# Step C: Apply reversible schema migrations
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend \
  alembic upgrade head
```

### 5.3 Verified Restore Procedure ([backend/scripts/postgres_restore.sh](../backend/scripts/postgres_restore.sh))
Requires explicit `--confirm-restore` human authorization:
```bash
# 1. Stop application writes (keep reverse proxy returning maintenance or scale backend=0)
docker compose -f docker-compose.prod.yml --env-file .env.production stop backend

# 2. Verify SHA-256 digest, decrypt archive, capture pre-restore snapshot, and restore atomically
docker compose -f docker-compose.prod.yml --env-file .env.production run --rm \
  -v "$(pwd)/backend/scripts/postgres_restore.sh:/usr/local/bin/postgres_restore.sh:ro" \
  db /bin/sh /usr/local/bin/postgres_restore.sh /backups/daily/<backup_file>.dump.enc --confirm-restore

# 3. Verify Alembic revision & restart backend
docker compose -f docker-compose.prod.yml --env-file .env.production up -d backend
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend alembic current
```

---

## 6. Explicit Production Deployment Commands (Awaiting Human Approval)

> [!CAUTION]
> **DO NOT EXECUTE AUTOMATICALLY.** Review TLS certificates (`./nginx/certs/prod/fullchain.pem`, `privkey.pem`), `.env.production` secrets, and backup mount permissions before running these commands on the target production host:

```bash
# 1. Prepare restricted secret config & directories on host
cp .env.production.example .env.production
chmod 600 .env.production
mkdir -p backups/prod/daily backups/prod/weekly nginx/certs/prod

# 2. Validate production environment invariants prior to container startup
CLINICFLOW_ENV_FILE=.env.production PYTHONPATH=backend python backend/app/core/config.py --validate

# 3. Build immutable production containers cleanly
docker compose -f docker-compose.prod.yml --env-file .env.production build --pull

# 4. Start database first & verify healthy status
docker compose -f docker-compose.prod.yml --env-file .env.production up -d db
docker compose -f docker-compose.prod.yml --env-file .env.production ps

# 5. Execute versioned Alembic schema migrations
docker compose -f docker-compose.prod.yml --env-file .env.production run --rm backend alembic upgrade head

# 6. Start backend, frontend, edge reverse proxy, and automated nightly backup sidecar
docker compose -f docker-compose.prod.yml --env-file .env.production --profile backup up -d

# 7. Provision the first Clinic OWNER account interactively (no public/default password)
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend \
  python scripts/provision_owner.py \
    --clinic-name "Your Clinic Name" \
    --clinic-reg-no "REG-NUMBER" \
    --clinic-phone "+91..." \
    --clinic-address "Clinic Address" \
    --owner-name "Owner Full Name" \
    --owner-phone "+91..." \
    --owner-email "owner@clinic.example.com"

# 8. Post-deploy health verification over HTTPS
curl -fsS https://your-domain.example.com/api/v1/health
```

---

## 7. Rollback Plan

If post-deployment health checks, error rates, or functional smoke checks fail:

1. **Halt New Traffic / Isolate Fault:** Keep `reverse-proxy` running or pause worker writes (`docker compose -f docker-compose.prod.yml stop backend`).
2. **Application Container Rollback (No Schema Change):**
   - Check out previous verified Git tag (`git checkout <previous-release-tag>`).
   - Rebuild and start previous backend/frontend images:
     ```bash
     docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build backend frontend
     ```
3. **Reversible Schema Downgrade (If Migration Was Applied):**
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.production exec backend alembic downgrade -1
   ```
4. **Full Database Point-in-Time Restore (If Data Corruption Occurred):**
   - Restore the pre-deployment encrypted backup created in Section 5.2 using `postgres_restore.sh --confirm-restore` (Section 5.3), then restart `backend` on the prior release tag and confirm `https://<domain>/api/v1/health` returns `200 OK`.

---

## 8. Free-Tier Deployment: Vercel Hobby + Render Free + Render Free PostgreSQL

When deploying with **no custom domain** on `https://clinicflow.vercel.app` (**Vercel Hobby**) + `https://clinicflow-api.onrender.com` (**Render Free Web Service**) + **Render Free PostgreSQL**:

### 8.1 Platform Files Provided
- **`frontend/vercel.json`**: Proxies `/api/:path*` and `/health` same-origin to `https://clinicflow-api.onrender.com` (120s Vercel edge rewrite limit), configures SPA fallback rewrite `/(.*) -> /index.html`, `/sw.js` `Cache-Control: no-store`, `/assets/*` immutable caching, and security headers. Set Vercel **Root Directory** to `frontend`. *(Update destination URL in `frontend/vercel.json` if your Render service name differs.)*
- **`render.yaml`**: Render Blueprint (`plan: free`) defining `clinicflow-db` (Free PostgreSQL) and `clinicflow-api` (`rootDir: backend`, `healthCheckPath: /api/v1/health`, `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`, single Uvicorn worker `--workers 1` for in-memory WebSocket/ticket/rate-limit state, and forward-only `alembic upgrade head`).
- **`backend/.python-version`**: Pins Python `3.11.11` for deterministic Render native Python builds.

### 8.2 Free-Domain Cookie, CSRF & WebSocket Ticket Architecture
- **Host-Only Cookies (No `COOKIE_DOMAIN`):** All HTTP `/api/*` and `/health` calls travel through Vercel's same-origin proxy (`VITE_API_URL` stays empty `""`). Cookies (`access_token`, `refresh_token`, `csrf_token`) are strictly **host-only** (`Domain=` omitted), `Secure=true`, `SameSite=Strict`, and `HttpOnly` on auth tokens.
- **CSRF Preservation:** `csrf_token` sits same-origin on `https://clinicflow.vercel.app`, so React reads `document.cookie` and sends `X-CSRF-Token`, while `CORSMiddleware` wraps `SecurityHeadersAndCSRFMiddleware` so CSRF/Origin `403` errors still include CORS headers for exact `CORS_ORIGINS=https://clinicflow.vercel.app`.
- **Single-Use WebSocket Tickets:** Because Vercel rewrites do not proxy persistent WebSockets, `createQueueWebSocket()` obtains a 30-second, single-use **opaque random ticket** via `POST /api/v1/queues/ws-ticket` (cookie + CSRF authenticated) and opens `wss://clinicflow-api.onrender.com/api/v1/ws/queue?ticket=...` directly (**never passing JWT `access_token` in URLs**). `queue_websocket_endpoint` validates `Origin` against `CORS_ORIGINS`, atomically consumes the ticket once, and re-verifies the active DB user & role permissions.
- **Sleep / Cold-Start Recovery & Reconnect:** Frontend Axios uses a `90000 ms` timeout (covering Render's ~50–60s cold start inside Vercel's 120s rewrite ceiling), automatically runs single-flight `401` token refresh (`POST /api/v1/auth/refresh` backed by PostgreSQL `refresh_tokens`), and reconnects WebSockets with fresh tickets after a Render restart.
- **Vercel Multi-`Set-Cookie` Proxy Caveat:** Verify in browser DevTools on first live Vercel deploy that `/api/v1/auth/login` delivers all 3 `Set-Cookie` headers cleanly through `vercel.json` external rewrites; if Vercel edge collapses multiple `Set-Cookie` headers, add a thin Vercel Serverless Function proxy for `/api/v1/auth/*` using `headers.getSetCookie()`.

### 8.3 Environment Variables Checklist (Names Only)

**Render (`clinicflow-api` — configure secrets in Render Dashboard):**
- `ENVIRONMENT=production`, `DEBUG=false`, `LOG_LEVEL=INFO`, `CLINIC_TIMEZONE=Asia/Kolkata`
- `CLINIC_NAME` (synthetic/demo clinic display name for free-tier testing)
- `DATABASE_URL` (injected from Render PostgreSQL; `postgres://` normalized to `postgresql://` automatically)
- `SECRET_KEY` (64-hex random string via `openssl rand -hex 32`)
- `BACKUP_HMAC_KEY` (64-hex random string)
- `COOKIE_SECURE=true`, `COOKIE_SAMESITE=strict`, `COOKIE_DOMAIN=` (empty string for host-only cookies)
- `CORS_ORIGINS=https://clinicflow.vercel.app` (exact origin, never `*`)
- `ACCESS_TOKEN_EXPIRE_MINUTES=15`, `REFRESH_TOKEN_EXPIRE_DAYS=7`, `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`, `DB_ECHO=false`
- Optional: `SENTRY_DSN`, `SMS_*`, `EMAIL_*`/`SMTP_*`, `WHATSAPP_*`

**Vercel (`frontend` Project — Root Directory `frontend`):**
- `VITE_API_URL=` (leave empty `""` so REST calls use `frontend/vercel.json` same-origin rewrites)
- `VITE_WS_URL=https://clinicflow-api.onrender.com` (exact Render backend HTTPS origin for `wss://` WebSocket connections)

### 8.4 Migration, Build & Backup Commands & Free-Tier Warnings
- **Vercel Build Command:** `npm run build` (Output Directory: `dist`, Root Directory: `frontend`)
- **Render Build Command:** `pip install -r requirements.txt` (Root Directory: `backend`)
- **Render Start & Forward-Only Migration Command:** `python -m app.core.config --validate && python -m alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --workers 1`
- **First-Owner Provisioning (via Render Shell once after migration):** Run `python scripts/provision_owner.py ...` with `OWNER_INITIAL_PASSWORD` (no public default admin; **never seed or store real patient PHI on Free PostgreSQL**).

> [!WARNING]
> **Render Free Tier Limits & Database Expiration:**
> 1. **30-Day Database Deletion:** Render Free PostgreSQL expires and is **permanently deleted 30 days after creation** (14-day grace period to upgrade), enforces a **1 GB** storage limit and **100** connection limit, and has **no automated backups**.
> 2. **15-Minute Service Sleep:** Render Free Web Services spin down after 15 minutes idle (~60s cold start, 512 MB RAM / 0.1 CPU).
> 3. **Zero-PHI Export vs. Full Backup:** Owner Dashboard `Export CSV`/`Export JSON` exports operational KPIs only — it does **not** back up clinical or patient tables. Run external encrypted `pg_dump` backups before expiration (see [Backup & Recovery Guide](BACKUP_AND_RECOVERY.md#5-free-tier--external-managed-postgresql-backup--restore-render)).
