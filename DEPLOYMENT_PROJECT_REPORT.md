# ClinicFlow Deployment Preparation — Project Inspection Report

**Inspection Date:** 2026-12-03  
**Target Deployment Stack Requested:** Vercel (Frontend) · Render (Backend) · PostgreSQL (Production Database) · GitHub (Private Repository)  
**Scope Notice:** Strict read-only inspection. Zero application code modified, zero packages installed/removed, zero database settings changed, zero secrets exposed, and zero deployments triggered.

---

## 1. Project Structure

| Component | Verified Path / Location | Details |
| :--- | :--- | :--- |
| **Root Project Directory** | `c:\Users\Pranab kumar jena\OneDrive\Desktop\ClinicFlow` | Decoupled monorepo containing `frontend/`, `backend/`, `docs/`, `nginx/`, `prototypes/`, `scripts/`, Compose files, and environment templates. |
| **Git Repository State** | `.git/` **not present** (`Test-Path .git` → `False`) | Workspace is **not yet initialized as a Git repository**. |
| **Frontend Folder** | `frontend/` | Standalone Vite + React + TypeScript SPA under `frontend/src/`, static assets in `frontend/public/`, E2E tests in `frontend/e2e/`. |
| **Backend Folder** | `backend/` | Modular monolith Python FastAPI application under `backend/app/`, Alembic migrations in `backend/alembic/`, ops scripts in `backend/scripts/`, Pytest suite in `backend/tests/`. |
| **Database Configuration** | `backend/app/core/config.py`, `backend/app/database/session.py`, `backend/alembic.ini`, `backend/alembic/env.py` | Synchronous SQLAlchemy 2 engine (`engine`, `SessionLocal`). `alembic.ini` defaults `sqlalchemy.url = sqlite:///./clinicflow.db`, which `alembic/env.py` overrides from `settings.DATABASE_URL` when unchanged. |
| **Main Application Entry Points** | **Frontend:** `frontend/index.html` → `frontend/src/main.tsx` → `frontend/src/App.tsx`<br>**Backend:** `backend/app/main.py` (`app = FastAPI(...)`) → `backend/app/api/v1/router.py` | Backend exposes `/health` at root and `/api/v1/*` API routes + `/api/v1/ws/queue` WebSocket endpoint. |
| **Existing Deployment Config Files** | `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `nginx/nginx.prod.conf`, `docker-compose.yml`, `docker-compose.staging.yml`, `docker-compose.prod.yml`, `.env.example`, `.env.development.example`, `.env.staging.example`, `.env.production.example` | Built for Docker + Nginx self-hosted/VM deployment. **No `vercel.json`, `frontend/vercel.json`, or `render.yaml` exists.** |

---

## 2. Technologies Identified

| Category | Verified Technology & Version | Evidence Source |
| :--- | :--- | :--- |
| **Frontend Framework** | **React `^18.2.0`** (`react`, `react-dom`) with Vite **`^5.4.2`** (`@vitejs/plugin-react@^4.3.1`), Tailwind CSS **`^3.4.1`**, TanStack Query **`^5.28.4`**, Axios **`^1.6.8`**, `i18next@^27.2.10` / `react-i18next@^18.0.3` | `frontend/package.json` |
| **Backend Framework** | **FastAPI** (`>=0.110.0` spec; `0.142.2` installed), **Pydantic** (`>=2.6.0` spec; `2.13.5` installed), **Uvicorn** (`uvicorn[standard]>=0.28.0`; `0.54.0` installed), **Gunicorn** (`>=22.0.0` in `requirements.txt`, not installed in global Python env) | `backend/requirements.txt`, Python package metadata |
| **Programming Languages** | **TypeScript `^5.4.2`** (`"strict": true`, `"noImplicitAny": true`)<br>**Python `3.14.7`** installed locally (`backend/Dockerfile` targets `python:3.11-slim`) | `frontend/tsconfig.json`, `frontend/package.json`, `python --version`, `backend/Dockerfile` |
| **Package Managers** | **Frontend:** `npm` (`11.19.0` installed locally with `Node v24.21.0`; `frontend/package-lock.json` present)<br>**Backend:** `pip` (`backend/requirements.txt`) | Local CLI checks, `frontend/package-lock.json`, `backend/requirements.txt` |
| **Database Type** | **Local Dev:** SQLite (WAL mode enabled via `PRAGMA journal_mode=WAL`)<br>**Staging / Production Target:** **PostgreSQL 15+** (`postgres:15-alpine` in Compose; `config.py` prohibits SQLite in `staging`/`production`) | `backend/app/core/config.py`, `backend/app/database/session.py`, `docker-compose.prod.yml` |
| **ORM & Migration Tool** | **SQLAlchemy `>=2.0.28`** (`2.0.54` installed, synchronous driver `psycopg2-binary>=2.9.9` required by `validate_settings`) & **Alembic `>=1.13.1`** (`1.20.1` installed, 11 revisions `001`–`011`) | `backend/requirements.txt`, `backend/app/core/config.py`, `backend/alembic/versions/` |
| **Authentication Method** | Cookie-based JWT (`python-jose[cryptography]>=3.3.0`, HS256) with **15-min** `access_token` (`HttpOnly`, `SameSite`, `Secure` cookie), **7-day** rotating `refresh_token` (`HttpOnly` cookie persisted in `refresh_tokens`), double-submit **`csrf_token` cookie + `X-CSRF-Token` header**, **Argon2id** (`argon2-cffi>=23.1.0`) hashing (legacy Bcrypt verification), optional TOTP MFA, zero `localStorage` tokens | `backend/app/api/v1/endpoints/auth.py`, `backend/app/core/config.py`, `frontend/src/services/api.ts` |

---

## 3. Deployment Requirements & Platform Compatibility Findings

### 3.1 Build, Install, Migrate & Start Commands

| Item | Verified Command / Path | Notes for Vercel / Render |
| :--- | :--- | :--- |
| **Frontend Build Command** | `npm run build` (runs `tsc && vite build`) | Root Directory on Vercel must be set to **`frontend`**. |
| **Frontend Output Directory** | `dist` (full repo path: `frontend/dist`) | Static SPA output (`index.html`, `assets/`, `sw.js`, `manifest.webmanifest`, `icons/`). |
| **Backend Install Command** | `pip install -r requirements.txt` | Root Directory on Render must be set to **`backend`**. Ensure `psycopg2-binary` compiles or installs cleanly on Render's Python runtime. |
| **Backend Start Command** | Existing Docker CMD: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips *` | On Render, bind port dynamically using `--port $PORT` (single worker `--workers 1` required — see Section 3.4). |
| **Database Migration Command** | `python -m alembic upgrade head` | Executed from `backend/` after PostgreSQL `DATABASE_URL` is configured and before serving production traffic. |
| **Config Validation Command** | `python -m app.core.config --validate` | Fails fast if production invariants (`ENVIRONMENT`, `SECRET_KEY`, `DATABASE_URL`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `CORS_ORIGINS`, `DEBUG`) are violated. |
| **First-Owner CLI Provisioning** | `python scripts/provision_owner.py --clinic-name ... --clinic-reg-no ... --clinic-phone ... --clinic-address ... --owner-name ... --owner-phone ... --owner-email ...` | Reads password from **`OWNER_INITIAL_PASSWORD`** env var or interactive prompt. Production has zero public default admin user. |

### 3.2 Required & Optional Environment Variables (Names Only)

> [!CAUTION]
> Variable **names** below are extracted from `.env`, `.env.*.example`, `backend/app/core/config.py`, `backend/scripts/provision_owner.py`, and `frontend/src/services/api.ts`. **No secret values are revealed.**

- **Backend Core & Runtime Validation (Required in Production):**
  - `ENVIRONMENT` (`production`)
  - `DEBUG` (`false`)
  - `LOG_LEVEL`
  - `CLINIC_NAME`
  - `CLINIC_TIMEZONE` (`Asia/Kolkata`)
  - `APP_TITLE`
  - `APP_VERSION`
  - `DATABASE_URL` (must be `postgresql://...`, not `sqlite://` or `asyncpg`, and must not contain weak dev passwords)
  - `DB_POOL_SIZE`
  - `DB_MAX_OVERFLOW`
  - `DB_ECHO` (`false`)
  - `SECRET_KEY` (non-default, length `>= 32` characters)
  - `ALGORITHM`
  - `ACCESS_TOKEN_EXPIRE_MINUTES` (`<= 15`)
  - `REFRESH_TOKEN_EXPIRE_DAYS`
  - `COOKIE_SECURE` (`true`)
  - `COOKIE_SAMESITE` (`strict` enforced by current `validate_settings`!)
  - `COOKIE_DOMAIN`
  - `CORS_ORIGINS` (explicit `https://` origin list, no `*`)
  - `BACKEND_HOST`
  - `BACKEND_PORT`
- **Backend Optional Security, Monitoring, Notifications & Provisioning:**
  - `CLINICFLOW_ENV_FILE`
  - `SENTRY_DSN`
  - `BACKUP_HMAC_KEY`
  - `BACKUP_ENCRYPTION_PASSPHRASE`
  - `OWNER_INITIAL_PASSWORD` (only during CLI first-owner provisioning)
  - `SMS_PROVIDER`, `SMS_API_KEY`, `SMS_SENDER_ID`
  - `EMAIL_PROVIDER`, `EMAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`
  - `WHATSAPP_PROVIDER`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`
  - (`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `BACKUP_RETENTION_DAILY`, `BACKUP_RETENTION_WEEKLY`, `BACKUP_RETENTION_MONTHLY` — used by Docker Compose & shell backup scripts)
- **Frontend Build-Time Environment Variable (Vercel):**
  - `VITE_API_URL`

### 3.3 API Base URL, Cookies & Cross-Origin Findings (Critical for Vercel + Render)

Inspection of `frontend/src/services/api.ts`, `backend/app/core/config.py`, and `backend/app/api/v1/endpoints/auth.py` revealed **four critical deployment blockers/incompatibilities** if deployed naively across `*.vercel.app` and `*.onrender.com`:

1. **`SameSite=Strict` Cookies Across Separate Domains (`*.vercel.app` vs `*.onrender.com`):**
   - `validate_settings()` in `backend/app/core/config.py` (lines 125–126) enforces `COOKIE_SAMESITE == 'strict'` and `COOKIE_SECURE == True` in `production`.
   - `frontend/src/services/api.ts` sets `withCredentials: true` and reads `csrf_token` from `document.cookie`.
   - Because `vercel.app` and `onrender.com` are different top-level sites (Public Suffix List eTLD+1), browsers reject or withhold `SameSite=Strict` cookies across cross-site requests and WebSockets, and `document.cookie` on Vercel cannot read a host-only `csrf_token` cookie scoped to `onrender.com`.
   - Furthermore, `_set_auth_cookies()` in `backend/app/api/v1/endpoints/auth.py` (lines 66–98) does not currently pass `domain=settings.COOKIE_DOMAIN` to `response.set_cookie(...)`, making issued cookies host-only unless frontend and backend share an effective origin (via proxy or unified custom domain + adjusted cookie policy).
2. **`fetchSystemHealth()` Requests `/health` Instead of `/api/v1/health`:**
   - `frontend/src/services/api.ts` (line 68) calls `apiClient.get('/health')`. While `backend/app/main.py` mounts `/health`, in single-origin/proxy mode Vercel must also know to route `/health` cleanly if `VITE_API_URL` is empty.
3. **Database URL Scheme (`postgres://` vs `postgresql://`):**
   - Managed PostgreSQL providers such as Render frequently supply `DATABASE_URL` starting with `postgres://...`. SQLAlchemy 2 requires `postgresql://...` (or `postgresql+psycopg2://...`). No automatic `postgres://` → `postgresql://` rewrite exists in `backend/app/core/config.py`.

### 3.4 WebSocket Requirements & Critical Gap Found

- **Endpoint:** `/api/v1/ws/queue` (`backend/app/api/v1/endpoints/queues.py`, lines 561–606), plus 30s `PING`/`PONG` heartbeat and full `QUEUE_SNAPSHOT` on connect.
- **Authentication:** Requires `access_token` **cookie** on the WebSocket handshake (or `Authorization: Bearer ...` header, though browser `new WebSocket()` cannot set custom `Authorization` headers).
- **Single-Worker Architecture Constraint:** `backend/app/websocket/manager.py` stores active sockets in-memory (`self.active_connections` Python dict per process). Scaling Render beyond **1 web worker/instance** without Redis Pub/Sub will cause broadcasts to miss clients connected to other workers.
- **Critical Frontend URL Finding (`frontend/src/services/queueApi.ts`, lines 405–411):**
  - `createQueueWebSocket()` constructs `wsUrl` directly from **`window.location.host`** (`${protocol}//${host}/api/v1/ws/queue?...`) rather than `import.meta.env.VITE_API_URL`.
  - When deployed on Vercel (`window.location.host` = Vercel frontend host), WebSockets will connect to Vercel instead of Render (and Vercel HTTP rewrites do **not** reliably proxy persistent long-lived WebSockets to an external Render backend).

### 3.5 File Upload & Storage Requirements

- **User/Media File Uploads:** **None.** Zero `UploadFile`, multipart image upload endpoints, or media storage buckets exist in `backend/app/api/v1/endpoints/`.
- **Prescription Output:** Printable prescriptions (`PrintablePrescriptionModal.tsx`) render directly in the browser for printing/save-as-PDF; `reportlab>=4.1.0` is listed in `backend/requirements.txt` without server-side persistent file writes.
- **Ephemeral Filesystem Caveat on Render:** Render Web Service local container storage is ephemeral. Local SQLite (`clinicflow.db`) and local `backups/` files (`backend/scripts/backup_restore.py`, `postgres_backup.sh`) will not persist across Render deploys/restarts — PostgreSQL must hold all application data, and automated backups must target external/managed storage or Render Managed Postgres backups.

---

## 4. GitHub Private Repository Safety Audit

### 4.1 Existing `.gitignore` Analysis (`c:\Users\Pranab kumar jena\OneDrive\Desktop\ClinicFlow\.gitignore`)

- **Present & Covered:**
  - `.env`, `.env.local`, `.env.staging`, `.env.production`
  - `*.sqlite`, `*.sqlite3`, `*.db`
  - `venv/`, `.venv/`, `ENV/`, `__pycache__/`, `.pytest_cache/`, `dist/`, `build/`
  - `node_modules/`, `test-results/`, `playwright-report/`, `*.log`, `backups/`, `nginx/certs/`
- **Gaps Identified in `.gitignore` (Not Covered Today):**
  - `*.db-wal` and `*.db-shm` (SQLite WAL journal/shared-memory files currently exist on disk and are **not ignored**!)
  - `.vite/` (root `.vite/` cache directory exists and is **not ignored**!)
  - Other custom `.env.*` variants (e.g., `.env.development` or `.env.vercel`, though `.env.*.example` templates **should** remain tracked).

### 4.2 Files Detected On Disk & Commit Classification

| File / Directory on Disk | Category | GitHub Action Required |
| :--- | :--- | :--- |
| `.env` (`882` bytes) | Secret-bearing local env file | **MUST NOT BE COMMITTED** (already covered by `.gitignore`) |
| `clinicflow.db`, `backend/clinicflow.db`, `backend/tests/clinicflow_pytest.db` | Local / test SQLite databases | **MUST NOT BE COMMITTED** (covered by `*.db`) |
| `backend/clinicflow.db-wal`, `backend/clinicflow.db-shm` | SQLite WAL state files | **MUST NOT BE COMMITTED — NOT IGNORED BY CURRENT `.gitignore`!** |
| `.vite/`, `.pytest_cache/`, `frontend/dist/`, `frontend/test-results/` | Build / test caches & artifacts | **MUST NOT BE COMMITTED** (`.vite/` not covered by current `.gitignore`) |
| `backend/venv/`, `frontend/node_modules/` | Local virtual env & npm dependencies | **MUST NOT BE COMMITTED** (covered by `.gitignore`) |
| `package-lock.json` (root, `89` bytes, empty packages) | Stray empty root lockfile | Review before commit (real lockfile is `frontend/package-lock.json`, which **should** be committed) |
| `.env.example`, `.env.development.example`, `.env.staging.example`, `.env.production.example` | Sanitized placeholder templates | **SAFE TO COMMIT** (verified placeholder strings only) |
| `backend/`, `frontend/src/`, `frontend/public/`, `docs/`, `nginx/`, `scripts/`, `README.md`, `AGENTS.md`, `docker-compose*.yml` | Source code & configuration | **SHOULD BE COMMITTED** to private GitHub repo |

---

## 5. Unknown or Unverified Details (Honest Classification)

| Item | Classification | Explanation |
| :--- | :--- | :--- |
| **PostgreSQL Runtime Compatibility on Live Render DB** | **UNVERIFIED** | Schema & Alembic `001`–`011` were tested locally on SQLite; live Render PostgreSQL connection, SSL requirements (`?sslmode=require`), and `psycopg2-binary` driver behavior on Render have not been executed yet. |
| **Render Python Version Behavior** | **UNSPECIFIED** | Local workstation runs Python `3.14.7`, `backend/Dockerfile` specifies `python:3.11-slim`, and no `runtime.txt` / `.python-version` file exists to pin Python version on Render native Python builds (without Docker). |
| **Custom Domain Architecture (Same-Site vs Cross-Site)** | **UNKNOWN / UNDECIDED** | Whether Vercel + Render will sit under a shared parent domain (e.g., `clinic.example.com` + `api.clinic.example.com` vs default `*.vercel.app` + `*.onrender.com`) determines how `COOKIE_SAMESITE`, `COOKIE_DOMAIN`, CORS, and WebSocket URLs must be configured/adapted before deployment. |
| **Render Plan WebSocket & Timeout Limits** | **UNVERIFIED** | Free-tier Render services spin down after inactivity (breaking Persistent Waiting Room TV WebSockets and delaying first token calls); target paid/always-on Render tier has not been specified. |
| **External Notification & Monitoring Credentials** | **UNCONFIGURED** | `SENTRY_DSN`, SMS, SMTP Email, and WhatsApp provider accounts/keys are not provisioned. |
| **Docker Compose Local Runtime Execution** | **NOT VERIFIED LOCALLY** | Docker CLI is absent on the local Windows machine; relevant mainly only if deploying Render as a Docker web service rather than native Python runtime. |

---

## 6. Readiness Summary Before Next Authorization Step

- **Safe for GitHub Push After Fixing `.gitignore`:** Do **not** initialize/push to GitHub until `*.db-wal`, `*.db-shm`, and `.vite/` are added to `.gitignore` and verified via `git status` so local SQLite state never leaks into repository history.
- **Required Architectural Decision / Adaptation Before Vercel + Render Deploy:** Because of `COOKIE_SAMESITE=strict` (`backend/app/core/config.py`), host-only cookie setting (`auth.py`), and `window.location.host` WebSocket URL construction (`frontend/src/services/queueApi.ts`), deploying Frontend on Vercel (`*.vercel.app`) and Backend on Render (`*.onrender.com`) requires deciding on custom domain / cookie scoping (`COOKIE_SAMESITE` + `COOKIE_DOMAIN`) and updating `createQueueWebSocket` to target the Render backend `wss://` origin (or hosting unified domain routing).

**Awaiting user review and explicit authorization before making any repository edits or platform configurations.**
