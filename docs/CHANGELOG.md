# Changelog
All notable changes to the **ClinicFlow** project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### [1.0.0-rc1] - 2026-12-03
#### Added (Complete Handover Documentation & Release-Readiness Package)
- **Finalized Handover & Operational Documentation (`README.md`, `docs/`)**:
  - Updated [README.md](../README.md) with accurate stack summary, quickstart instructions, full 20-deliverable handover index, and strict 6-gate release-readiness summary.
  - Added [Installation & Operations Guide](INSTALLATION_AND_OPERATIONS.md), [Backup & Recovery Guide](BACKUP_AND_RECOVERY.md), [Troubleshooting Guide](TROUBLESHOOTING.md), [Known Limitations](KNOWN_LIMITATIONS.md), and [Release Notes & Readiness Checklist](RELEASE_NOTES.md).
  - Added role-specific manuals: [Receptionist Manual](USER_MANUAL_RECEPTIONIST.md), [Doctor Manual](USER_MANUAL_DOCTOR.md), [Owner Manual](USER_MANUAL_OWNER.md), [Patient Guide](USER_GUIDE_PATIENT.md), and [Waiting Room TV Setup](WAITING_ROOM_TV_SETUP.md).
  - Synchronized [System Architecture](ARCHITECTURE.md), [Database Design & ERD](DATABASE_DESIGN.md) (`28` tables across migrations `001`–`011`), and [API Documentation](API_DOCUMENTATION.md) (`/auth/session`).

### [0.18.0] - 2026-12-03
#### Added & Hardened (Production Deployment Readiness Package — Manual Approval Gate Preserved)
- **Strict Multi-Environment Validation, Structured Logging & Error Monitoring (`backend/app/core/{config.py,logging.py}`, `backend/app/main.py`, `.env.{development,staging,production}.example`)**:
  - Created explicit templates for `development`, `staging`, and `production` environments and enforced fail-fast validation (`validate_settings`) blocking default dev `SECRET_KEY`, short keys, SQLite/dev DB passwords, HTTP cookies/CORS, or `DEBUG=true` in staging/production.
  - Added UTC JSON structured request logging with `X-Request-ID`, sanitized unhandled HTTP 500 error responses (zero stack trace leakage), optional env-driven `SENTRY_DSN` initialization, and disabled public OpenAPI `/docs` in production.
- **Containerization & TLS Reverse Proxy (`backend/requirements.txt`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `nginx/nginx.prod.conf`, `docker-compose*.yml`)**:
  - Added `psycopg2-binary` and `gunicorn`, updated `backend/Dockerfile` healthcheck to `/api/v1/health` with `--proxy-headers`, added unprivileged `frontend/Dockerfile` + `frontend/nginx.conf`, and created `nginx/nginx.prod.conf` (HTTPS TLS 1.2/1.3, HSTS, CSP, rate-limit zones, secure `wss://` upgrade forwarding).
  - Hardened `docker-compose.staging.yml` and `docker-compose.prod.yml` so PostgreSQL and FastAPI sit strictly on internal bridge networks with zero published host ports.
- **Safe First-Owner Provisioning & Automated Encrypted Backups (`backend/scripts/{provision_owner.py,postgres_backup.sh,postgres_restore.sh}`)**:
  - Built interactive/env-gated first-owner provisioning enforcing passphrase complexity, blocking dev/default passwords and duplicate overwrites, and recording `INITIAL_OWNER_PROVISIONED` audit events.
  - Added automated AES-256 encrypted PostgreSQL backup + SHA-256 checksum + retention pruning (`postgres_backup.sh`) and verified atomic restore (`postgres_restore.sh --confirm-restore`).
- **Verification & Documentation (`backend/tests/test_production_readiness.py`, `docs/DEPLOYMENT.md`)**:
  - Updated [DEPLOYMENT.md](DEPLOYMENT.md) with architecture, env separation, migration, first-owner setup, backup/restore, explicit approval commands, and rollback plan; verified via `test_production_readiness.py`.

### [0.17.0] - 2026-12-03
#### Fixed (Doctor Dashboard & Live Browser QA Defect Remediation)
- **Doctor Dashboard Infinite Render & WebSocket Churn Fix (`frontend/src/doctor/DoctorDashboard.tsx`, `DoctorQueueConsole.tsx`, `PatientConsultationScreen.tsx`, `PrintablePrescriptionModal.tsx`)**:
  - Memoized `handleSelectDoctor`, `handleBackToQueue`, and `handleConsultationFinalized` in `DoctorDashboard.tsx` and stabilized `loadQueueAndProfile` via `onSelectDoctorRef` in `DoctorQueueConsole.tsx` so queue/profile updates no longer trigger an infinite re-render/fetch loop.
  - Stabilized the Doctor WebSocket effect (`currentUser?.clinic_id` instead of `'default'` and removed `snapshot?.waiting_queue` dependency) to prevent continuous socket reconnects.
  - Added patient/consultation `key` isolation on `<PatientConsultationScreen />` to prevent cross-patient stale form fields and added horizontal scroll wrapping (`overflow-x-auto`) on `PrintablePrescriptionModal.tsx`'s 7-column medication table for Android viewports.
- **API Error Envelope & React 422 Safety Fix (`backend/app/main.py`, `frontend/src/services/api.ts`, portal dashboards)**:
  - Updated `clinicflow_exception_handler` and ASGI CSRF middleware error responses in `backend/app/main.py` to populate `message` with the real error text instead of defaulting `"Operation completed successfully"` when `success=False`.
  - Added shared `extractApiErrorMessage()` and `formatCabinLabel()` helpers in `frontend/src/services/api.ts` to format FastAPI Pydantic 422 detail arrays safely without React runtime crashes and fix duplicate `"Cabin Cabin 101"` labels in `DoctorQueueConsole.tsx`, `TodayPatientList.tsx`, and `WaitingRoomTV.tsx`.
- **Clean Session Endpoint & Zero Console Error Polling (`backend/app/api/v1/endpoints/auth.py`, `frontend/src/services/authApi.ts`, `NotificationCenter.tsx`)**:
  - Added `GET /api/v1/auth/session` returning HTTP `200` `{authenticated, user}` (keeping `/api/v1/auth/me` strictly `401`) and wired `NotificationCenter.tsx` to skip polling for unauthenticated visitors and `TV_DISPLAY` sessions, eliminating unauthenticated `401` and TV `403` console noise.
- **Test Database Isolation & Clean Dev Seed (`backend/tests/conftest.py`, `backend/clinicflow.db`)**:
  - Isolated Pytest onto dedicated `backend/tests/clinicflow_pytest.db` seeded via `seed_database(session)` so automated test runs never pollute `backend/clinicflow.db` or mutate seeded doctor credentials (`+919800000001`).

### [0.16.0] - 2026-12-02
#### Security Audit, Performance Engineering, & Database Recovery
- **Authorization, IDOR & WebSocket Hardening (`backend/app/services/consultation_service.py`, `backend/app/api/v1/endpoints/{queues.py,tv_displays.py,doctors.py,auth.py,prescriptions.py}`)**:
  - Fixed consultation-by-token BOLA/IDOR by enforcing `PATIENT` `user_id` ownership and `DOCTOR` author isolation on unfinalized drafts.
  - Enforced JWT/`HttpOnly` cookie authentication, active-user validation, channel role allowlists (`_WS_CHANNEL_ROLES`), and clinic scope on WebSocket `/api/v1/ws/queue` (`1008 Policy Violation` on violation).
  - Enforced strict cross-clinic `403` isolation across `tv_displays`, `queues`, `doctors`, and staff status routes.
  - Required verified `>=12`-char HMAC signatures on `/api/v1/prescriptions/verify/{rx_number}` instead of defaulting unsigned requests to valid.
- **Session Lifecycle, RFC 6238 TOTP MFA, CSRF & Security Headers (`backend/alembic/versions/011_refresh_tokens_and_mfa.py`, `backend/app/models/auth.py`, `backend/app/core/{security.py,config.py,rate_limiter.py}`, `backend/app/main.py`)**:
  - Added Alembic migration `011` (`refresh_tokens` table + `users.mfa_enabled`/`mfa_secret`), persistent single-use refresh token rotation (`replaced_by_jti`), reuse-attack family revocation, immediate deactivation/logout token revocation, dedicated `type="password_reset"` token scope, and real RFC 6238 TOTP verification.
  - Set `COOKIE_SAMESITE="strict"` default, added global ASGI `SecurityHeadersAndCSRFMiddleware` (double-submit `X-CSRF-Token`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `/api/*` `Cache-Control: no-store`), restricted CORS methods/headers, added startup non-default `SECRET_KEY` check for staging/production, per-IP brute-force rate limiting, CSV formula escaping (`owner_service.py`), and nested audit secret redaction (`audit.py`).
- **Concurrency & Performance Fixes (`backend/app/services/{appointment_service.py,notification_service.py,queue_service.py}`, `backend/app/database/session.py`, `backend/app/main.py`)**:
  - Fixed SQLite write race in `AppointmentService.book_appointment` using `queue_service._sqlite_lock`, consolidated booking/audit/notification into a single atomic DB commit, enabled SQLite WAL + connection pool sizing, made read-only queue snapshot queries side-effect free, and added lifespan mapper/pool warmup.
- **Backup & Recovery (`backend/scripts/backup_restore.py`, `backend/tests/test_backup_recovery.py`)**:
  - Implemented SQLite Online Backup API snapshot creation with SHA-256 + optional HMAC-SHA256 verification, tamper rejection, overwrite confirmation guard, pre-restore snapshot preservation, and post-restore integrity + foreign-key verification.
- **Verification & Reports**:
  - Added `backend/tests/test_security_audit.py` and `backend/tests/test_backup_recovery.py`; verified **123/123 Backend Pytest**, **21/21 Frontend Vitest**, clean **`tsc && vite build`**, and **5/5 Playwright Chromium E2E**.
  - Executed 200-session / 10-doctor / 6-TV-WS / 130-patient acceptance benchmark and published measured results + caveats in [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md), [SECURITY.md](SECURITY.md), and [TESTING.md](TESTING.md).

### [0.15.0] - 2026-12-01
#### Added & Fixed (Senior QA Functional + Edge-Case Testing & Defect Remediation)
- **Comprehensive QA Edge-Case & Real-Browser Playwright Suites (`backend/tests/test_qa_edge_cases.py`, `frontend/e2e/clinicflow.spec.ts`, `frontend/playwright.config.ts`)**:
  - Added backend Pytest QA suite covering duplicate patient registration & MPI matching, double booking & invalid appointment dates, 12-thread simultaneous token generation concurrency, doctor unavailable/leave/cancellation/no-show/skipped-token lifecycles, database outage `503` handling, invalid/expired/deactivated sessions, RBAC/ABAC/CSRF isolation, and Pydantic `422` schema validation.
  - Added 5-spec Chromium Playwright E2E suite testing PWA manifest/icons/`sw.js` offline safeguards, unauthorized API rejection, Workflow 1 patient registration -> booking (including offline rejection) -> check-in -> live tracker -> notifications delivery status, dual-context Workflows 2 & 3 across Receptionist, Waiting Room TV (live WebSocket + offline/reconnect recovery), and Doctor Portal consultation/Rx finalization, plus Workflow 4/5 Owner CSV export and trilingual EN -> HI -> OR layout checks.
- **Defects Found & Fixed During QA**:
  - `backend/app/api/v1/endpoints/health.py`, `backend/app/main.py`: `/health` and `/api/v1/health` now return HTTP `503 Service Unavailable` when the database probe reports unhealthy/down.
  - `backend/app/schemas/owner.py`: Tightened `ClinicProfileUpdate.opening_time` and `closing_time` regex to `^([01]\d|2[0-3]):[0-5]\d$` to reject invalid times such as `"99:99"`.
  - `frontend/src/patient/DoctorDirectory.tsx`, `frontend/src/services/appointmentApi.ts`: Configured `networkMode: 'always'` + explicit `navigator.onLine` checks on booking/check-in/cancel/reschedule mutations so offline submissions fail immediately with a visible modal error banner instead of hanging silently in `"Loading..."`.
  - `frontend/src/reception/WalkInRegistration.tsx`, `backend/app/schemas/patient.py`: Sanitized empty optional strings (`email: ""` -> `None`/`undefined`) preventing `422` validation errors during walk-in intake when email is omitted.
  - `frontend/vitest.config.ts`: Excluded `e2e/**` from Vitest test discovery.
- Updated [TESTING.md](TESTING.md) with full QA test cases, passed/failed audit log, fixed defects, and known limitations.

### [0.14.0] - 2026-12-01
#### Fixed & Integrated
- Complete End-to-End Integration Across Frontend, Backend, Database, Auth & WebSockets:
  - **Real-Time WebSocket Hub & Vite Dev Proxy (`backend/app/websocket/manager.py`, `backend/app/main.py`, `backend/app/services/queue_service.py`, `backend/app/services/appointment_service.py`, `backend/app/api/v1/endpoints/queues.py`, `frontend/vite.config.ts`)**:
    - Captured the main asyncio event loop during FastAPI lifespan so synchronous threadpool endpoints safely fan out masked non-PHI queue events across `tv`, `doctor`, `reception`, `patient`, and `all` channels via `asyncio.run_coroutine_threadsafe`.
    - Added missing WebSocket broadcasts (`TOKEN_GENERATED`, `TOKEN_CHECKED_IN`, `APPOINTMENT_UPDATED`), bidirectional `PING`/`PONG` heartbeat support, and `ws: true` in Vite's `/api` proxy.
    - Updated `WaitingRoomTV.tsx` and `TodayPatientList.tsx` WebSocket listeners to synchronize on all backend queue lifecycle event names using real `clinic_id` and IST dates (`Asia/Kolkata`).
  - **Patient Registration, Self Check-In & Privacy-Safe Live Queue Tracker (Workflow 1)**:
    - Added optional `clinic_id` targeting and active-clinic resolution in `POST /api/v1/auth/register-patient` (`auth.py`, `schemas/auth.py`), and exposed `patient_id` & `patient_uhid` in `UserProfileResponse`.
    - Added `GET /api/v1/queues/my-status` (`PatientLiveQueueItem`) scoped strictly to caller's own tokens, permitted `PATIENT` same-day self-check-in with strict ABAC in `POST /api/v1/appointments/{id}/check-in`, and auto-linked authenticated patients in `AppointmentService.book_appointment`.
    - Upgraded `frontend/src/patient/DoctorDirectory.tsx` with Patient Self-Registration & Sign-In modal, pre-filled patient details, **"Check In Now"** action, and real-time WebSocket **Live Queue Tracker** panel.
  - **Doctor Slot Generation & Public Directory Fix (`backend/app/services/doctor_service.py`, `doctors.py`, `specialties.py`)**:
    - Fixed `DoctorService.generate_available_slots` so elapsed same-day IST slots are labeled `"Slot Time Elapsed"` without exhausting `max_online_slots`, and shift online caps count actual booked online appointments.
    - Permitted optional authentication on read-only directory routes (`GET /specialties`, `GET /doctors`, `GET /doctors/{id}/slots`) with active/available filtering for public/patient views.
  - **Receptionist HttpOnly Authentication Gate (`frontend/src/reception/ReceptionDashboard.tsx`, `locales/{en,hi,or}.json`)**:
    - Added session verification & Sign-In screen (`fetchCurrentUser`, `login`, `logout`) on Reception Desk enforcing `RECEPTIONIST`/`NURSE`/`OWNER`/`ADMIN` access before loading patient/appointment records.
  - **Verification**:
    - Added `backend/tests/test_full_e2e_integration.py` and `frontend/src/components/__tests__/FullIntegration.test.tsx`.
    - Verified all 5 end-to-end workflows against live `uvicorn` HTTP + real TCP WebSockets (`ws://127.0.0.1/api/v1/ws/queue`) + SQL database persistence, alongside 100% passing backend Pytest and frontend Vitest + `tsc && vite build`.

### [0.13.0] - 2026-12-01
#### Added
- Complete Mobile-Friendly PWA Support & Notification Infrastructure:
  - **PWA Manifest, Icons & Privacy-Strict Service Worker (`frontend/public/manifest.webmanifest`, `frontend/public/icons/`, `frontend/public/sw.js`, `frontend/index.html`, `frontend/src/main.tsx`)**:
    - Added standalone PWA manifest, generated PNG/SVG app icons (`192x192`, `512x512`, maskable `512x512`), mobile viewport meta tags, and production service worker registration.
    - Hardened `sw.js` to cache only static shell assets while explicitly bypassing cache and returning HTTP `503` (`Cache-Control: no-store`) for all `/api/*`, `/health`, and mutating requests—ensuring zero offline caching of medical records/consultations and preventing unconfirmed offline appointment confirmations.
  - **Installability, Offline Reconnect Banner & Mobile Touch Targets (`frontend/src/hooks/usePWAInstallAndNetwork.ts`, `AppHeader.tsx`, `App.tsx`, `Button.tsx`, `ReceptionDashboard.tsx`)**:
    - Added `beforeinstallprompt` install banner/button (`Install App`), real-time `offline`/`reconnecting`/`online` network indicator with automatic React Query resync on reconnect, and `>=44px` (`min-h-[44px]`) mobile touch targets across primary controls.
  - **In-App Notification Center & Optional External Provider Interfaces (`backend/alembic/versions/010_notification_events_and_inapp.py`, `backend/app/services/notification_providers.py`, `notification_service.py`, `backend/app/api/v1/endpoints/notifications.py`, `frontend/src/components/common/NotificationCenter.tsx`)**:
    - Added Alembic migration `010` extending `notifications` with read-tracking (`is_read`, `read_at`), references, and delivery indexes.
    - Implemented pluggable `SMS`, `EMAIL`, and `WHATSAPP` provider interfaces with zero hardcoded API credentials, honestly tracking unconfigured external channels as `UNAVAILABLE` and configured channels as `SENT` alongside `IN_APP` (`DELIVERED`).
    - Wired post-commit notification hooks for all 5 events (`BOOKING_CONFIRMATION`, `APPOINTMENT_CANCELLATION`, `QUEUE_CHANGED`, `TOKEN_CALLED`, `FOLLOW_UP_REMINDER`) with strict zero-PHI message payloads and RBAC isolation (`TV_DISPLAY` blocked `403`, patient isolation enforced).
    - Added trilingual (`en`, `hi`, `or`) translation keys for notifications and PWA banners across `frontend/src/locales/{en,hi,or}.json`.
  - **Automated Verification & Mobile Chrome Check**:
    - Added `backend/tests/test_pwa_and_notifications.py` (3 tests) and `frontend/src/components/__tests__/PWAAndNotifications.test.tsx` (4 Vitest tests).
    - Verified **112 / 112 Backend Pytest**, **19 / 19 Frontend Vitest**, clean `tsc && vite build`, and headless Chrome Android Pixel layout & manifest verification.

### [0.12.0] - 2026-12-01
#### Added
- Complete Trilingual Internationalization (`en`, `hi`, `or`) with `i18next` & `react-i18next`:
  - **Dedicated Locale JSON Dictionaries (`frontend/src/locales/en.json`, `hi.json`, `or.json`) & `frontend/src/i18n.ts`**:
    - Added 100%-parity translation dictionaries across Login, Navigation, Patient Registration, Appointment Booking, Token Confirmation, Reception Dashboard, Doctor Dashboard, Waiting Room TV, Owner Dashboard, Form Labels, Buttons, Validation, Errors, Notifications, and Settings.
    - Persists user language preference via `clinicflow_lang_pref` cookie + storage and syncs `<html lang="en|hi|or">`.
  - **Unicode Fonts, Fallbacks & Locale Formatting (`frontend/index.html`, `index.css`, `frontend/src/localization/index.ts`)**:
    - Configured Google + system fallback fonts (`Inter`, `Noto Sans`, `Noto Sans Devanagari`, `Nirmala UI`, `Mangal`, `Noto Sans Odia`, `Kalinga`) with line-height and wrap rules preventing Devanagari/Odia glyph clipping on desktop and mobile.
    - Added locale-aware `Asia/Kolkata` formatters (`formatClinicDate`, `formatClinicTime`, `formatClinicDateTime`, `formatLocaleNumber`, `formatCurrencyINR`).
  - **Clinical Content Preservation Guarantee**:
    - Doctor-authored `chief_complaint`, `clinical_notes`, `diagnosis_name`, `treatment_plan`, and prescription `drug_name` / `instructions` are strictly rendered verbatim (`translate="no"`, `data-clinical-verbatim="true"`) and never auto-translated.
  - **Automated Verification & Visual Screenshots**:
    - Added `frontend/src/locales/__tests__/MultilingualSupport.test.tsx` (4 Vitest tests) and captured desktop (1440x900) and mobile (390x844) screenshots in English, Hindi, and Odia.
    - Verified **109 / 109 Backend Pytest**, **15 / 15 Frontend Vitest**, and clean `tsc && vite build`.

### [0.11.0] - 2026-12-01
#### Added
- Complete ClinicFlow Owner Dashboard Module (Screen 1 Daily/Period Reports + Screen 2 Clinic Settings):
  - **Database Migration (`009_owner_clinic_settings_enhancements.py`) & Models (`backend/app/models/clinic.py`)**:
    - Added clinic timings (`opening_time`, `closing_time`, `working_days_json`) on `clinics`.
    - Added appointment booking limits, language defaults (`en`/`hi`/`or`), waiting room settings, and notification preferences (`notify_sms_enabled`, `notify_whatsapp_enabled`, `notify_email_enabled`, triggers, near-turn lead count) on `clinic_settings`.
  - **Backend Owner Analytics, Settings & Staff APIs (`backend/app/services/owner_service.py`, `backend/app/api/v1/endpoints/owner.py`, `schemas/owner.py`)**:
    - Implemented DB-backed `DAILY`, `WEEKLY`, and `MONTHLY` operational reports (`/api/v1/owner/reports`) with doctor filtering, explicit status separation (Booked, Checked-In, Completed, Pending, Cancelled, No-Show), doctor-wise patient counts, average waiting time, and average consultation duration — strictly excluding patient PII/diagnoses/prescriptions.
    - Added permitted CSV & JSON report export (`/api/v1/owner/reports/export`) with `OWNER_REPORT_EXPORTED` audit logging and `403 Forbidden` isolation blocking non-owner roles.
    - Added `/api/v1/owner/settings`, `/api/v1/owner/clinic-profile`, and `/api/v1/owner/staff` endpoints for clinic profile/timings, queue policies, booking limits, languages, waiting room defaults, notifications, and receptionist/staff account lifecycle.
  - **Frontend Owner Console (`frontend/src/owner/OwnerDashboard.tsx`, `OwnerReportsScreen.tsx`, `OwnerSettingsScreen.tsx`, `frontend/src/services/ownerApi.ts`)**:
    - Built authenticated `HttpOnly` cookie Owner Console with Screen 1 (period/date/doctor filters, KPI cards, status distribution bar, doctor-wise & trend tables, CSV/JSON export) and Screen 2 (all 11 clinic configuration domains including integrated Doctor/Specialty/Schedule management, Receptionist accounts, Queue/Limits, Languages/Waiting Room/Multi-TV Config, and Notification preferences).
  - **Automated Verification**:
    - Added `backend/tests/test_owner_dashboard.py` (3 tests) and `frontend/src/owner/__tests__/OwnerDashboard.test.tsx` (3 Vitest tests).
    - Verified **109 / 109 Backend Pytest** passing, **11 / 11 Frontend Vitest** passing, and clean `tsc && vite build`.

### [0.10.0] - 2026-12-01
#### Added
- Complete ClinicFlow Waiting Room TV Display Module:
  - **Database Migration (`008_tv_displays_configuration.py`) & Model (`backend/app/models/tv_display.py`)**:
    - Added `tv_displays` table supporting per-screen layouts (`SINGLE_DOCTOR`, `TWO_DOCTORS`, `MULTI_COLUMN`), ordered visible doctor assignments, optional clinic announcement banner, and `show_masked_patient_name` privacy control.
  - **Backend TV Display & Privacy Isolation (`backend/app/services/tv_display_service.py`, `backend/app/api/v1/endpoints/tv_displays.py`, `queue_service.py`)**:
    - Implemented Owner/Admin CRUD (`/api/v1/tv-displays`) and live display snapshot (`/api/v1/tv-displays/live`, `/api/v1/queues/tv-display`) filtering configured doctors, capping `next_tokens` to 3 upcoming tokens, and returning `patient_name_masked = None` when strict token-only mode is enabled.
    - Hardened `TV_DISPLAY` restricted account RBAC isolation across EMR, Patient, Queue Desk, and Prescription endpoints (`403 Forbidden`), with zero patient diagnosis, medical history, prescription, phone number, or address in TV REST/WebSocket payloads.
  - **Frontend Full-Screen Waiting Room TV & Owner Manager (`frontend/src/waiting-room/WaitingRoomTV.tsx`, `frontend/src/owner/TVDisplayConfigManager.tsx`, `tvDisplayApi.ts`)**:
    - Built high-contrast responsive full-screen TV interface supporting Single Doctor, Two Doctors, and Multi-Doctor Column layouts, live announcement banner, next-three-tokens display, trilingual (`EN` / `HI` / `OR`) labels and voice call announcements, restricted `TV_DISPLAY` cookie sign-in gate, and WebSocket exponential-backoff auto-reconnect + offline/online detection with authoritative snapshot recovery.
    - Added TV Screen Manager tab in `OwnerDashboard.tsx` so clinic owners can configure multiple TVs, doctor columns, privacy mode, and waiting room announcements.
  - **Automated Verification**:
    - Added `backend/tests/test_waiting_room_tv.py` (3 tests) and `frontend/src/waiting-room/__tests__/WaitingRoomTV.test.tsx` (4 Vitest tests covering responsive resize 1080p/720p/portrait, multi-doctor column switching, WebSocket reconnect recovery, and zero PHI/PII exposure).
    - Verified **106 / 106 Backend Pytest** passing, **8 / 8 Frontend Vitest** passing, and clean `tsc && vite build`.

### [0.9.0] - 2026-12-01
#### Added
- Complete Doctor Dashboard Module (Screen 1 Doctor Queue + Screen 2 Patient History, Consultation & Digital Prescription):
  - **Database Migrations (`006_consultation_addenda.py`, `007_emr_dose_and_treatment_plan.py`)**:
    - Added `addendum_notes` and `treatment_plan` to `consultations` for immutable post-finalization amendments and dedicated treatment planning.
    - Added `dose` to `prescription_items` (alongside `drug_name`, `form`, `strength`, `frequency`, `timing`, `duration_days`, `instructions`).
  - **Backend Clinical Consultation & Prescription API (`backend/app/services/consultation_service.py`, `backend/app/api/v1/endpoints/consultations.py`, `prescriptions.py`)**:
    - Draft consultation save (`POST /api/v1/consultations/draft`) keeping active token in `IN_CONSULTATION`.
    - Explicit atomic Save & Finalize (`POST /api/v1/consultations/finalize`) issuing SHA-256 HMAC tamper-evident prescription + verification QR URL and atomically transitioning linked token and appointment to `COMPLETED`.
    - Immutable finalized notes enforcement (`409 Conflict` on overwrite attempts) + timestamped doctor-authored addendum support (`POST /api/v1/consultations/{id}/addendum`).
    - Longitudinal Patient Medical History (`GET /api/v1/consultations/patient/{patient_id}/history`), Today's Completed Consultations (`GET /api/v1/consultations/doctor/{doctor_id}/completed-today`), and Consultation by Token lookup (`GET /api/v1/consultations/token/{token_id}`).
    - Strict PHI security headers (`Cache-Control: no-store, no-cache, must-revalidate, private`), `403 Forbidden` isolation blocking `RECEPTIONIST` access, and strict doctor queue/authorship enforcement in `queues.py`, `auth.py`, and `consultation_service.py`.
    - Fixed concurrency savepoint guard for `TokenSequence` initialization inside `AppointmentService.book_appointment`.
  - **Frontend Doctor Dashboard & API Alignment**:
    - Synchronized `frontend/src/services/queueApi.ts` routes and `UnifiedResponse<T>` unwrapping with FastAPI `/api/v1/queues/*` endpoints; added CSRF cookie header injection in `frontend/src/services/api.ts`; created `authApi.ts` and `consultationApi.ts`.
    - Upgraded `frontend/src/doctor/DoctorQueueConsole.tsx` (Screen 1) with doctor profile, specialty badges, today's schedule (`Asia/Kolkata`), current serving token, waiting/next/skipped/on-hold queues, completed consultations list, queue pause/resume, and strict own-queue locking for `DOCTOR` accounts.
    - Created `frontend/src/doctor/PatientConsultationScreen.tsx` (Screen 2) featuring patient identity + high-visibility allergy alerts, longitudinal history tabs (visits, prescriptions, vitals), 8-section doctor-authored consultation form (auto-calculated BMI, manual ICD-10 diagnoses, manual prescription builder with medicine/strength/dose/frequency/duration/instructions, prescribing doctor & IST date), confirmation-gated finalization, and timestamped addendum drawer.
    - Created `frontend/src/doctor/PrintablePrescriptionModal.tsx` and unified `frontend/src/doctor/DoctorDashboard.tsx` container with `HttpOnly` cookie sign-in flow.
  - **Automated Verification**:
    - Added `backend/tests/test_doctor_consultation_emr.py` (11 tests) and `frontend/src/doctor/__tests__/DoctorDashboard.test.tsx` (4 Vitest component/workflow tests).
    - Verified 103/103 Backend Pytest passing, 4/4 Frontend Vitest passing, and clean strict TypeScript + Vite production build.

### [0.8.0] - 2026-11-20
#### Added
- Phase 8 Complete ClinicFlow Reception Dashboard (Backend & Frontend):
  - **Screen 1: Today's Patient List (`frontend/src/reception/TodayPatientList.tsx`)**:
    - Complete roster display featuring all 9 required columns: Appointment ID, Patient ID (UHID), Patient Name, Doctor, Specialty, Token Number, Appointment Time, Check-in Status, and Queue Status.
    - Real-time search across UHID, Patient Name, and Phone number.
    - Multi-criteria filtering by Doctor and Appointment Status (`ALL`, `CONFIRMED`, `CHECKED_IN`, `COMPLETED`, `CANCELLED`, `NO_SHOW`).
    - Dynamic KPI summary ribbon (Total Appointments, Arrived / Checked In, Confirmed Waiting, Completed, Cancelled / No-Show).
    - Front-desk arrival check-in modal with emergency priority override toggle and clinical rationale capture.
    - Slot cancellation modal enforcing mandatory cancellation reasons.
    - One-click Mark No-Show operation retiring unarrived tokens.
    - Zero fake buttons: all interactive actions trigger real FastAPI REST API mutations.
  - **Screen 2: Walk-In Registration 9-Step Wizard (`frontend/src/reception/WalkInRegistration.tsx`)**:
    - Guided 9-step registration wizard: (1) Search existing patient, (2) Verify patient identity, (3) Inline new patient registration with instant UHID generation if patient not found, (4) Specialty selector pills, (5) Available doctor card picker with cabin numbers and consult fees, (6) Walk-in appointment creation, (7) Atomic token generation with row-level counter locking, (8) Immediate check-in confirmation (`WAITING`), and (9) Printable thermal token slip with cabin directions and wait estimates.
  - **Screen 3: Patient Search & Authorized Demographic Profile (`frontend/src/reception/PatientSearchProfile.tsx`)**:
    - Multi-field search by UHID, patient name, and 10-digit phone number.
    - Authorized demographic profile rendering permitted non-clinical attributes (UHID, name, age, gender, phone, email, address, blood group, allergies, registration date, status).
    - Appointment scheduling history table.
    - Quick "Book Walk-In" shortcut linking directly into the Screen 2 workflow.
    - **Strict PHI Shielding (Rule 2.3)**: Reception staff are strictly prohibited from viewing consultation notes, diagnoses, symptoms, and prescriptions. Rendered with explicit healthcare compliance privacy isolation banner.
  - **Unified Reception Container (`frontend/src/reception/ReceptionDashboard.tsx`)**:
    - Tabbed layout uniting Today's List, Walk-In Registration, and Patient Search.
    - Exported via `frontend/src/reception/index.ts` and integrated into top-level navigation in `frontend/src/App.tsx`.
  - **Comprehensive Test Suite (`backend/tests/test_reception_workflow.py`)**:
    - 8 automated tests validating all 3 screens, existing/new patient walk-ins, priority check-ins, cancellations, no-shows, receptionist clinical notes block (403 Forbidden), and full reception-to-doctor lifecycle.
    - Total test suite now at 92 passing tests with 100% pass rate.
    - Frontend production bundle verified with 0 TypeScript errors (1611 modules transformed in 8.58s).

### [0.7.0] - 2026-11-20
#### Added
- Phase 7 Complete Token Generation and Real-Time Queue Management Engine (Backend & Frontend).
- Database migration `005_queue_engine_enhancements.py`:
  - Added `is_paused` (BOOLEAN, default False), `paused_reason` (VARCHAR), and `paused_at` (TIMESTAMPTZ) to `token_sequences`.
  - Added `call_count` (INTEGER, default 0), `skipped_at` (TIMESTAMPTZ), `returned_at` (TIMESTAMPTZ), and `skip_reason` (VARCHAR) to `tokens`.
  - Added `skipped_patient_return_policy` (VARCHAR, default "NEXT_IN_LINE") to `clinic_settings`.
- Queue Service Layer in `backend/app/services/queue_service.py`:
  - Atomic token sequence generation with row-level locking (`SELECT ... FOR UPDATE` / `_sqlite_lock` concurrency shield) guaranteeing strict monotonicity and zero duplicate tokens.
  - Doctor-specific daily queue partitioning (`doctor_id` + `sequence_date`), ensuring Doctor A and Doctor B queues are strictly isolated.
  - Online vs Walk-in token lifecycle: Online bookings reserve token (`is_arrived=False`, `status=RESERVED`); walk-in registrations atomically register patient, create appointment, allocate contiguous token, and activate waiting status (`is_arrived=True`, `status=WAITING`).
  - Next-patient calling engine (`call_next_patient`): advances queue, auto-skips unserviced prior called tokens, increments `call_count`, and emits trilingual speech broadcasts (English, Hindi, Odia).
  - Patient recall (`recall_patient`): re-announces currently called patient and increments call counter.
  - Consultation lifecycle: `start_consultation` (transitions `CALLED` -> `IN_CONSULTATION`), `complete_consultation` (marks `COMPLETED`, frees cabin, records end timestamp).
  - Skipped patient handling: `skip_patient` (marks `SKIPPED` with clinical reason); `return_skipped_patient` (reinstates patient into queue according to clinic return policy: `NEXT_IN_LINE`, `AFTER_2_PATIENTS`, or `END_OF_QUEUE`).
  - Diagnostic hold: `hold_patient` (transitions to `ON_HOLD` while patient undergoes lab/radiology tests; does not block other patients).
  - Queue pause/resume: `pause_queue` and `resume_queue` toggles doctor availability with audit logging and waiting room alerts.
  - Configurable queue ordering policy: supports `APPOINTMENT_TIME_FIRST`, `CHECKED_IN_FIFO`, and `TOKEN_NUMBER_SEQUENCE`.
  - Authorized emergency priority override (`set_token_priority`): places emergency patient at head of waitlist with audit rationale without re-numbering printed physical tokens.
  - Public TV waiting room display engine with PHI masking (`mask_patient_name`, e.g. `S*** M***`, Rule 11).
  - Authoritative WebSocket engine (`/api/v1/ws/queue`) streaming live events (`TOKEN_GENERATED`, `PATIENT_CALLED`, `PATIENT_RECALLED`, `QUEUE_UPDATED`) and full snapshot on connect/reconnect.
- Queue REST & WebSocket API endpoints in `backend/app/api/v1/endpoints/queues.py`:
  - 17 REST endpoints covering walk-in issuance, queue advancing, consultation transitions, skip/hold/return/cancel/priority operations, doctor snapshot, TV display snapshot, policy configuration.
  - `/api/v1/ws/queue` and `/ws` WebSocket connection handlers with 30s heartbeat.
- Frontend Queue Management & Waiting Room TV:
  - `frontend/src/services/queueApi.ts`: Strictly typed API client and WebSocket connection helper.
  - `frontend/src/doctor/DoctorQueueConsole.tsx`: Modern Healthcare SaaS doctor desk console featuring active doctor selector, live serving hero card, call next / recall / start consult / complete consult / hold / skip / pause queue controls, waiting list with emergency priority toggle, on-hold list, skipped list, and live metrics. Zero fake buttons.
  - `frontend/src/waiting-room/WaitingRoomTV.tsx`: Full-screen high-contrast TV lobby display with live IST clock, two-tone Web Audio hospital chime (523.25Hz -> 659.25Hz), browser Speech Synthesis announcements in English, Hindi (हिन्दी), and Odia (ଓଡ଼ିଆ), doctor queue grid, and strict PHI masking.
  - Top-level navigation in `frontend/src/App.tsx` updated with one-click tabs for Doctor Queue Desk and Waiting Room TV.
- Comprehensive Automated Test Suite:
  - Created `backend/tests/test_queue_engine.py` verifying all 12 required concurrency and lifecycle scenarios.
  - Total backend tests increased to 84/84 passing (100% pass rate).
  - Verified frontend builds cleanly with TypeScript strict mode (0 errors, 1607 modules transformed).
#### Added
- Phase 6 Complete Appointment Management Module (Backend & Frontend).
- Database migration `004_appointment_enhancements_and_partial_slot_index.py`:
  - Added `cancellation_reason` (TEXT), `rescheduled_from_id` (FK to self), and `checked_in_at` (TIMESTAMPTZ) to `appointments`.
  - Upgraded appointment uniqueness constraint to a partial unique index `uq_appointment_active_slot` on `(doctor_id, appointment_date, slot_start_time)` WHERE `status != 'CANCELLED'`, allowing cancelled slots to be freed and immediately rebooked by another patient while preventing overlapping active bookings.
  - Added bidirectional `token` and `appointment` relationships between `Appointment` and `Token` models.
- Appointment Service layer in `backend/app/services/appointment_service.py`:
  - `book_appointment`: Pessimistic row-locking (`with_for_update`), doctor schedule validation, holiday/leave blocking, past date rejection, slot capacity management (`daily_token_limit`, `max_online_slots`), duplicate booking prevention for the same patient on the same day, token sequence allocation reserving unarrived token (`is_arrived=False`, `status=RESERVED`), and atomic transactional commit.
  - `check_in_appointment`: Front-desk physical arrival check-in. Updates appointment status to `CHECKED_IN`, activates linked token (`is_arrived=True`, `status=WAITING`, `checked_in_at=NOW()`), and supports emergency or senior citizen priority bumping (`is_priority=True`, `priority_reason`).
  - `cancel_appointment`: Atomic cancellation with mandatory reason. Releases appointment slot, cancels associated unarrived queue token, and writes immutable audit log.
  - `reschedule_appointment`: Atomic rescheduling. Validates target date schedule, holidays, and slot availability; creates child appointment (`rescheduled_from_id`), cancels original appointment and its reserved token, and reserves new slot and token atomically.
  - `mark_no_show`: Marks appointment status to `NO_SHOW` when patient does not report for scheduled consultation; cancels linked unarrived token.
  - `get_appointment`, `list_appointments`, and `get_summary_kpi`: Filtering by date, doctor, status, and patient search query with real-time footfall KPI calculation.
- Concurrency and Race Condition Safety:
  - Row-level locking on `TokenSequence` during token allocation.
  - Partial unique DB index preventing concurrent double-booking of the exact same slot.
  - Verified with multi-threaded Pytest test (`test_simultaneous_booking_concurrency_exact_same_slot`) asserting zero duplicate bookings.
- Appointment REST endpoints in `backend/app/api/v1/endpoints/appointments.py`:
  - `POST /api/v1/appointments` (Online, walk-in, and phone booking).
  - `GET /api/v1/appointments` (Roster listing with ABAC and query filters).
  - `GET /api/v1/appointments/summary` (Real-time footfall KPI summary banner).
  - `GET /api/v1/appointments/{id}` (Appointment details).
  - `POST /api/v1/appointments/{id}/check-in` (Physical arrival check-in).
  - `POST /api/v1/appointments/{id}/cancel` (Appointment cancellation).
  - `POST /api/v1/appointments/{id}/reschedule` (Appointment rescheduling).
  - `POST /api/v1/appointments/{id}/no-show` (Mark no-show).
- Frontend Service & Components:
  - `frontend/src/services/appointmentApi.ts`: Strictly typed API client with zero `any`.
  - `frontend/src/reception/AppointmentDesk.tsx`: Full operational receptionist dashboard featuring KPI summary cards, filter bar (date, doctor, search, status), roster table, check-in arrival modal with priority override, cancellation modal with mandatory reason, rescheduling modal with dynamic slot picker, and desk booking modal for walk-in or phone reservations.
  - `frontend/src/patient/DoctorDirectory.tsx`: Updated with trilingual doctor directory, interactive slot picker modal with patient demographics, confirmed booking card receipt with reserved token display, and "My Appointments" tab with cancellation and rescheduling controls.
  - Navigation updated in `frontend/src/App.tsx` with one-click navigation between Reception Appointments, Patient Portal, Patient Registry, Doctor Management, and System Diagnostics.
  - Trilingual UI support across all screens in English, Hindi (हिन्दी), and Odia (ଓଡ଼ିଆ).
- Automated Backend Testing:
  - Created `backend/tests/test_appointment_management.py` with 12 comprehensive test cases.
  - Total automated backend tests increased to 72/72 passing (100% pass rate).
  - Verified frontend builds cleanly with TypeScript strict mode (0 errors, 150 modules transformed).

### [0.5.0] - 2026-11-19
#### Added
- Phase 5 Complete Patient Management Module (Backend & Frontend).
- Database migration `003_patient_corrections_and_status.py` adding `patient_corrections` table (26th database table) and `status` column (`ACTIVE`, `INACTIVE`, `SUSPENDED`) to `patients`.
- Patient Service layer in `backend/app/services/patient_service.py`:
  - Collision-free sequential UHID generator producing `CF-YYYYMM-XXXXX` format.
  - Multi-criteria Master Patient Index (MPI) search supporting UHID exact/partial, phone prefix/exact, case-insensitive patient name, status, and universal query.
  - Potential duplicate detection engine classifying matches into `EXACT_MATCH`, `SAME_PHONE_DIFFERENT_NAME`, and `SAME_NAME_AND_DOB` with identity verification safeguards and strict non-merging policy.
  - Demographic profile update engine enforcing mandatory `correction_reason` and generating field-level diff records in `patient_corrections` and immutable events in `audit_logs`.
  - Chronological appointment history and clinical consultation history with diagnoses summary.
- Strict Security & Role Isolation (Special Rule 2.3):
  - Front-desk Receptionists are strictly prohibited from viewing clinical consultation notes, symptoms, and diagnoses (enforced on backend with `403 Forbidden`).
  - Server-side ABAC isolation ensuring patients can access only their own demographic records while rejecting cross-patient access with `403 Forbidden`.
- Patient REST endpoints in `backend/app/api/v1/endpoints/patients.py`:
  - `POST /api/v1/patients` (Staff walk-in registration with UHID generation & treatment consent).
  - `POST /api/v1/patients/check-duplicates` (Real-time pre-registration match classification).
  - `GET /api/v1/patients` (MPI search with filtering).
  - `GET /api/v1/patients/{patient_id}` (Demographics with ABAC isolation).
  - `PATCH /api/v1/patients/{patient_id}` (Profile update with audit diff tracking).
  - `GET /api/v1/patients/{patient_id}/corrections` (Audit correction history).
  - `GET /api/v1/patients/{patient_id}/appointments` (Patient appointment history).
  - `GET /api/v1/patients/{patient_id}/consultations` (Clinical EMR history with Receptionist 403 block).
- Frontend typed API client in `frontend/src/services/patientApi.ts` with strict TypeScript types and zero `any`.
- Receptionist Patient Registry in `frontend/src/reception/PatientManagement.tsx`:
  - Trilingual UI support for English, Hindi (हिन्दी), and Odia (ଓଡ଼ିଆ).
  - Real-time Master Patient Index table with search by Name, Phone, or UHID, and status filtering.
  - Walk-in New Patient Registration modal featuring real-time duplicate check with warning badges, identity verification alerts, and demographic form validation.
  - Patient Detail & History modal with 4 tabs: Demographics, Record Correction History, Appointment History, and Clinical Consultations (featuring Receptionist Block security alert).
  - Demographic Record Correction modal requiring a mandatory audit reason and recording field-level before/after diffs.
- Reception view integrated into `frontend/src/App.tsx` navigation bar with quick switching between Reception, Owner, Patient, and Diagnostics.
- Comprehensive automated test suite in `backend/tests/test_patient_management.py` with 11 test cases covering registration, UHID uniqueness, family phone sharing without auto-merging, duplicate detection classification, search queries, profile correction history, appointment retrieval, Receptionist 403 block, and patient ABAC isolation.
- Total automated backend tests increased to 60/60 passing (100% pass rate).
- Verified React frontend builds cleanly with TypeScript strict mode (0 errors, 148 modules).


### [0.4.0] - 2026-11-19
#### Added
- Phase 4 Complete Doctor & Specialty Management Module (Backend & Frontend).
- Database migration `002_doctor_leaves_and_queue_settings.py` adding `doctor_leaves` table (25th database table) and queue parameters (`daily_token_limit`, `auto_call_next`, `buffer_minutes`) to `doctors`.
- Doctor Service layer in `backend/app/services/doctor_service.py` with CRUD, multi-specialty mapping, schedule conflict validation, leave management, and real-time slot generation engine.
- Shift overlap conflict detector (`_validate_schedule_conflict`) rejecting overlapping shifts on the same day with HTTP 409 Conflict.
- Leave conflict detector blocking overlapping leaves and feeding slot engine to mark doctors on leave and block appointment booking.
- Real-time time slot generator (`generate_available_slots`) computing discrete intervals (e.g. 15 mins), flagging booked appointments, online slot caps, and doctor leave notices.
- Specialties REST endpoints in `backend/app/api/v1/endpoints/specialties.py`:
  - `GET /api/v1/specialties` (with doctor count per specialty).
  - `POST /api/v1/specialties` & `PATCH /api/v1/specialties/{id}` (restricted to Owner/Admin).
- Doctor REST endpoints in `backend/app/api/v1/endpoints/doctors.py`:
  - `GET /api/v1/doctors` (automatic available-only filter for Patients & TV displays).
  - `GET /api/v1/doctors/{id}` (full detail with specialties, schedules, leaves).
  - `POST /api/v1/doctors` (onboard doctor with credentials, specialties, initial schedules).
  - `PATCH /api/v1/doctors/{id}` (ABAC protected: doctors cannot edit fees/room/status).
  - `PATCH /api/v1/doctors/{id}/status` (quick status toggle).
  - `PATCH /api/v1/doctors/{id}/deactivate` & `PATCH /api/v1/doctors/{id}/activate`.
  - `POST /api/v1/doctors/{id}/specialties` & `DELETE /api/v1/doctors/{id}/specialties/{spec_id}`.
  - `POST /api/v1/doctors/{id}/schedules` & `DELETE /api/v1/doctors/{id}/schedules/{sched_id}`.
  - `POST /api/v1/doctors/{id}/leaves` & `DELETE /api/v1/doctors/{id}/leaves/{leave_id}`.
  - `PATCH /api/v1/doctors/{id}/queue-settings`.
  - `GET /api/v1/doctors/{id}/slots` (live slot availability).
- Frontend typed API client in `frontend/src/services/doctorApi.ts`.
- Owner Dashboard in `frontend/src/owner/DoctorManagement.tsx`:
  - Statistics KPI banner (Total Doctors, Active, On Leave, Total Specialties).
  - Filter by specialty and live search.
  - Doctor Directory table with status dropdown, configure modal, and deactivate/activate actions.
  - Full "Add Doctor" modal with credentials, qualifications, fees, and specialties.
  - "Configure Doctor" modal with 5 tabs: Profile & Fees, Specialties, Working Schedules (with shift conflict validation), Leaves & Holidays (calendar slot blocking), and Queue Settings.
  - "Add Specialty" modal.
- Patient Portal in `frontend/src/patient/DoctorDirectory.tsx`:
  - Trilingual support for English, Hindi (हिन्दी), and Odia (ଓଡ଼ିଆ).
  - Specialty filter pills and live search.
  - Displays ONLY available/active doctors and authorized specialty information.
  - Doctor cards showing cabin, fee, consulting days, and leave notice banner.
  - Interactive Date Picker and Time Slot Selector modal with discrete shift slots, booked indicators, online cap warnings, and reservation confirmation summary.
- Top-level view switcher in `frontend/src/App.tsx` between Owner Dashboard, Patient Portal, and System Diagnostics.
- Comprehensive automated test suite in `backend/tests/test_doctor_management.py` with 14 test cases covering >10 doctors, multi-specialty mapping, schedule conflicts, doctor leave blocking, slot generation, deactivation, and RBAC permissions.
- Total automated backend tests increased to 49/49 passing with 100% pass rate.
- Verified frontend builds cleanly with Vite and TypeScript strict mode (0 errors, 145 modules).
#### Added
- Phase 3 Complete Authentication, Authorization, Session & RBAC/ABAC Implementation.
- Argon2id password encryption (`argon2-cffi`) adhering to Rule 2.1 (`m=65536` / 64MB, `t=3`, `p=4`) with backwards-compatible bcrypt fallback.
- Sliding-window login attempt rate limiter (`login_rate_limiter`) enforcing brute-force defense (max 5 failed attempts per 15 minutes before 429 lockout).
- Dual-token session management via secure `HttpOnly`, `SameSite=Strict`, `Secure` cookies (`access_token` 15 mins, `refresh_token` 7 days with rotation).
- Double-submit CSRF protection for cookie-based state-changing requests (`X-CSRF-Token` header validation).
- Public patient self-registration endpoint (`/auth/register-patient`) generating user account, patient MPI record with `CF-YYYYMM-XXXXX` UHID, and digital consent entry.
- Authorized staff account creation endpoint (`/auth/users`) restricted to `OWNER` and `SYSTEM_ADMIN`.
- Account activation and immediate token deactivation endpoint (`/auth/users/{id}/status`) restricted to `OWNER` and `SYSTEM_ADMIN`.
- Signed password reset token flow (`/auth/password-reset/request` & `/auth/password-reset/confirm`) with 15-minute token expiry.
- Optional staff multi-factor authentication (MFA) design and verification endpoints (`/auth/mfa/setup`, `/auth/mfa/verify`).
- Server-side RBAC and ABAC dependencies (`get_current_user`, `RequireRole`, `check_patient_resource_access`, `check_clinical_records_access`, `validate_csrf`).
- Comprehensive permission test matrix covering all 6 roles (`PATIENT`, `RECEPTIONIST`, `DOCTOR`, `OWNER`, `SYSTEM_ADMIN`, `TV_DISPLAY`) and anonymous callers.
- Automated security test suite in `backend/tests/test_auth_and_rbac.py` with 16 dedicated security tests passing with 100% success rate (35/35 total backend tests passing).
- Documented permission test matrix in `docs/API_DOCUMENTATION.md` and updated security architecture in `docs/SECURITY.md`.

### [0.2.0] - 2026-11-19
#### Added
- Phase 2 Complete Database Implementation (PostgreSQL & SQLAlchemy 2 with Alembic).
- Complete 24-table domain schema:
  1. `clinics` — Medical establishment tenant entity.
  2. `clinic_settings` — Operational thresholds, cutoff times, audio chime & languages.
  3. `roles` — System RBAC roles (`OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT`, `TV_DISPLAY`).
  4. `permissions` — Granular capability codes for actions across modules.
  5. `users` — Authentication credentials with bcrypt salted hashing and primary role.
  6. `user_roles` — Scoped multi-role assignment within clinic tenancy boundaries.
  7. `specialties` — Medical departments (`Cardiology`, `Pediatrics`, `Orthopedics`, etc.).
  8. `doctors` — Clinical profiles, registration numbers, cabins 101–112, consultation fees.
  9. `doctor_specialties` — Primary and secondary specialty mappings for doctors.
  10. `doctor_schedules` — Weekly recurring shift rules and online/walk-in slot quotas.
  11. `patients` — Universal Master Patient Index (MPI) with `CF-YYYYMM-XXXXX` UHID.
  12. `consent_records` — Patient medical treatment and digital data processing consent.
  13. `appointments` — Decoupled calendar bookings with slot overlap constraints.
  14. `token_sequences` — Authoritative daily queue counter partition with row-level counter locking.
  15. `tokens` — Real-time queue tokens (`is_arrived=False` for reserved online bookings, `is_priority` emergency bump).
  16. `queue_events` — Real-time state transition audit logs for queue changes.
  17. `consultations` — Clinical examination notes, chief complaints, and permanent immutability lock (`is_finalized`).
  18. `vitals` — Triage vital signs (BP, pulse, respiration, temperature, SpO2, BMI).
  19. `diagnoses` — Coded provisional and confirmed ICD-10 diagnostic conditions.
  20. `prescriptions` — Prescription header with HMAC-SHA256 digital signature and QR verification code.
  21. `prescription_items` — Detailed medication lines (form, strength, frequency, timing, instructions).
  22. `payments` — Financial receipts for consultation fees and procedures with receipt numbers.
  23. `notifications` — External patient messaging logs across SMS, WhatsApp, Web Push, Email.
  24. `audit_logs` — Immutable compliance audit log for PHI access and security actions.
- Alembic Migration `001_initial_schema.py` covering all 24 tables with reversible `upgrade()` and `downgrade()`.
- Synthetic development seed script (`backend/app/database/seed.py`) with 1 clinic ("Kalinga Multi-Specialty Health Centre", Bhubaneswar), 8 specialties, 12 doctors (Cabins 101-112), 10 synthetic patients, sample appointments, tokens, EMR, and payments. Zero real patient information used.
- Comprehensive database test suite (`backend/tests/test_database_full.py`) verifying database connectivity, all 24 tables, foreign keys, unique constraints (token uniqueness, slot overlap, UHID), indexes, seed retrieval, priority ordering, EMR cryptographic verification, transaction rollback, and Alembic upgrade/downgrade lifecycle in an isolated test database.
- Updated `docs/DATABASE_DESIGN.md` (v2.1.0) with detailed table specifications, Mermaid ERD, and index definitions.

### [0.1.0] - 2026-11-19
#### Added
- Phase 1 Architecture Foundation & Project Scaffolding.
- Backend Modular Monolith: `api`, `core`, `database`, `models`, `schemas`, `repositories`, `services`, `permissions`, `websocket`, `tests`.
- SQLAlchemy 2 models (`Clinic`, `User`, `UserRole`) and reversible Alembic migration (`001_initial_schema.py`).
- Backend health endpoints (`/health`, `/api/v1/health`) probing database connectivity and subsystem status.
- Frontend React 18 + TypeScript + Vite + Tailwind CSS scaffold with strict TypeScript (`"strict": true`).
- Frontend modules: `auth`, `patient`, `reception`, `doctor`, `waiting-room`, `owner`, `shared`, `services`, `hooks`, `components`, `layouts`, `localization`.
- Live Frontend Health & Subsystem Diagnostics dashboard (`frontend/src/App.tsx`) with TanStack Query and trilingual toggle (EN, HI, OR).
- Multi-container Docker Compose development environment (`docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`).
- Automated end-to-end verification script (`scripts/verify_setup.py`) with 7/7 Pytest tests passing.
- Permanent Engineering Directives & Rules for AI Agents and Developers (`AGENTS.md`).
- Healthcare SaaS Design System Specification (`docs/DESIGN_SYSTEM.md`).
- Master Screen Inventory & Role-Specific UX Specifications (`docs/SCREEN_INVENTORY.md`).
- Standalone Clickable Design Prototype with trilingual switching and Web Audio chimes (`prototypes/index.html`).
- Formal IEEE 830-compliant Software Requirements Specification (`docs/SRS.md`).
- Requirements Traceability Matrix (`docs/REQUIREMENTS_TRACEABILITY.md`).
- System Architecture v2.0 with Decoupled Appointments/Tokens, FSM, and WebSockets (`docs/ARCHITECTURE.md`).
- Relational Database Schema Design v2.0 targeting PostgreSQL 15+ (`docs/DATABASE_DESIGN.md`).
- REST & WebSocket API Protocol Specification v2.0 (`docs/API_DOCUMENTATION.md`).
- Security Architecture & PHI Protection Guide (`docs/SECURITY.md`) specifying zero-localStorage tokens, Argon2id hashing, and RBAC/ABAC rules.
- Quality Assurance & Concurrency Test Strategy (`docs/TESTING.md`) defining Pytest, Playwright E2E, and queue race-condition test plans.
- Production Containerization & Cloud Deployment Guide (`docs/DEPLOYMENT.md`).
- Master README documentation (`README.md`).

