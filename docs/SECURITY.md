# Security Architecture & Data Protection
## ClinicFlow — Healthcare Security & Privacy Controls

**Document Version:** 1.0.0  
**Standards:** OWASP Top 10 (2021/2025), DISHA / HIPAA Security Rules  
**Date:** November 2026

---

## 1. Threat Model & Security Objectives

In an ambulatory medical clinic handling over 100 patients daily and 10+ doctors:
1. **Confidentiality:** Zero unauthorized exposure of Protected Health Information (PHI) or Personally Identifiable Information (PII).
2. **Integrity:** Zero tampering or falsification of clinical notes, diagnoses, or prescriptions.
3. **Availability:** Resilience of the real-time queue under network flakiness, traffic spikes, and reconnection bursts.
4. **Accountability:** Non-repudiation of clinical actions through immutable audit logging.

---

## 2. Authentication & Session Governance

### 2.1 The Zero-LocalStorage Rule
> [!CAUTION]
> In accordance with the project's absolute rules, auth tokens **MUST NEVER** be stored in `localStorage`, `sessionStorage`, or JavaScript global variables. Cross-Site Scripting (XSS) can immediately read `localStorage`.

### 2.2 Secure Cookie Token Exchange Architecture
ClinicFlow uses a dual-token system using strict browser cookie attributes:
- **`access_token` Cookie:**
  - Algorithm: HMAC-SHA256 (HS256) or EdDSA / RS256 with 2048-bit keys.
  - Expiry: 15 minutes.
  - Attributes: `HttpOnly; Secure; SameSite=Strict; Path=/api`.
  - Content: User ID (`sub`), Role (`role`), Clinic ID (`clinic_id`), Session ID (`sid`).
- **`refresh_token` Cookie:**
  - Expiry: 7 days.
  - Attributes: `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth/refresh`.
  - Stored hashed in the database with rotation on every refresh (preventing reuse attacks).
- **Anti-CSRF Protection:**
  - Because `SameSite=Strict` prevents cross-site cookie transmission in modern browsers, CSRF risk is largely mitigated. Additionally, mutating endpoints require an `X-Requested-With: XMLHttpRequest` custom header or standard JSON Content-Type, triggering browser pre-flight checks (`OPTIONS`).

### 2.3 Password Security & Hashing
- Passwords are encrypted exclusively using **Argon2id** (`argon2-cffi`) adhering to Rule 2.1:
  - Memory cost: 64 MB (`m=65536`)
  - Time cost: 3 iterations (`t=3`)
  - Parallelism: 4 threads (`p=4`)
  - Output hash format: `$argon2id$v=19$m=65536,t=3,p=4$...`
- Backwards-compatible verification supports existing salted bcrypt (`$2b$`) fixtures.
- Rate limiting: Sliding-window rate limiter tracks failed login attempts by account/IP key (`login_rate_limiter`). A maximum of 5 failed attempts per 15-minute window is permitted before a temporary lockout (`HTTP 429 Too Many Requests`).

### 2.4 CSRF Double-Submit Protection for Cookie Sessions
- Authenticated browser sessions transmit tokens exclusively in `HttpOnly` cookies (`access_token`, `refresh_token`).
- To prevent Cross-Site Request Forgery (CSRF) on state-changing operations (`POST`, `PUT`, `PATCH`, `DELETE`), the server sets a high-entropy `csrf_token` cookie on login/refresh.
- The client frontend reads this value and echoes it in the request header `X-CSRF-Token`.
- The FastAPI dependency `validate_csrf` validates that the header matches the cookie via constant-time comparison (`hmac.compare_digest`).

---

## 3. Authorization Matrix (RBAC & ABAC)

| Resource / Action | `OWNER` | `DOCTOR` | `RECEPTIONIST` | `NURSE` | `PATIENT` | `TV_DISPLAY` | `SYSTEM_ADMIN` |
|---|---|---|---|---|---|---|---|
| User Account Status (Activate/Deactivate) | **YES** | NO | NO | NO | NO | NO | **YES** |
| Create Staff Account | **YES** | NO | NO | NO | NO | NO | **YES** |
| View System Audit Logs | **YES** | NO | NO | NO | NO | NO | **YES** |
| Register Walk-in Patient | **YES** | NO | **YES** | NO | NO | NO | NO |
| Self-Register Patient Portal | NO | NO | NO | NO | **YES** | NO | NO |
| Book Online Appointment | NO | NO | **YES** | NO | **YES** (Own) | NO | NO |
| Issue Walk-in Queue Token | **YES** | **YES** | **YES** | NO | NO | NO | NO |
| Call Queue Token | NO | **YES** (Cabin) | NO | NO | NO | NO | NO |
| Record Patient Vitals | NO | **YES** | NO | **YES** | NO | NO | NO |
| View Patient Demographics (MPI) | **YES** | **YES** | **YES** | **YES** | **YES** (Own) | NO (403) | **YES** |
| Access Clinical Notes (EMR) | **NO (BLOCKED)** | **YES** (Assigned) | **NO (BLOCKED)** | NO | NO (Portal Rx) | NO (403) | **NO (BLOCKED)** |
| Write Consultation & Diagnosis | NO | **YES** | NO | NO | NO | NO | NO |
| Issue Digital Prescription | NO | **YES** | NO | NO | NO | NO | NO |
| View Real-time TV Queue Board | **YES** | **YES** | **YES** | **YES** | **YES** | **YES** (Public) | **YES** |
| Manage Clinic & Doctors | **YES** | NO | NO | NO | NO | NO |
| View System Audit Logs | **YES** | NO | NO | NO | NO | NO |
| Register Walk-in Patient | **YES** | **YES** | **YES** | NO | NO | NO |
| Book Online Appointment | **YES** | NO | **YES** | NO | **YES** (Own) | NO |
| Check-in Patient & Issue Token | **YES** | NO | **YES** | NO | NO | NO |
| Call Queue Token | **YES** | **YES** (Own Queue)| NO | NO | NO | NO |
| Record Patient Vitals | **YES** | **YES** | NO | **YES** | NO | NO |
| View Patient Demographics | **YES** | **YES** | **YES** | **YES** | **YES** (Own) | Masked Only |
| View Clinical Notes (EMR) | **YES** | **YES** (Assigned) | **NO (BLOCKED)**| NO | **YES** (Own) | NO |
| Write Consultation & Diagnosis| NO | **YES** | NO | NO | NO | NO |
| Issue Digital Prescription | NO | **YES** | NO | NO | NO | NO |
| View Real-time TV Queue Board | **YES** | **YES** | **YES** | **YES** | **YES** | **YES** (Public) |

---

## 4. Protected Health Information (PHI) Protection

1. **Receptionist Masking:** Receptionists handle registration and billing. They cannot view medical diagnoses, symptoms, or doctor consultation notes.
2. **Public Display Masking:** The waiting room TV display and public queue tracking endpoints never broadcast full patient names. Names are masked (e.g., `P*** K***`) or identified strictly by token number (e.g., `DR1-014`).
3. **Immutability of Finalized Records:** Once a doctor clicks "Finalize Consultation", the consultation record is permanently marked `is_finalized = true`. No API endpoint allows modifying finalized clinical notes. Any necessary correction must be appended as an addendum.

---

## 5. Audit Logging Architecture

Every event involving PHI access or state modification triggers an asynchronous, transactional audit entry:
```python
# app/domain/audit/service.py
class AuditService:
    async def log_event(
        self,
        db: AsyncSession,
        clinic_id: UUID,
        user_id: Optional[UUID],
        user_role: str,
        client_ip: str,
        action: str,          # e.g., "PHI_ACCESS", "TOKEN_CALLED", "RX_ISSUED"
        resource_type: str,   # e.g., "Patient", "Consultation"
        resource_id: str,
        details: dict
    ) -> None:
        # Inserts into immutable audit_logs table
        ...
```
Logs are append-only. No user (including `OWNER`) can update or delete records from the `audit_logs` table.

---

## 6. Infrastructure & Transport Hardening

- **TLS 1.3 Encryption:** Enforced across all external endpoints.
- **Content Security Policy (CSP):**
  ```http
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' wss: ws:; font-src 'self'; frame-ancestors 'none';
  ```
- **HTTP Security Headers:**
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  - `Referrer-Policy: strict-origin-when-cross-origin`
- **Rate Limiting:** Sliding-window rate limiting on all public authentication and booking routes (`login_rate_limiter`: 5/15min per account, `reset_rate_limiter`: 5/15min per account, `ip_rate_limiter`: 20/15min per client IP).

---

## 7. Independent Pre-Deployment Security Audit (2026-12-02)

### 7.1 20-Domain Security Coverage & Authorization Matrix

| # | Security Audit Domain | Verification Scope & Result | Key Controls / Files |
| :--- | :--- | :--- | :--- |
| 1 | Authentication security | **Hardened & Verified** | Argon2id (`time=3, memory=64MB`), JWT `access` (15m) + persisted SHA-256 `refresh_tokens`, RFC 6238 TOTP MFA (`backend/app/core/security.py`, `backend/app/api/v1/endpoints/auth.py`) |
| 2 | Broken access control | **Fixed & Verified** | Fixed BOLA/IDOR in consultation-by-token (`consultation_service.py`) and cross-clinic queries (`tv_displays.py`, `queues.py`, `doctors.py`, `auth.py`) |
| 3 | Role permission bypass | **Hardened & Verified** | `RequireRole` + `check_clinical_records_access` server-side dependencies across all routes |
| 4 | Patient record access isolation | **Verified (`403`)** | Patients blocked from viewing other patients' profiles, appointments, consultations, and notifications (`patient_id` / `user_id` ownership checks) |
| 5 | Doctor queue access isolation | **Verified (`403`)** | Doctors restricted to their own queues (`doctor_id == user_doctor.id`) unless `OWNER`/`SYSTEM_ADMIN` |
| 6 | SQL injection | **Verified Safe** | Parameterized SQLAlchemy ORM queries + Pydantic schemas; SQLi payloads rejected cleanly with `401`/`404`/`422` without query execution (`test_security_audit.py`) |
| 7 | XSS | **Verified Safe** | React auto-escaping (`0` `dangerouslySetInnerHTML` usages), API JSON Content-Type, `X-Content-Type-Options: nosniff`, `Permissions-Policy` |
| 8 | CSRF | **Fixed & Verified** | `COOKIE_SAMESITE="strict"` default + global ASGI `SecurityHeadersAndCSRFMiddleware` double-submit `X-CSRF-Token` validation on cookie-authenticated mutations (`main.py`) |
| 9 | Session security | **Fixed & Verified** | Persistent `refresh_tokens` table (Alembic `011`), single-use rotation (`replaced_by_jti`), reuse-attack family revocation, logout revocation, immediate deactivation revocation (`auth.py`) |
| 10 | Password storage | **Verified** | Argon2id hashes (`$argon2id$`) with legacy Bcrypt verification; plaintext never logged or returned |
| 11 | Rate limiting | **Hardened & Verified** | Per-account (`login_rate_limiter`, `reset_rate_limiter`) + per-IP (`ip_rate_limiter`) sliding windows with stale-key eviction (`rate_limiter.py`) |
| 12 | File upload validation | **N/A (Not Implemented)** | No `UploadFile` / multipart upload routes exist in `backend/app/`. Future file uploads require MIME/magic-byte validation, max size cap, sanitized object keys, and AV scanning |
| 13 | Sensitive information exposure | **Verified** | `/api/v1/tv-displays/live`, WebSocket `tv`/`patient` frames, and Owner exports omit diagnoses, clinical notes, prescriptions, phone numbers, and addresses (`S*** P***` masking) |
| 14 | API authorization | **Verified** | All private APIs require `HttpOnly` cookie or `Bearer` JWT + active account check |
| 15 | WebSocket authorization | **Fixed & Verified** | `/api/v1/ws/queue` enforces JWT handshake auth (`1008 Policy Violation` if missing/invalid), active user status, channel role allowlist (`_WS_CHANNEL_ROLES`), and clinic scope (`queues.py`) |
| 16 | Audit log integrity | **Hardened & Verified** | Recursive nested secret/password/token/OTP redaction (`_sanitize_audit_value` in `audit.py`), append-only ORM table, no update/delete endpoints |
| 17 | Secret management | **Hardened & Verified** | Startup check blocks default dev `SECRET_KEY` in `production`/`staging` (`config.py`); CSV formula neutralization (`_safe_csv_cell` in `owner_service.py`) |
| 18 | Database security | **Verified** | Foreign keys enforced (`PRAGMA foreign_keys=ON` + `ON DELETE RESTRICT`), parameterized queries, Alembic-only migrations (`001`–`011`) |
| 19 | Backup security | **Implemented & Verified** | WAL-quiesced `sqlite3` Online Backup API + SHA-256 + optional HMAC-SHA256 verification (`backend/scripts/backup_restore.py`, `test_backup_recovery.py`) |
| 20 | Error message information leakage | **Verified** | Standardized error envelopes (`exceptions.py`), no stack traces, SQL statements, or internal keys leaked in 4xx/5xx responses |

### 7.2 Findings & Remediations

| Severity | Finding | Remediation Implemented |
| :--- | :--- | :--- |
| **Critical** | `get_consultation_by_token` allowed unverified `PATIENT` cross-patient reads and skipped `DOCTOR` ownership when `doc` resolved `None`. | Enforced strict `PATIENT` `c.patient.user_id == current_user.id` check, required linked `Doctor` profile, and restricted doctors from reading another doctor's unfinalized drafts (`consultation_service.py`). |
| **High** | `/api/v1/ws/queue` accepted unauthenticated connections and arbitrary channel subscriptions (`?channel=doctor`/`tv` without role verification). | Enforced JWT/cookie auth on WS accept/reject (`1008`), role-channel allowlists (`_WS_CHANNEL_ROLES`), and clinic isolation (`queues.py`). |
| **High** | Cross-clinic IDOR possible via `clinic_id` query overrides on `tv_displays`, `queues`, `doctors`, and staff status updates. | Added explicit `clinic_id != current_user.clinic_id` `403` enforcement unless `SYSTEM_ADMIN`. |
| **High** | Refresh tokens lacked DB persistence/rotation, logout/deactivation left JWTs reusable until expiry, password-reset JWT used `type="access"`, and MFA verification checked length only (`len == 6`). | Added `refresh_tokens` table (migration `011`), token rotation + reuse-family revocation, active deactivation revocation, dedicated `type="password_reset"` token claim, and real RFC 6238 TOTP (`auth.py`, `security.py`). |
| **High** | `COOKIE_SAMESITE` defaulted to `"lax"` and global CSRF enforcement was only wired selectively. | Changed default `COOKIE_SAMESITE="strict"` and enforced double-submit `X-CSRF-Token` globally via pure ASGI `SecurityHeadersAndCSRFMiddleware` (`main.py`). |
| **Medium** | Public `GET /api/v1/prescriptions/verify/{rx}` defaulted `is_valid_sig=True` when `sig` omitted; CSV export lacked formula prefix escaping; audit log redaction was shallow; missing per-IP brute-force limiter & security response headers; read-only queue GET mutated `TokenSequence`; concurrent SQLite bookings raced without `_sqlite_lock`. | Required >=12-char HMAC signature match (`prescriptions.py`), added `_safe_csv_cell` (`owner_service.py`), recursive `_sanitize_audit_value` (`audit.py`), `ip_rate_limiter`, ASGI security/no-store headers (`main.py`), read-only snapshot (`queue_service.py`), and shared `_sqlite_lock` (`appointment_service.py`). |
| **Low (Open / Accepted Architectural Risks)** | Legacy `backend/app/api/v1/endpoints/rbac_demo.py` remains mounted (`POST /queue/tokens` stub behind `RequireRole` + `validate_csrf`); rate limiters are process-local in-memory (`SlidingWindowRateLimiter`); `COOKIE_SECURE=false` in local dev `.env`; TOTP `mfa_secret` relies on DB encryption-at-rest rather than application-level KMS envelope encryption. | Documented deployment hardening checklist below; multi-worker production requires Redis-backed rate limits & pub/sub plus TLS (`COOKIE_SECURE=true`) + non-default `SECRET_KEY`. |

---

## 8. Backup Security & Database Recovery Procedures

ClinicFlow includes an automated backup, cryptographic verification, and atomic restoration utility at `backend/scripts/backup_restore.py`, verified by `backend/tests/test_backup_recovery.py`.

1. **Create Verified Point-in-Time Snapshot:**
   ```bash
   python backend/scripts/backup_restore.py backup \
     --source backend/clinicflow.db \
     --output-dir backups/
   ```
   - Uses SQLite Online Backup API (`sqlite3.Connection.backup`) to quiesce WAL journal pages cleanly without copying inconsistent live `-wal` files.
   - Generates `<label>_<timestamp>.db`, `.sha256` sidecar, and `.manifest.json` (with `size_bytes`, UTC/IST timestamps, row counts across core clinical & audit tables, and optional `BACKUP_HMAC_KEY` HMAC-SHA256 signature), restricting POSIX file modes (`0600`).
2. **Verify Backup Integrity Before Restore:**
   ```bash
   python backend/scripts/backup_restore.py verify --backup backups/<snapshot>.db
   ```
   - Validates SHA-256 + optional HMAC-SHA256 signature (`hmac.compare_digest`), then executes `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.
3. **Atomic Restoration (Human-Approved):**
   ```bash
   python backend/scripts/backup_restore.py restore \
     --backup backups/<snapshot>.db \
     --target backend/clinicflow.db \
     --confirm-overwrite
   ```
   - Refuses to overwrite an existing database unless `--confirm-overwrite` is explicitly passed.
   - Captures a safety pre-restore snapshot (`*.pre_restore_<timestamp>.bak`), restores into a staging file, removes stale `-wal`/`-shm` sidecars, replaces the target atomically (`os.replace`), and verifies post-restore `PRAGMA integrity_check` + `PRAGMA foreign_key_check`.
4. **PostgreSQL Production Backup Procedure:**
   - Staging/production PostgreSQL deployments must run `pg_dump --format=custom --no-owner` to encrypted off-host object storage (`AES-256` KMS) and test restoration periodically via `pg_restore --single-transaction --clean` followed by schema migration check (`alembic current`).

---

## 9. Scope & Disclaimer

This security review reflects automated and manual pre-deployment code/architecture verification against ClinicFlow's local workspace and test harness. It does **not** constitute legal regulatory compliance certification (e.g., HIPAA, DISHA, GDPR) or an independent third-party penetration test / SOC 2 accreditation. Production deployment requires infrastructure TLS termination, secret rotation via a managed vault, PostgreSQL managed backups, and human approval.


