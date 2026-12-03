# API Documentation & Interface Contracts
## ClinicFlow — REST & WebSocket Protocols

**Document Version:** 2.0.0  
**Base Path:** `/api/v1`  
**Protocol:** HTTPS / WSS  
**Data Format:** JSON (`application/json`)  
**Timezone Standard:** Timestamps in ISO 8601 UTC (`Z`), business inputs in `Asia/Kolkata`  
**Date:** November 2026

---

## 1. Authentication & Cookie Protocol

### 1.1 Secure Cookie Standards
To eliminate token theft via XSS vulnerabilities (Zero LocalStorage Rule in `AGENTS.md`), authentication tokens are delivered strictly via `HttpOnly`, `SameSite=Strict`, `Secure` cookies:
```http
Set-Cookie: access_token=eyJhbGciOiJIUzI1Ni...; Path=/api; HttpOnly; Secure; SameSite=Strict; Max-Age=900
Set-Cookie: refresh_token=4a7c8b0e1d...; Path=/api/v1/auth/refresh; HttpOnly; Secure; SameSite=Strict; Max-Age=604800
```

### 1.2 Unified Response Envelope
```json
{
  "success": true,
  "data": { ... },
  "message": "Operation completed successfully",
  "meta": {
    "timestamp": "2026-11-19T18:30:00Z",
    "request_id": "req-9b1deb4d"
  }
}
```

### 1.3 Standard Error Format
```json
{
  "success": false,
  "error": {
    "code": "RESOURCE_CONFLICT",
    "message": "Token #14 is already currently IN_CONSULTATION",
    "details": [
      { "field": "token_number", "issue": "Active state transition violation" }
    ]
  },
  "meta": {
    "timestamp": "2026-11-19T18:30:00Z",
    "request_id": "req-9b1deb4d"
  }
}
```

---

## 2. Complete REST API Specifications

### 2.1 Authentication & User Management (`/api/v1/auth`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `POST` | `/auth/login` | Public | Validates phone/password with sliding-window rate limit, sets HttpOnly cookies |
| `POST` | `/auth/refresh` | Authenticated (Cookie) | Rotates refresh token cookie and issues fresh access token cookie |
| `POST` | `/auth/logout` | Authenticated | Clears cookies (`Max-Age=0`) and records logout in `audit_logs` |
| `GET` | `/auth/me` | Authenticated | Returns current authenticated profile, clinic scope, and active roles (`401` if unauthenticated) |
| `GET` | `/auth/session` | Public (Cookie Check) | Non-throwing session status (`{authenticated, user}`) returning HTTP `200` for UI checks |
| `POST` | `/auth/register-patient` | Public | Patient self-registration: creates user, patient record with UHID, and consent |
| `POST` | `/auth/users` | `OWNER`, `SYSTEM_ADMIN` | Creates staff accounts (`DOCTOR`, `RECEPTIONIST`, `NURSE`, `TV_DISPLAY`) |
| `PATCH`| `/auth/users/{id}/status` | `OWNER`, `SYSTEM_ADMIN` | Toggles account active status (activation / immediate token deactivation) |
| `POST` | `/auth/password-reset/request` | Public | Issues 15-minute signed reset authorization token |
| `POST` | `/auth/password-reset/confirm` | Public | Verifies token and updates password using Argon2id encryption |
| `POST` | `/auth/mfa/setup` | Authenticated Staff | Generates TOTP secret, QR URI, and backup recovery codes |
| `POST` | `/auth/mfa/verify` | Authenticated Staff | Validates 6-digit TOTP verification code |

### 2.2 Verified Permission Test Matrix (RBAC & ABAC Enforcement)
The automated test suite in `backend/tests/test_auth_and_rbac.py` proves and enforces the following boundary matrix:

| Endpoint & Action | Method | Patient | Receptionist | Doctor | Clinic Owner | System Admin | Waiting Display | Anonymous |
|---|---|---|---|---|---|---|---|---|
| `/auth/login` | `POST` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** |
| `/auth/logout` | `POST` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | Deny (401) |
| `/auth/refresh` | `POST` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | Deny (401) |
| `/auth/me` | `GET` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | Deny (401) |
| `/auth/register-patient` | `POST` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** |
| `/auth/users` (create staff) | `POST` | Deny (403) | Deny (403) | Deny (403) | **Allow** | **Allow** | Deny (403) | Deny (401) |
| `/auth/users/{id}/status` | `PATCH` | Deny (403) | Deny (403) | Deny (403) | **Allow** | **Allow** | Deny (403) | Deny (401) |
| `/auth/password-reset/*` | `POST` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** |
| `/queue/tv-display` | `GET` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | Deny (401) |
| `/patients/{id}` (own record) | `GET` | **Allow** | **Allow** | **Allow** | **Allow** | **Allow** | Deny (403) | Deny (401) |
| `/patients/{id}` (other patient)| `GET` | **Deny (403)** | **Allow** | **Allow** | **Allow** | **Allow** | Deny (403) | Deny (401) |
| `/consultations/{id}/clinical-notes` | `GET` | Deny (403) | **Deny (403)** | **Allow** | **Deny (403)** | **Deny (403)** | Deny (403) | Deny (401) |
| `/queue/tokens` (issue token) | `POST` | Deny (403) | **Allow** | **Allow** | **Allow** | Deny (403) | Deny (403) | Deny (401) |
| `/admin/audit-logs` | `GET` | Deny (403) | Deny (403) | Deny (403) | **Allow** | **Allow** | Deny (403) | Deny (401) |

### 2.3 Specialties Management (`/api/v1/specialties`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `GET` | `/specialties` | Authenticated | List all clinic specialties with doctor counts (`is_active_only` filter) |
| `POST` | `/specialties` | `OWNER`, `SYSTEM_ADMIN` | Create new clinical specialty with unique code |
| `PATCH`| `/specialties/{id}` | `OWNER`, `SYSTEM_ADMIN` | Update specialty name, code, description, or active status |

### 2.4 Doctor & Specialty Management (`/api/v1/doctors`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `GET` | `/doctors` | Public / Patient / Staff | List doctors. For `PATIENT` and `TV_DISPLAY`, automatically filters available/active doctors only |
| `GET` | `/doctors/{id}` | Authenticated | Retrieve doctor master profile, primary & secondary specialties, weekly schedules, and leaves |
| `POST` | `/doctors` | `OWNER`, `SYSTEM_ADMIN` | Onboard new doctor: creates user with Argon2id hash, doctor profile, primary/secondary specialties |
| `PATCH`| `/doctors/{id}` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Update doctor profile. Doctors cannot edit fees, cabin room, or active status (Admin only) |
| `PATCH`| `/doctors/{id}/status` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Quick status toggle (`AVAILABLE`, `ON_BREAK`, `OFF_DUTY`, `IN_CONSULTATION`) |
| `PATCH`| `/doctors/{id}/deactivate` | `OWNER`, `SYSTEM_ADMIN` | Deactivate doctor profile and user account (hides from patient booking) |
| `PATCH`| `/doctors/{id}/activate` | `OWNER`, `SYSTEM_ADMIN` | Reactivate doctor profile and user account |
| `POST` | `/doctors/{id}/specialties` | `OWNER`, `SYSTEM_ADMIN` | Assign primary or secondary specialty to doctor |
| `DELETE`| `/doctors/{id}/specialties/{spec_id}` | `OWNER`, `SYSTEM_ADMIN` | Remove secondary specialty (prevented if doctor has only 1 specialty) |
| `POST` | `/doctors/{id}/schedules` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Add weekly shift schedule (enforces shift overlap conflict validation, HTTP 409) |
| `DELETE`| `/doctors/{id}/schedules/{sched_id}` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Remove weekly shift schedule |
| `POST` | `/doctors/{id}/leaves` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Schedule doctor leave/holiday (blocks appointment booking & slot generation) |
| `DELETE`| `/doctors/{id}/leaves/{leave_id}` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Cancel scheduled leave |
| `PATCH`| `/doctors/{id}/queue-settings` | `OWNER`, `SYSTEM_ADMIN`, `DOCTOR` (Self) | Configure `daily_token_limit`, `auto_call_next`, and `buffer_minutes` |
| `GET` | `/doctors/{id}/slots` | Public / Patient / Staff | Generate real-time available discrete time slots for a target date |

### 2.3 Patients & Master Patient Index (`/api/v1/patients`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `GET` | `/patients` | `RECEPTIONIST`, `DOCTOR`, `OWNER`, `SYSTEM_ADMIN` | Search patients by phone, UHID, or name (`q`, `uhid`, `phone`, `name`, `status`) |
| `POST` | `/patients` | `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN` | Register walk-in patient; generates sequential UHID `CF-YYYYMM-XXXXX` and logs treatment consent |
| `POST` | `/patients/check-duplicates` | `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN` | Pre-registration match detection (`EXACT_MATCH`, `SAME_PHONE_DIFFERENT_NAME`, `SAME_NAME_AND_DOB`) |
| `GET` | `/patients/{id}` | Staff (`RECEPTIONIST`, `DOCTOR`, `OWNER`), `PATIENT` (Self) | Demographic details with server-side ABAC isolation |
| `PATCH`| `/patients/{id}` | `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN` | Profile update with mandatory `correction_reason`; logs diff to `patient_corrections` & `audit_logs` |
| `GET` | `/patients/{id}/corrections` | Staff (`RECEPTIONIST`, `DOCTOR`, `OWNER`), `PATIENT` (Self) | Chronological audit history of demographic corrections |
| `GET` | `/patients/{id}/appointments` | Staff (`RECEPTIONIST`, `DOCTOR`, `OWNER`), `PATIENT` (Self) | Appointment booking history ordered by appointment date & time |
| `GET` | `/patients/{id}/consultations` | `DOCTOR`, `OWNER`, `SYSTEM_ADMIN`, `PATIENT` (Self) | Clinical consultation history (**Special Rule 2.3: 403 Forbidden for Receptionists**) |

### 2.4 Appointments & Scheduling (`/api/v1/appointments`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `POST` | `/appointments` | Public / Patient / Staff (`RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN`) | Book consultation. Validates doctor schedule, shift, holiday/leave, slot capacity (`daily_token_limit`, `max_online_slots`), prevents duplicate bookings for the same patient on the same day, reserves unarrived queue token (`is_arrived=False`, `status=RESERVED`), and executes atomic transactional commit. |
| `GET` | `/appointments` | Authenticated (`PATIENT` self, `RECEPTIONIST`, `DOCTOR`, `OWNER`, `SYSTEM_ADMIN`) | Filter and list appointments by `appointment_date`, `doctor_id`, `status`, and patient search query (`search`). Enforces ABAC isolation for patients. |
| `GET` | `/appointments/summary` | Staff (`RECEPTIONIST`, `DOCTOR`, `OWNER`, `SYSTEM_ADMIN`) | Real-time appointment KPI footfall metrics for target date (`total_appointments`, `confirmed_pending_arrival`, `checked_in_active_queue`, `completed`, `cancelled`, `no_show`). |
| `GET` | `/appointments/{id}` | Staff, `PATIENT` (Self) | Retrieve complete appointment record including patient demographics, doctor info, slot times, and linked token status. |
| `POST` | `/appointments/{id}/check-in` | `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN` | **Physical Arrival Check-in:** Front-desk verifies patient arrival. Sets appointment status to `CHECKED_IN`, activates linked token (`is_arrived=true`, `status=WAITING`, `checked_in_at=NOW()`), and supports emergency or senior citizen priority bumping (`is_priority=true`, `priority_reason`). |
| `POST` | `/appointments/{id}/cancel` | `PATIENT` (Self), `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN` | Cancel appointment with mandatory reason (`cancellation_reason`). Releases slot and cancels associated unarrived queue token. Cancelled slot becomes immediately available for other patients. |
| `POST` | `/appointments/{id}/reschedule` | `PATIENT` (Self), `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN` | Atomic rescheduling: validates target date schedule, holidays, and slot availability; creates child appointment (`rescheduled_from_id`), cancels original appointment and its reserved token, and reserves new slot and token atomically. |
| `POST` | `/appointments/{id}/no-show` | `RECEPTIONIST`, `DOCTOR`, `OWNER`, `SYSTEM_ADMIN` | Mark patient no-show (`status=NO_SHOW`) when patient does not report for scheduled slot; cancels linked unarrived token. |

### 2.5 Authoritative Queue Engine (`/api/v1/queues`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `GET` | `/queues/today` | Public (Display), Staff | Snapshot of all doctor queues today for clinic |
| `GET` | `/queues/doctor/{doctor_id}` | `DOCTOR`, `RECEPTIONIST` | Ordered active waiting tokens for doctor |
| `POST` | `/queues/token/walk-in` | `RECEPTIONIST` | Allocate sequential token for walk-in patient (`is_arrived=true`) |
| `POST` | `/queues/token/{id}/call` | `DOCTOR` | Advance queue: mark token `CALLED` & broadcast TV chime |
| `POST` | `/queues/token/{id}/start` | `DOCTOR` | Mark token `IN_CONSULTATION` |
| `POST` | `/queues/token/{id}/hold` | `DOCTOR` | Mark token `ON_HOLD` (e.g. pending lab investigations) |
| `POST` | `/queues/token/{id}/complete`| `DOCTOR` | Mark consultation complete and ready for next patient |
| `POST` | `/queues/token/{id}/no-show` | `DOCTOR`, `RECEPTIONIST`| Mark patient no-show |
| `POST` | `/queues/token/{id}/priority`| `RECEPTIONIST`, `DOCTOR`, `OWNER`| Bump priority (emergency / senior) with mandatory reason |

### 2.6 Triage Vitals (`/api/v1/vitals`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `POST` | `/vitals` | `NURSE`, `DOCTOR` | Record patient vitals (BP, Pulse, Temp, SpO2, Height, Weight, BMI) |
| `GET` | `/vitals/patient/{patient_id}`| `DOCTOR`, `NURSE` | Historical vitals readings for clinical evaluation |

### 2.7 Consultations & EMR (`/api/v1/consultations`)
All clinical consultation endpoints enforce `Cache-Control: no-store, no-cache, must-revalidate, private` (Rule 16) and strictly reject `RECEPTIONIST` role access with `403 Forbidden` (Rule 2.3).
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `POST` | `/consultations/draft` | `DOCTOR`, `OWNER`, `SYSTEM_ADMIN` | Save or update draft consultation, vitals (auto-BMI), and diagnoses without completing queue token |
| `POST` | `/consultations/finalize` | `DOCTOR`, `OWNER`, `SYSTEM_ADMIN` | Atomically save & finalize consultation (`is_finalized=true`), issue HMAC-signed prescription with QR code, and mark token/appointment `COMPLETED` |
| `POST` | `/consultations/{id}/addendum`| `DOCTOR`, `OWNER`, `SYSTEM_ADMIN` | Append timestamped addendum preserving original finalized notes and doctor authorship |
| `GET` | `/consultations/patient/{patient_id}/history` | `DOCTOR`, `OWNER`, `PATIENT` (Self) | Retrieve longitudinal EMR: prior visits, prescriptions, vitals, diagnoses (**403 for Receptionist**) |
| `GET` | `/consultations/doctor/{doctor_id}/completed-today` | `DOCTOR` (Self), `OWNER`, `SYSTEM_ADMIN` | List consultations finalized by doctor today (IST) |
| `GET` | `/consultations/token/{token_id}` | `DOCTOR` (Self), `OWNER`, `SYSTEM_ADMIN` | Retrieve existing draft or finalized consultation linked to active queue token |
| `GET` | `/consultations/{id}` | `DOCTOR`, `OWNER`, `PATIENT` (Self) | View complete consultation record (**403 for Receptionist**) |

### 2.8 Prescriptions (`/api/v1/prescriptions`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `GET` | `/prescriptions/{rx_number}/verify` | Public | Public cryptographic QR verification view with masked patient identity (Rule 11) |
| `GET` | `/prescriptions/{rx_number}` | `DOCTOR`, `OWNER`, `PATIENT` (Self) | Full signed prescription retrieval with medication items (**403 for Receptionist**) |

### 2.9 Owner Administration & Analytics (`/api/v1/admin`)
| Method | Endpoint | RBAC Role | Description |
|---|---|---|---|
| `GET` | `/admin/metrics/daily` | `OWNER` | Patient footfall, wait times, consult durations, peak hours |
| `GET` | `/admin/audit-logs` | `OWNER` | Filterable immutable audit log viewer |
| `POST` | `/admin/users` | `OWNER` | Provision staff accounts (Doctor, Receptionist, Nurse) |
| `PATCH`| `/admin/users/{id}/status` | `OWNER` | Activate or deactivate staff access |

---

## 3. Real-Time WebSocket Interface

### 3.1 Endpoint
`WSS /api/v1/ws/queue?clinic_id={clinic_id}&channel={tv|doctor|reception|patient}`

### 3.2 Outbound Event Schemas

#### Event 1: `QUEUE_SNAPSHOT` (Sent upon initial connection)
```json
{
  "event": "QUEUE_SNAPSHOT",
  "clinic_id": "8e3b8b1a-...",
  "timestamp": "2026-11-19T18:35:00+05:30",
  "queues": [
    {
      "doctor_id": "d-90218",
      "doctor_name": "Dr. Subhashree Mohapatra",
      "specialty": "Cardiology",
      "room_number": "Cabin 102",
      "status": "IN_CONSULTATION",
      "current_serving": {
        "token_number": 8,
        "display_token": "CRD-008",
        "patient_name_masked": "P*** K***"
      },
      "waiting_count": 5,
      "next_tokens": ["CRD-009", "CRD-010", "CRD-011"]
    }
  ]
}
```

#### Event 2: `TOKEN_CALLED` (Broadcast when doctor calls patient)
```json
{
  "event": "TOKEN_CALLED",
  "token_id": "t-109283",
  "token_number": 8,
  "display_token": "CRD-008",
  "doctor_id": "d-90218",
  "doctor_name": "Dr. Subhashree Mohapatra",
  "room_number": "Cabin 102",
  "announcements": {
    "en": "Token number CRD-008, please proceed to Cabin 102, Dr. Subhashree Mohapatra",
    "hi": "टोकन संख्या CRD-008, कृपया केबिन 102, डॉक्टर शुभश्री महापात्रा के पास जाएं",
    "or": "ଟୋକନ ନମ୍ବର CRD-008, ଦୟାକରି କ୍ୟାବିନ 102, ଡାକ୍ତର ଶୁଭଶ୍ରୀ ମହାପାତ୍ରଙ୍କ ପାଖକୁ ଯାଆନ୍ତୁ"
  },
  "timestamp": "2026-11-19T18:35:10+05:30"
}
```

#### Event 3: `TOKEN_STATUS_CHANGED` (State diff)
```json
{
  "event": "TOKEN_STATUS_CHANGED",
  "doctor_id": "d-90218",
  "token_number": 8,
  "display_token": "CRD-008",
  "old_status": "CALLED",
  "new_status": "IN_CONSULTATION",
  "waiting_count": 4,
  "timestamp": "2026-11-19T18:35:45+05:30"
}
```

### 3.3 Heartbeat Ping/Pong
- Server sends: `{"type": "PING"}` every 30 seconds.
- Client responds: `{"type": "PONG"}`. If missed twice, connection is dropped and resources freed.

---

## 4. Queue Management & Token Engine Endpoints (`/api/v1/queues`)

| Method | Endpoint | Description | Permitted Roles |
|---|---|---|---|
| `POST` | `/api/v1/queues/walkin` | Atomically issues walk-in token and checks into daily queue | `RECEPTIONIST`, `ADMIN`, `OWNER` |
| `POST` | `/api/v1/queues/call-next/{doctor_id}` | Advances queue: calls next patient, emits trilingual broadcast | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/recall` | Re-announces/recalls currently called patient | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/start-consultation` | Transitions token from CALLED to IN_CONSULTATION | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/complete` | Completes consultation and frees cabin | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/skip` | Skips absent patient with clinical reason | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/return` | Reinstates skipped patient following clinic return policy | `DOCTOR`, `RECEPTIONIST`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/hold` | Places token on hold while awaiting lab/investigation reports | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/cancel` | Cancels token (number is never reused) | `DOCTOR`, `RECEPTIONIST`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/no-show` | Marks token as NO_SHOW | `DOCTOR`, `RECEPTIONIST`, `ADMIN` |
| `POST` | `/api/v1/queues/tokens/{token_id}/priority` | Authorized emergency priority override | `DOCTOR`, `RECEPTIONIST`, `ADMIN`, `OWNER` |
| `POST` | `/api/v1/queues/doctor/{doctor_id}/pause` | Pauses doctor's active daily queue | `DOCTOR`, `ADMIN` |
| `POST` | `/api/v1/queues/doctor/{doctor_id}/resume` | Resumes paused doctor queue | `DOCTOR`, `ADMIN` |
| `GET`  | `/api/v1/queues/doctor/{doctor_id}` | Retrieves doctor desk comprehensive queue snapshot | `DOCTOR`, `RECEPTIONIST`, `ADMIN`, `OWNER` |
| `GET`  | `/api/v1/queues/tv-display` | Retrieves authenticated Waiting Room TV snapshot (`screen_code` optional, PHI masked) | `TV_DISPLAY`, `DOCTOR`, `NURSE`, `RECEPTIONIST`, `ADMIN`, `OWNER` |
| `GET`  | `/api/v1/queues/policy` | Retrieves clinic queue ordering & return policy | `ALL` |
| `PATCH` | `/api/v1/queues/policy` | Updates clinic queue ordering & return policy | `ADMIN`, `OWNER` |
| `WS`   | `/api/v1/ws/queue` | WebSocket connection for live TV, doctor, and patient channels (`?clinic_id=&channel=tv&screen_code=`) | `PUBLIC`, `ALL` |

---

## 5. Waiting Room TV Display Endpoints (`/api/v1/tv-displays`)

| Method | Endpoint | Description | Permitted Roles |
|---|---|---|---|
| `GET` | `/api/v1/tv-displays` | Lists configured TV display screens for the clinic (`screen_code`, `layout_mode`, `visible_doctor_ids`) | `TV_DISPLAY`, `OWNER`, `SYSTEM_ADMIN`, `RECEPTIONIST`, `DOCTOR` |
| `POST` | `/api/v1/tv-displays` | Creates a new TV screen configuration (`SINGLE_DOCTOR`, `TWO_DOCTORS`, `MULTI_COLUMN`, announcements) | `OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `PATCH` | `/api/v1/tv-displays/{display_id}` | Updates visible doctors, layout mode, masked-name privacy setting, or clinic announcements | `OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `DELETE` | `/api/v1/tv-displays/{display_id}` | Removes a TV display configuration | `OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `GET` | `/api/v1/tv-displays/live` | Retrieves authenticated Waiting Room TV snapshot filtered by `screen_code` (`Cache-Control: no-store`, zero PII/PHI) | `TV_DISPLAY`, `OWNER`, `SYSTEM_ADMIN`, `RECEPTIONIST`, `DOCTOR`, `NURSE` |

---

## 6. Clinic Owner Administration & Operational Reports (`/api/v1/owner`)

| Method | Endpoint | Description | Permitted Roles |
|---|---|---|---|
| `GET` | `/api/v1/owner/reports` | Generates `DAILY`, `WEEKLY`, or `MONTHLY` operational report (`target_date`, optional `doctor_id`) calculated from persisted DB records (zero PHI/PII) | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `GET` | `/api/v1/owner/reports/export` | Exports permitted aggregate operational report (`csv` or `json`) with `OWNER_REPORT_EXPORTED` audit entry | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `GET` | `/api/v1/owner/settings` | Retrieves Clinic Profile, Timings, Queue Policies, Appointment Limits, Language Defaults, Waiting Room & Notification Preferences | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `PATCH` | `/api/v1/owner/clinic-profile` | Updates clinic contact profile, opening/closing timings (`HH:MM`), and working days | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `PATCH` | `/api/v1/owner/settings` | Updates queue policies, appointment limits, language defaults (`en`/`hi`/`or`), waiting room settings, and notification preferences | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `GET` | `/api/v1/owner/staff` | Lists clinic receptionist, nurse, TV display, and admin accounts | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `POST` | `/api/v1/owner/staff` | Creates a new receptionist or operations staff user account | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |
| `PATCH` | `/api/v1/owner/staff/{user_id}` | Updates receptionist/staff contact details or toggles account activation | `OWNER`, `CLINIC_OWNER`, `SYSTEM_ADMIN`, `ADMIN` |

---

## 7. Notifications, In-App Feed & External Delivery Tracking (`/api/v1/notifications`)

Supports automated event dispatch (`BOOKING_CONFIRMATION`, `APPOINTMENT_CANCELLATION`, `QUEUE_CHANGED`, `TOKEN_CALLED`, `FOLLOW_UP_REMINDER`), strict zero-PHI payloads, and honest `"UNAVAILABLE"` tracking when SMS/Email/WhatsApp credentials are not configured.

| Method | Endpoint | Description | Permitted Roles |
|---|---|---|---|
| `GET` | `/api/v1/notifications/in-app` | Retrieves user/clinic `IN_APP` notification feed and unread count (`Cache-Control: no-store`) | `OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT` (`TV_DISPLAY` blocked `403`) |
| `PATCH` | `/api/v1/notifications/{notification_id}/read` | Marks an authorized in-app notification as read (CSRF validated) | `OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT` (own records only) |
| `POST` | `/api/v1/notifications/mark-all-read` | Marks all unread notifications for the caller as read (CSRF validated) | `OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT` |
| `GET` | `/api/v1/notifications/providers` | Returns runtime availability (`AVAILABLE` / `UNAVAILABLE`) for SMS, Email, and WhatsApp gateways without exposing secrets | `OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT` (`TV_DISPLAY` blocked `403`) |
| `GET` | `/api/v1/notifications/delivery-logs` | Retrieves multi-channel notification delivery logs (`DELIVERED`, `SENT`, `UNAVAILABLE`, `FAILED`, `PENDING`) filtered by role | `OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT` (`TV_DISPLAY` blocked `403`) |
| `POST` | `/api/v1/notifications/follow-up-reminder` | Manually triggers a zero-PHI follow-up visit reminder notification | `DOCTOR`, `RECEPTIONIST`, `OWNER`, `SYSTEM_ADMIN`, `CLINIC_OWNER`, `ADMIN` |

---

## 8. Patient Self-Check-In, Live Queue Tracker & Public Directory Integration (`/api/v1/queues/my-status`)

| Method | Endpoint | Description | Permitted Roles |
|---|---|---|---|
| `GET` | `/api/v1/specialties` | Lists specialties (public callers, patients, and TV see active specialties only) | Public (optional auth) & All Roles |
| `GET` | `/api/v1/doctors` | Lists doctors (public callers, patients, and TV see active/available doctors only) | Public (optional auth) & All Roles |
| `GET` | `/api/v1/doctors/{doctor_id}/slots` | Computes real-time available discrete IST slots marking elapsed today slots and cap limits | Public (optional auth) & All Roles |
| `POST` | `/api/v1/appointments/{appointment_id}/check-in` | Confirms physical arrival and activates token (`WAITING`); `PATIENT` restricted strictly via ABAC to own same-day appointment | `RECEPTIONIST`, `PATIENT` (own today apt), `OWNER`, `SYSTEM_ADMIN` |
| `GET` | `/api/v1/queues/my-status` | Returns privacy-safe live token status (`display_token`, `token_status`, `current_serving_token`, `patients_ahead`, `estimated_wait_minutes`) strictly for caller's own tokens | `PATIENT`, `OWNER`, `SYSTEM_ADMIN`, `CLINIC_OWNER`, `ADMIN` |
| `WS` | `/api/v1/ws/queue` | Real-time WebSocket stream delivering initial `QUEUE_SNAPSHOT` and clinic-wide non-PHI queue diffs (`TOKEN_GENERATED`, `TOKEN_CHECKED_IN`, `TOKEN_CALLED`, `TOKEN_STATUS_CHANGED`, `CONSULTATION_COMPLETED`, etc.) across `tv`, `doctor`, `reception`, `patient`, and `all` channels | Clinic WebSocket Subscribers |



