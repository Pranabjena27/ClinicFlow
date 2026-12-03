# Installation, Startup & Database Management Guide
## ClinicFlow — Complete Developer & Systems Operator Instructions

**Version:** 1.0.0  
**Timezone Standard:** `Asia/Kolkata` (IST, UTC+05:30)  
**Supported Environments:** `development`, `staging`, `production`, `test`

---

## 1. System Prerequisites

### Local Development / Non-Docker Workstation
- **Python:** 3.11+ (verified on Python 3.14.7)
- **Node.js & npm:** Node.js 18+ or 20 LTS (`npm.cmd` on Windows PowerShell if script execution policy blocks `.ps1`)
- **Database:** SQLite 3 (zero-setup development) OR PostgreSQL 15+ (required for staging and production)
- **Fonts & Locales:** UTF-8 locale and `Noto Sans Devanagari` / `Noto Sans Oriya` webfonts (configured in frontend stylesheet)

### Containerized Staging / Production
- **Docker Engine** 24+ and **Docker Compose v2** (`docker compose`)
- **TLS Certificates** placed in `./nginx/certs/staging/` or `./nginx/certs/prod/` (`fullchain.pem`, `privkey.pem`)

---

## 2. Complete Installation Instructions

1. **Obtain Source & Inspect Directory Structure:**
   ```bash
   cd ClinicFlow
   ```
   - `backend/` — FastAPI modular monolith (`app/`), Alembic migrations (`alembic/`), operational scripts (`scripts/`), Pytest suite (`tests/`).
   - `frontend/` — React + TypeScript + Tailwind SPA (`src/`), localization files (`src/locales/{en,hi,or}.json`), PWA assets (`public/`), Playwright specs (`e2e/`).
   - `nginx/` — Edge HTTPS + WSS reverse proxy configuration ([nginx.prod.conf](../nginx/nginx.prod.conf)).
   - `docs/` — Architecture, API, Database, Security, User Manuals, and Release checklists.

2. **Configure Environment File:**
   - **Development:**
     ```bash
     cp .env.development.example .env
     ```
   - **Staging / Production:** Use [.env.staging.example](../.env.staging.example) or [.env.production.example](../.env.production.example) outside version control with `chmod 600`. Never commit real `.env` secrets.

3. **Install Backend Dependencies:**
   ```bash
   cd backend
   python -m venv venv
   # Linux/macOS: source venv/bin/activate
   # Windows PowerShell: .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   cd ..
   ```

4. **Install Frontend Dependencies:**
   ```bash
   cd frontend
   npm ci
   cd ..
   ```

---

## 3. Backend Startup Instructions (Development & Verification)

1. **Validate Runtime Configuration:**
   ```bash
   cd backend
   python -m app.core.config --validate
   ```
2. **Apply Database Migrations (All 11 Versioned Revisions):**
   ```bash
   alembic upgrade head
   ```
3. **Optional — Populate Synthetic Development Fixtures (DEV ONLY, NEVER PRODUCTION):**
   ```bash
   python -m app.database.seed
   ```
   Creates the synthetic "Kalinga Multi-Specialty Health Centre" tenant, 12 specialist doctors (`Cabins 101–112`), 10 synthetic patients (`CF-202611-00001..00010`), schedules, sample tokens, and prescriptions.
4. **Start FastAPI Application Server:**
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --timeout-keep-alive 60
   ```
5. **Verify Backend Health:**
   Open `http://127.0.0.1:8000/api/v1/health` (expected HTTP `200`, `database.status = "healthy"`).

---

## 4. Frontend Startup Instructions

### Development Server (Hot Reload + Proxy to Backend `:8000`)
```bash
cd frontend
npm run dev
# Windows PowerShell if ExecutionPolicy restricts npm.ps1:
# npm.cmd run dev
```
Access `http://localhost:5173/`. [vite.config.ts](../frontend/vite.config.ts) proxies `/api/*` (including `ws: true`) and `/health` to `http://127.0.0.1:8000`.

### Production Static Build & Typecheck
```bash
cd frontend
npm run build
```
Executes strict TypeScript compilation (`tsc`, `"strict": true`, zero `any`) followed by Vite optimization into `frontend/dist/`. In containerized production, [frontend/Dockerfile](../frontend/Dockerfile) compiles this bundle cleanly and serves it via unprivileged Nginx (`port 8080`) behind the TLS edge proxy.

---

## 5. Database Management Guide

### 5.1 Engine & Driver Rules
- ClinicFlow uses synchronous **SQLAlchemy 2.0** (`create_engine`) configured in [session.py](../backend/app/database/session.py):
  - **PostgreSQL 15+ (Staging/Production):** Standard URL `postgresql://<user>:<password>@<host>:5432/<db>` powered by `psycopg2-binary`, with `pool_size` and `max_overflow` driven by environment variables (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`) and `SELECT ... FOR UPDATE` row-level locking on daily `token_sequences`.
  - **SQLite (Local Development Only):** WAL journal mode (`PRAGMA journal_mode=WAL`), `busy_timeout=15000`, `PRAGMA foreign_keys=ON`, and `_sqlite_lock` serialization for counter writes.

### 5.2 Alembic Schema Migration Workflow (`AGENTS.md` Rule 2.2)
All schema changes MUST go through Alembic scripts in [backend/alembic/versions/](../backend/alembic/versions/):
- Check current applied revision: `alembic current`
- View migration history (`001` through `011`): `alembic history --verbose`
- Generate a new revision cleanly after ORM edits: `alembic revision --autogenerate -m "describe_change"` (verify both `upgrade()` and reversible `downgrade()` functions before committing!).
- Apply pending revisions safely after taking a backup: `alembic upgrade head`
- Roll back one revision cleanly: `alembic downgrade -1`

### 5.3 Clinic Configuration Management
- **Initial Provisioning (Staging / Production):** Always initialize clinic metadata, settings, RBAC roles, and first `OWNER` using [provision_owner.py](../backend/scripts/provision_owner.py) instead of dev seeding.
- **Post-Launch Clinic Configuration:** Clinic owners configure timings, working days, queue policies (`default_queue_ordering_policy`, `skipped_patient_return_policy`), appointment limits, language defaults (`en`/`hi`/`or`), TV layouts (`SINGLE_DOCTOR`, `TWO_DOCTORS`, `MULTI_COLUMN`), staff accounts, and notification channel toggles directly inside **Owner Dashboard → Screen 2: Clinic Settings**.
