# Testing Strategy & Quality Assurance
## ClinicFlow — Test Engineering & Verification Plan

**Document Version:** 1.0.0  
**Frameworks:** Pytest (Backend & Concurrency), Playwright (Frontend E2E), Synthetic Data Factory  
**Date:** November 2026

---

## 1. Testing Philosophy & Absolute Rules

In adherence to ClinicFlow's development standards:
- **Zero Fake Tests:** Tests must execute against actual services, repositories, and state machines. Stubs and mocks are restricted to external SMS/Email gateways.
- **Strict Synthetic Test Data:** Never use real patient records. All tests generate deterministic, realistic synthetic clinical data using factory fixtures.
- **No Test Disabling:** Tests must never be disabled, skipped, or commented out to conceal bugs or failed assertions.
- **Authoritative Concurrency Verification:** Multi-threaded or asynchronous race-condition tests must rigorously verify that concurrent token booking, check-in, and call operations maintain atomic queue integrity without race conditions or duplicates.

---

## 2. Test Suites & Coverage Status (Current: 126 Backend + 21 Frontend + 5 Playwright E2E Passing)

The automated test suite spans backend services/APIs, frontend Vitest component tests, security audit checks, backup/recovery verification, production config/provisioning checks, and live Chromium Playwright E2E workflows:

```
backend/tests/
├── conftest.py                           # DB fixtures, TestClient, Synthetic Factories
├── test_health.py                        # 4 tests: Health probes, DB connectivity, diagnostic service
├── test_models.py                        # 1 test: Clinic and user relationship integrity
├── test_security.py                      # 2 tests: Argon2id hashing, JWT access token creation/decoding
├── test_security_audit.py                # 3 tests: IDOR/BOLA, cross-clinic, refresh reuse, TOTP MFA, SQLi, CSV, WS auth, CSRF/headers
├── test_backup_recovery.py               # 2 tests: Signed SQLite backup, SHA-256/HMAC tamper block, corruption recovery & CLI roundtrip
├── test_production_readiness.py          # 3 tests: Staging/prod env validation, safe first-owner provisioning, sanitized 500 handler
├── test_database_full.py                 # 12 tests: Tables, foreign keys, indexes, Alembic migrations (001–011)
├── test_auth_and_rbac.py                 # 16 tests: Rate limiter, login/logout, CSRF, cookie tokens, RBAC matrix
├── test_doctor_management.py             # 14 tests: 10+ doctors, schedules, multi-specialty, leaves, slots
├── test_patient_management.py            # 11 tests: Patient registration, duplicate detection, corrections, PHI shielding
├── test_appointment_management.py        # 12 tests: Online booking, capacity limits, slots, check-in, cancellation, no-show
├── test_queue_engine.py                  # 12 tests: Monotonic tokens, row-level locks, zero duplicates, TV display, WS
├── test_reception_workflow.py            # 8 tests: Today's list, 9-step walk-in wizard, search, PHI shielding (Rule 2.3)
├── test_doctor_consultation_emr.py       # 11 tests: Doctor queue isolation, EMR draft/finalize, Rx HMAC/QR, addenda, RBAC
├── test_waiting_room_tv.py               # 3 tests: Multi-doctor TV layouts, announcements, zero PHI/PII & TV_DISPLAY isolation, WS reconnect recovery
├── test_owner_dashboard.py               # 3 tests: Daily/Weekly/Monthly reports from real DB records, doctor filter, export & RBAC, Screen 2 settings & staff
├── test_pwa_and_notifications.py         # 3 tests: PWA notification triggers, delivery tracking, unavailable external providers, RBAC isolation
├── test_full_e2e_integration.py          # 1 test: Full-stack Workflows 1–4 across cookies, CSRF, DB & live WebSocket fan-out
└── test_qa_edge_cases.py                 # 5 tests: Duplicate MPI/reg, double booking, 12-thread token concurrency, doctor unavailable/skip/noshow, DB 503 outage, invalid sessions & schema 422

frontend/src/waiting-room/__tests__/
└── WaitingRoomTV.test.tsx                # 4 tests: Responsive TV resize (1080p/720p/portrait), multi-doctor columns, WS reconnect fetch, zero PHI/PII

frontend/src/doctor/__tests__/
└── DoctorDashboard.test.tsx              # 4 tests: Doctor queue lock, Screen 1 display, Receptionist 403 UI, Screen 2 finalize flow

frontend/src/owner/__tests__/
└── OwnerDashboard.test.tsx               # 3 tests: Owner RBAC isolation UI, Screen 1 Daily/Weekly/Monthly reports + CSV export, Screen 2 settings tabs

frontend/src/locales/__tests__/
└── MultilingualSupport.test.tsx          # 4 tests: EN/HI/OR JSON key parity & Unicode, pref persistence, IST dates/numbers, cross-screen switches & clinical verbatim lock

frontend/src/components/__tests__/
├── PWAAndNotifications.test.tsx          # 4 tests: Manifest/icons/SW offline 503, installability, reconnect, delivery unavailable, offline booking guard
└── FullIntegration.test.tsx              # 2 tests: Workflow 1 UI flow + Workflow 2/5 Reception gate & trilingual switching

frontend/e2e/
└── clinicflow.spec.ts                    # 5 real-browser Chromium Playwright specs (PWA, 401/403/422, Workflow 1, Workflows 2+3 dual-context WS+TV+Doctor Rx, Owner Export + EN/HI/OR layout)
```

**Total Passing Tests:** **126 / 126 Backend Pytest** + **21 / 21 Frontend Vitest** + **5 / 5 Playwright E2E** + Clean **`tsc && vite build`** (**100% Pass Rate**)

---

## 3. Reception Workflow Automated Verification (`test_reception_workflow.py`)

1. **`test_screen1_today_patient_list_and_filtering`**:
   - Validates today's roster listing across all 9 required fields.
   - Tests doctor-wise filtering, status filtering, universal search (UHID, Name, Phone), and real-time KPI metrics.
2. **`test_screen1_patient_check_in_with_emergency_priority`**:
   - Confirms physical arrival check-in.
   - Activates reserved token from `RESERVED` to `WAITING` status.
   - Validates authorized emergency priority bump and rationale capture.
3. **`test_screen1_appointment_cancellation_and_no_show`**:
   - Tests appointment cancellation with mandatory reason; frees slot and cancels unarrived token.
   - Tests marking patient as `NO_SHOW` when missing consultation window.
4. **`test_screen2_walk_in_registration_existing_patient_flow`**:
   - Tests 9-step flow for returning patients: phone search, identity verification, doctor selection, atomic walk-in appointment creation, and token generation.
5. **`test_screen2_walk_in_registration_new_patient_flow`**:
   - Tests walk-in flow for new patients: auto-generates UHID (`CF-YYYYMM-XXXXX`), records treatment consent, and allocates contiguous token.
6. **`test_screen3_patient_search_and_authorized_profile`**:
   - Tests search by UHID, full name, and phone.
   - Asserts retrieval of authorized demographic profile and appointment history.
7. **`test_screen3_receptionist_strictly_blocked_from_clinical_notes`**:
   - Asserts that front-desk receptionists attempting to access clinical notes, symptoms, diagnoses, or prescriptions receive an immediate `403 Forbidden` (Special Rule 2.3).
8. **`test_end_to_end_reception_to_doctor_lifecycle`**:
   - Verifies the full cross-module progression: Walk-in registered -> Live waiting queue -> Called by doctor -> In Consultation -> Completed.

---

## 4. Concurrency & Race-Condition Test Plan

### 3.1 Objective
Verify that under high burst load (e.g., multiple receptionist windows or simultaneous online bookings checking in):
1. No two patients are ever assigned the same token number.
2. The queue sequence is strictly contiguous and monotonically increasing.
3. Queue transitions adhere strictly to state machine constraints.

### 3.2 Methodology (`test_queue_race_conditions.py`)
- Spin up 20 simultaneous asynchronous tasks using `asyncio.gather`.
- Each task simulates a receptionist checking in a patient for the same doctor on the same day.
- Assertions:
  - All 20 requests succeed (or reject cleanly with capacity error if quota is full).
  - All returned token numbers are strictly unique (`len(set(tokens)) == 20`).
  - Range of tokens is exactly `[1..20]`.
  - Database table `queue_days.last_assigned_token == 20`.

---

## 4. Playwright End-to-End (E2E) Test Scenarios

### 4.1 Scenario 1: Walk-in Registration to Doctor Consultation
1. Receptionist logs in (`RECEPTIONIST`).
2. Registers new walk-in patient "Suresh Pradhan" (Phone: `+919876543210`).
3. Verifies auto-generated UHID format (`CF-202611-XXXXX`).
4. Assigns patient to "Dr. Subhashree Mohapatra" (Cardiology). Token #1 generated.
5. In a parallel browser tab, open Waiting Room TV display (`/display/tv`).
6. Doctor logs in (`DOCTOR`) on separate browser context.
7. Doctor clicks "Call Next Patient".
8. Assert: TV display highlights Dr. Mohapatra's cabin with Token #1, triggers chime and visual alert.
9. Doctor records vitals (BP: 120/80, Pulse: 72, Weight: 70kg, Height: 175cm -> BMI: 22.9).
10. Doctor records diagnosis "Essential Hypertension", prescribes "Amlodipine 5mg, 1-0-0, 30 days".
11. Doctor clicks "Finalize Consultation & Complete".
12. Assert: Token #1 moves to `COMPLETED`. TV display clears active token or advances.

### 4.2 Scenario 2: Trilingual Switching & Odia Script Rendering
1. Open Waiting Room TV display.
2. Toggle language to Odia (ଓଡ଼ିଆ).
3. Assert: All headers ("କ୍ୟାବିନ", "ଡାକ୍ତର", "ବର୍ତ୍ତମାନ ଚାଲିଥିବା ଟୋକନ", "ଅପେକ୍ଷାରତ") render correct Odia Unicode characters with zero fallback glyph boxes.
4. Toggle language to Hindi (हिन्दी).
5. Assert: All headers render standard Devanagari script.

---

## 5. Automated Verification Checklist

Before any phase is declared complete:
- [ ] Backend: `pytest` passes 100% with zero warnings or errors.
- [ ] Concurrency: `test_queue_race_conditions.py` passes under 20-thread load.
- [ ] Frontend: `npm run lint` and `npm run build` pass with zero TypeScript errors.
- [ ] Security: Cookie inspection confirms `HttpOnly`, `SameSite=Strict`, zero tokens in `localStorage`.
- [ ] Auditing: Verified that every PHI access created an append-only row in `audit_logs`.

---

## 6. PWA & Notification Infrastructure Tests (Phase 13)

- **Backend (`backend/tests/test_pwa_and_notifications.py`):**
  - Verifies automatic post-commit triggers for `BOOKING_CONFIRMATION`, `APPOINTMENT_CANCELLATION`, `QUEUE_CHANGED`, `TOKEN_CALLED`, and `FOLLOW_UP_REMINDER`.
  - Verifies `IN_APP` (`DELIVERED`) + external gateways (`SMS`, `EMAIL`, `WHATSAPP`) reporting `UNAVAILABLE` without credentials, and `SENT` when runtime env credentials are injected via `monkeypatch`.
  - Enforces strict zero-PHI payloads in follow-up reminders and `403 Forbidden` isolation on `TV_DISPLAY` and cross-patient notification reads.
- **Frontend (`frontend/src/components/__tests__/PWAAndNotifications.test.tsx`):**
  - Validates `frontend/public/manifest.webmanifest`, `192x192` + `512x512` PNG icons, and `frontend/public/sw.js` offline privacy blocks (`/api/*`, `/health`, and mutating methods return `503` without caching PHI).
  - Tests `beforeinstallprompt` install flow (`>=44px` touch target), offline/reconnecting network banner recovery, `NotificationCenter` read tracking + external provider `DELIVERY UNAVAILABLE` indicators, and server-confirmed booking guarantees.

---

## 7. Complete Full-Stack End-to-End Integration Suite (Phase 14)

- **Backend & Live WS/DB Persistence (`backend/tests/test_full_e2e_integration.py`):**
  - Executes Workflows 1–4 across real endpoints, `HttpOnly` cookies, CSRF tokens, RBAC/ABAC checks, WebSocket channel fan-out, and persisted database records (`patients`, `appointments`, `tokens`, `consultations`, `prescriptions`, `notifications`, `audit_logs`).
- **Frontend Workflow UI Integration (`frontend/src/components/__tests__/FullIntegration.test.tsx`):**
  - Verifies Patient self-registration -> login -> specialty -> doctor -> slot -> booking -> self check-in -> live queue tracker, Receptionist `HttpOnly` login gate, and live EN -> HI -> OR switching.
- **Live Server TCP Verification:** Verified against running `uvicorn` FastAPI server (`http://127.0.0.1` + `ws://127.0.0.1/api/v1/ws/queue`) across `doctor` and `tv` WebSocket sockets and real `httpx` HTTP sessions.

---

## 8. Senior QA Complete Functional & Edge-Case Report (Phase 15)

### 8.1 Test Cases Matrix (All 17 Modules & 16 Edge Cases)

| Coverage Area | Automated Test Verification | Status |
| :--- | :--- | :--- |
| **1–4. Auth, Patient, Doctor, Specialty** | `test_auth_and_rbac.py`, `test_patient_management.py`, `test_doctor_management.py`, `clinicflow.spec.ts` (#2, #3) | PASSED |
| **5–8. Appointments, Walk-In, Tokens, Separate Queues** | `test_appointment_management.py`, `test_queue_engine.py`, `test_reception_workflow.py`, `test_qa_edge_cases.py`, `clinicflow.spec.ts` (#3, #4) | PASSED |
| **9–12. Reception, Doctor Dashboard, Consultations, Rx** | `test_reception_workflow.py`, `test_doctor_consultation_emr.py`, `DoctorDashboard.test.tsx`, `clinicflow.spec.ts` (#4) | PASSED |
| **13–14. Waiting Room TV & Owner Reports** | `test_waiting_room_tv.py`, `test_owner_dashboard.py`, `WaitingRoomTV.test.tsx`, `OwnerDashboard.test.tsx`, `clinicflow.spec.ts` (#4, #5) | PASSED |
| **15–17. Multilingual (EN/HI/OR), PWA, Notifications** | `MultilingualSupport.test.tsx`, `PWAAndNotifications.test.tsx`, `test_pwa_and_notifications.py`, `clinicflow.spec.ts` (#1, #3, #5) | PASSED |
| **Edge: Duplicate Registration & MPI** | `test_qa_edge_cases.py::test_duplicate_patient_registration_and_mpi_detection` | PASSED |
| **Edge: Double Booking & Invalid Dates** | `test_qa_edge_cases.py::test_double_booking_and_invalid_appointment_dates_rejected` | PASSED |
| **Edge: Simultaneous Token Generation (12 Threads)** | `test_qa_edge_cases.py::test_simultaneous_token_generation_concurrency` | PASSED |
| **Edge: Doctor Unavailable / Leave / Cancel / No-Show / Skip** | `test_qa_edge_cases.py::test_doctor_unavailable_leave_cancellation_noshow_and_skipped_token` | PASSED |
| **Edge: DB Failure (503) / Invalid Session / RBAC / 422 Types** | `test_qa_edge_cases.py::test_database_failure_invalid_session_unauthorized_and_schema_validation`, `clinicflow.spec.ts` (#2) | PASSED |
| **Edge: Internet Disconnection & WS Reconnect** | `clinicflow.spec.ts` (#1, #3 offline booking guard, #4 TV offline/reconnect recovery), `WaitingRoomTV.test.tsx` | PASSED |

### 8.2 Passed Tests (Final Post-Fix Regression Summary)
- **Backend Pytest (`python -m pytest backend/tests -v`):** **126 / 126 PASSED** (`0` failed, `0` skipped), including `test_security_audit.py` (`3`), `test_backup_recovery.py` (`2`), and `test_production_readiness.py` (`3`).
- **Frontend Vitest (`npm --prefix frontend run test`):** **21 / 21 PASSED** across **6** test files (`0` failed, `0` skipped).
- **Frontend TypeScript + Build (`npm --prefix frontend run build`):** **PASSED** (`tsc && vite build`, exit code `0`, `0` TypeScript errors).
- **Playwright Real-Browser E2E (`npm --prefix frontend run test:e2e`):** **5 / 5 PASSED** in real Chromium across isolated `pw_e2e.db`, live `uvicorn`, Vite dev proxy, multi-context WebSocket sync, offline emulation, CSV download, and EN/HI/OR overflow validation.
- **Performance Acceptance Benchmark:** See [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) (`340 / 340` HTTP OK, `60 / 60` WS frames `100% <= 2s`, `0` duplicate tokens, `91.18%` combined HTTP `<= 2s` under single-writer SQLite burst).
- **Security Audit & Backup Recovery Matrix:** See [SECURITY.md](SECURITY.md) (Sections 7–9).

### 8.3 Failed Tests During Initial QA Discovery & Root-Cause Resolution
1. **`GET /health` returned HTTP 200 when DB probe failed** (caught by `test_qa_edge_cases.py`): Root cause — `get_health()` and `root_health()` always returned `UnifiedResponse` with implicit HTTP 200. Fixed -> Verified passing.
2. **`ClinicProfileUpdate(opening_time="99:99")` passed schema validation** (caught by `test_qa_edge_cases.py`): Root cause — regex `^\d{2}:\d{2}$` checked digit count only, not 24-hour clock bounds. Fixed -> Verified passing.
3. **Offline booking click in Patient Portal hung in `"Loading..."` spinner** (caught by `clinicflow.spec.ts` #3): Root cause — TanStack Query v5 `useMutation` defaults to `networkMode: 'online'`, pausing offline mutations indefinitely without calling `mutationFn` or `onError`. Fixed -> Verified passing.
4. **Receptionist Walk-In registration failed with HTTP `422`** (caught by `clinicflow.spec.ts` #4): Root cause — `WalkInRegistration.tsx` initialized `email: ''` and sent empty string to Pydantic `EmailStr` when email was omitted. Fixed -> Verified passing.
5. **Vitest attempted to execute Playwright `e2e/clinicflow.spec.ts`** (caught during regression run): Root cause — default Vitest glob matched `e2e/*.spec.ts`. Fixed -> Verified passing.
6. **Late-night IST (`23:45–23:55 IST`) schedule boundary in `test_full_e2e_integration.py`**: Root cause — `end_time="23:45:00"` had zero remaining slots for today after `23:45 IST`. Fixed schedule window (`00:00:00–23:59:00`, `slot_duration_mins=1`) -> Verified passing.

### 8.4 Fixed Defects
- **`backend/app/api/v1/endpoints/health.py` & `backend/app/main.py`:** Return `JSONResponse(status_code=503, ...)` when database connectivity is degraded (`success=False`), keeping zero-argument probe compatibility.
- **`backend/app/schemas/owner.py`:** Tightened `ClinicProfileUpdate.opening_time` and `closing_time` validation regex to `^([01]\d|2[0-3]):[0-5]\d$`.
- **`frontend/src/services/appointmentApi.ts` & `frontend/src/patient/DoctorDirectory.tsx`:** Added `ensureOnlineForMutation` guard, configured `networkMode: 'always'` on booking/check-in/cancel/reschedule mutations so offline submissions fail immediately instead of pausing infinitely, rendered `errorBanner` inside the Slot Picker modal, and suppressed the duplicate background banner while modal is open.
- **`frontend/src/reception/WalkInRegistration.tsx` & `backend/app/schemas/patient.py`:** Stripped blank optional strings on walk-in patient submission and added `@field_validator("email", mode="before")` to normalize empty strings to `None`.
- **`frontend/vitest.config.ts`:** Added `exclude: ['node_modules/**', 'e2e/**']` so Vitest and Playwright runners remain cleanly separated.

### 8.5 Remaining Defects
- None observed across all 17 tested modules and 16 edge cases (`0` failing tests).

### 8.6 Known Limitations
- Local development and CI verification run against SQLite (`clinicflow.db` / isolated `pw_e2e.db`), where PostgreSQL row-level `SELECT ... FOR UPDATE` semantics are guarded by serialized DB transactions and `_sqlite_lock`; multi-node production deployments must run full PostgreSQL concurrency validation in staging.
- External `SMS`, `EMAIL`, and `WHATSAPP` providers intentionally return `UNAVAILABLE` unless gateway credentials are configured in `.env`.
- The in-memory WebSocket connection manager assumes single-worker ASGI process execution; multi-worker horizontal scaling requires Redis pub/sub fan-out.
- Vite production bundling currently emits a chunk-size advisory (`~709.6 kB` single JS chunk > 500 kB) without code-splitting.


