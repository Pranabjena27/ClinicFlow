# Technical Architecture Document
## ClinicFlow — Production Multi-Specialty Clinic Management & Real-Time Queue System

**Document Version:** 2.0.0  
**Status:** Approved Technical Architecture  
**Author:** Senior Full-Stack Software Architect  
**Clinic Context:** 10+ Doctors, 100+ Patients/Day, Multi-Specialty Outpatient Facility  
**Timezone Standard:** `Asia/Kolkata` (IST, UTC+05:30)  
**Date:** November 2026  

---

## Table of Contents
1. [Executive Summary & Core Architectural Principles](#1-executive-summary--core-architectural-principles)
2. [Frontend Architecture](#2-frontend-architecture)
3. [Backend Architecture (Modular Monolith)](#3-backend-architecture-modular-monolith)
4. [PostgreSQL Database Architecture](#4-postgresql-database-architecture)
5. [Authentication & Session Architecture](#5-authentication--session-architecture)
6. [Role-Based & Resource-Based Permission Architecture (RBAC & ABAC)](#6-role-based--resource-based-permission-architecture-rbac--abac)
7. [Doctor-Specific Queue Architecture](#7-doctor-specific-queue-architecture)
8. [Appointment Lifecycle & Token Separation](#8-appointment-lifecycle--token-separation)
9. [Token Lifecycle & State Machine](#9-token-lifecycle--state-machine)
10. [Real-Time WebSocket Architecture](#10-real-time-websocket-architecture)
11. [Medical Record & EMR Architecture](#11-medical-record--emr-architecture)
12. [Notification & Audio Chime Architecture](#12-notification--audio-chime-architecture)
13. [Multilingual Architecture (English, Hindi, Odia)](#13-multilingual-architecture-english-hindi-odia)
14. [Logging & Audit Architecture](#14-logging--audit-architecture)
15. [Backup, Disaster Recovery & High Availability](#15-backup-disaster-recovery--high-availability)
16. [Production Deployment & Containerization](#16-production-deployment--containerization)
17. [Architectural Risks, Missing Requirements & Decisions for Clinic Approval](#17-architectural-risks-missing-requirements--decisions-for-clinic-approval)

---

## 1. Executive Summary & Core Architectural Principles

ClinicFlow is engineered as a high-reliability, low-latency, modular monolithic healthcare platform designed for high-traffic multi-specialty clinics.

### Key Architectural Tenets:
- **Separation of Concerns:** Clear demarcation between Frontend (React SPA) and Backend (FastAPI REST/WSS).
- **Single Centralized Database:** PostgreSQL 15+ operates as the single authoritative source of truth.
- **Strict Decoupling of Appointments and Tokens:** An appointment represents a scheduled calendar booking; a token represents a real-time physical waiting entity. An online booking reserves a token upon confirmation, but **remains in an unarrived state until reception check-in**.
- **Independent Queue Partitions:** Every doctor maintains an isolated daily queue partition (`queue_days`). Actions in Doctor A's cabin never block or re-order Doctor B's queue.
- **Zero LocalStorage Tokens:** To prevent token exfiltration via Cross-Site Scripting (XSS), authentication tokens are issued strictly in `HttpOnly`, `SameSite=Strict`, `Secure` cookies.
- **Strict Timezone Handling:** All persistent timestamps are stored in UTC (`TIMESTAMPTZ`); all application business logic, calendar slots, token counters, and UI displays evaluate in `Asia/Kolkata`.

```
+----------------------------------------------------------------------------------------------------+
|                                    CLINICFLOW UNIFIED SYSTEM TOPOLOGY                              |
+----------------------------------------------------------------------------------------------------+
|                                                                                                    |
|  [Clients]                                                                                         |
|  +--------------------+  +--------------------+  +--------------------+  +-----------------------+ |
|  | Public Patient Web |  | Front Desk Desk    |  | Doctor EMR Console |  | Waiting Hall TV       | |
|  | (Booking & Status) |  | (Walk-in & Queue)  |  | (Consult & Rx)     |  | (Multilingual Chime)  | |
|  +---------+----------+  +---------+----------+  +---------+----------+  +-----------+-----------+ |
|            |                       |                       |                         |             |
|            +-----------------------+-----------------------+-------------------------+             |
|                                    | HTTPS (REST API) & WSS (WebSockets)                           |
|                                    v                                                               |
|  [Gateway Tier]                                                                                    |
|  +-----------------------------------------------------------------------------------------------+ |
|  | Nginx Edge Proxy (TLS 1.3 Termination, Static Asset Caching, WebSocket Upgrades, Rate Limits)  | |
|  +-------------------------------------------------+---------------------------------------------+ |
|                                                    | Reverse Proxy Pass                            |
|                                                    v                                               |
|  [Backend Application: Python FastAPI Modular Monolith]                                            |
|  +-----------------------------------------------------------------------------------------------+ |
|  |  Middleware: CORS, Security Headers, Rate Limiter, Audit Context, Auth Cookie Extractor       | |
|  +-----------------------------------------------------------------------------------------------+ |
|  |  API Routers (/api/v1/auth, /clinics, /doctors, /patients, /appointments, /queues, /emr, /ws) | |
|  +-----------------------------------------------------------------------------------------------+ |
|  |  Service Layer: Core Business Logic, State Machine Guards, Transactional Boundaries          | |
|  +-----------------------------------------------------------------------------------------------+ |
|  |  Repository Layer: Encapsulated SQLAlchemy 2 Queries, Eager Joins, Pessimistic Locking       | |
|  +-------------------------------------------------+---------------------------------------------+ |
|                                                    | Synchronous SQLAlchemy 2 Driver (psycopg2 / SQLite) |
|                                                    v                                               |
|  [Persistence Tier: PostgreSQL 15+]                                                                |
|  +-----------------------------------------------------------------------------------------------+ |
|  |  Centralized Clinic Relational Database                                                       | |
|  |  - Clinics, Users, Doctors, Schedules, Patients (UHID)                                        | |
|  |  - Appointments (Scheduled) & Queue Days / Queue Entries (Physical Tokens)                     | |
|  |  - EMR: Consultations (Locked post-finalization), Vitals, Prescriptions, Medications          | |
|  |  - Immutable Security & Compliance Audit Log Partition                                       | |
|  +-----------------------------------------------------------------------------------------------+ |
+----------------------------------------------------------------------------------------------------+
```

---

## 2. Frontend Architecture

### 2.1 Technology Stack & Design System
- **Framework:** React 18+ with TypeScript (Strict mode enabled, `"noImplicitAny": true`).
- **Styling & Layout:** Tailwind CSS with custom design tokens adhering to hospital UI standards (high contrast, accessible typography, color-coded clinical status indicators).
- **Routing:** React Router v6 with authenticated route wrappers (`ProtectedRoute`, `RoleGuard`).
- **Server State & Caching:** TanStack Query (React Query) v5 for data fetching, optimistic mutations, and cache invalidation.
- **Client/UI State:** Zustand for lightweight client state (sidebar toggles, active language selection, audio mute status).
- **Icons & Visuals:** Lucide React for consistent clinical iconography.

### 2.2 Component Hierarchy & Structure
```
frontend/src/
├── components/
│   ├── ui/                    # Reusable atomic design components
│   │   ├── Button.tsx
│   │   ├── Input.tsx
│   │   ├── Badge.tsx          # Status badges (Waiting, In-Consultation, etc.)
│   │   ├── Modal.tsx
│   │   └── Card.tsx
│   ├── layout/                # Shell wrappers
│   │   ├── AppHeader.tsx      # Language selector, user profile, clinic branding
│   │   ├── Sidebar.tsx        # Role-filtered navigation links
│   │   └── MainLayout.tsx
│   └── common/                # Utility components
│       ├── ProtectedRoute.tsx # RBAC route shield
│       ├── ErrorBoundary.tsx  # Graceful UI crash containment
│       └── LoadingSpinner.tsx
├── hooks/
│   ├── useAuth.ts             # Session inspection, login, logout
│   ├── useQueueSocket.ts      # WebSocket connection, automatic reconnect & audio trigger
│   └── useDebounce.ts
├── pages/
│   ├── auth/Login.tsx         # Clean credential authentication
│   ├── reception/             # Front-desk intake & queue operations
│   │   ├── ReceptionDesk.tsx
│   │   ├── WalkinModal.tsx
│   │   └── TokenPrintSlip.tsx
│   ├── doctor/                # Doctor clinical console
│   │   ├── DoctorDashboard.tsx
│   │   ├── QueueSidebar.tsx
│   │   ├── ConsultationRoom.tsx
│   │   └── PrescriptionDrawer.tsx
│   ├── tv/                    # Multilingual waiting room display
│   │   └── WaitingRoomTV.tsx
│   └── admin/                 # Owner reporting & staff management
│       ├── AdminDashboard.tsx
│       └── AuditLogs.tsx
```

### 2.3 Strict Business Logic Separation
In accordance with Rule 7 of `AGENTS.md`, React components are purely representational. Custom hooks (`useQueueOperations`, `useConsultationNotes`, `usePatientRegistration`) encapsulate API calls, optimistic updates, and form submissions.

---

## 3. Backend Architecture (Modular Monolith)

### 3.1 Technology Foundation
- **Framework:** Python 3.11+ / FastAPI for high-throughput asynchronous execution.
- **Data Validation & Schemas:** Pydantic v2 with strict type coercion and sanitization.
- **ORM & Data Layer:** SQLAlchemy 2.0 using the asynchronous `asyncpg` driver and typed `Mapped[...]` attributes.
- **Database Migrations:** Alembic with explicit reversible migration scripts.

### 3.2 Modular Monolith Domain Boundaries
Modules communicate exclusively through service interfaces:
1. `app.domain.clinics`: Clinic profile, operational hours, room configurations.
2. `app.domain.auth`: Credentials, sessions, password policies, JWT generation.
3. `app.domain.doctors`: Rosters, qualifications, consultation fees, shift availability.
4. `app.domain.patients`: Master Patient Index (MPI), UHID generator, duplicate detection.
5. `app.domain.appointments`: Online/desk scheduling, slot allocation, check-in conversion.
6. `app.domain.queues`: Daily queue partitions, atomic token issuance, FSM transitions, WebSocket push.
7. `app.domain.consultations`: Triage vitals (auto-BMI), clinical notes, ICD-10 diagnoses, lock mechanics.
8. `app.domain.prescriptions`: Medication catalog, dosage calculation, tamper-evident PDF generator.
9. `app.domain.audit`: Immutable compliance logging.

---

## 4. PostgreSQL Database Architecture

### 4.1 Storage & Collation Standards
- **Database Engine:** PostgreSQL 15+.
- **Encoding & Collation:** `UTF-8` universally to properly store Odia (ଓଡ଼ିଆ) and Hindi (हिन्दी) patient names, addresses, and instructions.
- **Timezone:** Cluster runs in UTC; timestamps stored as `TIMESTAMPTZ`.

### 4.2 Relational Model & Partitioning Strategy
```mermaid
erDiagram
    CLINICS ||--o{ USERS : employs
    CLINICS ||--o{ DOCTORS : hosts
    CLINICS ||--o{ PATIENTS : registers
    CLINICS ||--o{ QUEUE_DAYS : operates
    
    USERS ||--o| DOCTORS : links_profile
    USERS ||--o{ AUDIT_LOGS : performs
    
    DOCTORS ||--o{ DOCTOR_SCHEDULES : configures
    DOCTORS ||--o{ APPOINTMENTS : books_for
    DOCTORS ||--o{ QUEUE_DAYS : owns_daily_queue
    DOCTORS ||--o{ CONSULTATIONS : conducts
    DOCTORS ||--o{ PRESCRIPTIONS : signs

    PATIENTS ||--o{ APPOINTMENTS : schedules
    PATIENTS ||--o{ QUEUE_ENTRIES : waits_as
    PATIENTS ||--o{ PATIENT_VITALS : records
    PATIENTS ||--o{ CONSULTATIONS : receives
    PATIENTS ||--o{ PRESCRIPTIONS : receives

    APPOINTMENTS ||--o| QUEUE_ENTRIES : reserves_or_spawns

    QUEUE_DAYS ||--o{ QUEUE_ENTRIES : contains

    CONSULTATIONS ||--o| QUEUE_ENTRIES : fulfills
    CONSULTATIONS ||--o| PRESCRIPTIONS : prescribes
    CONSULTATIONS ||--o{ CONSULTATION_DIAGNOSES : diagnoses
    
    PRESCRIPTIONS ||--o{ PRESCRIPTION_ITEMS : contains
```

### 4.3 Pessimistic Concurrency Locking Strategy
To fulfill Rule 14 of `AGENTS.md` ("Never generate duplicate active tokens"), the queue counter increment uses PostgreSQL row-level locking:
```sql
-- Atomic token reservation during check-in or walk-in issuance:
SELECT last_assigned_token 
FROM queue_days 
WHERE doctor_id = :doctor_id AND queue_date = :today 
FOR UPDATE;

UPDATE queue_days 
SET last_assigned_token = last_assigned_token + 1 
WHERE id = :queue_day_id;
```
A database unique constraint `UNIQUE (queue_day_id, token_number)` acts as an ironclad defense against any sequence overlap.

---

## 5. Authentication & Session Architecture

### 5.1 The Zero-LocalStorage Rule Implementation
JWT tokens stored in `localStorage` or `sessionStorage` are completely vulnerable to cross-site script theft. ClinicFlow enforces strict HTTP-only cookies:

```mermaid
sequenceDiagram
    autonumber
    actor Client as Browser (React)
    participant API as FastAPI Backend
    participant DB as PostgreSQL

    Client->>API: POST /api/v1/auth/login {identifier, password}
    API->>DB: Query user by phone/email
    DB-->>API: User record + Argon2id hash
    API->>API: Verify password hash & check account status
    API->>API: Generate Access JWT (15 min) & Refresh Token (7 days)
    API->>DB: Store hashed refresh token session
    API-->>Client: 200 OK + Set-Cookie: access_token (HttpOnly, SameSite=Strict)<br/>Set-Cookie: refresh_token (HttpOnly, Path=/api/v1/auth/refresh)
    Note over Client,API: JavaScript CANNOT read tokens. Cookies sent automatically by browser.
```

### 5.2 Token Characteristics
- **`access_token`:** Valid for 15 minutes. Payload: `{sub: user_id, role: role, clinic_id: clinic_id, exp: ...}`. Cookie Path: `/api`.
- **`refresh_token`:** Valid for 7 days. Cryptographically random 256-bit entropy token. Stored hashed with Argon2id in the database. Cookie Path: `/api/v1/auth/refresh`. Rotated upon every refresh.
- **Environment Dynamic Flags:**
  - Production / Staging: `Secure = True`, `SameSite = "Strict"`.
  - Development (`localhost`): `Secure = False`, `SameSite = "Lax"`.

---

## 6. Role-Based & Resource-Based Permission Architecture (RBAC & ABAC)

### 6.1 Role Definitions
- **`OWNER` (Medical Director / Administrator):** Complete clinic operational access, doctor scheduling, fee setting, staff account provisioning, and audit log analysis.
- **`DOCTOR` (Specialist):** Queue control (calling/completing patients), vital inspection, consultation note entry, diagnostic coding, digital prescription signing.
- **`RECEPTIONIST` (Front Desk):** Patient registration, appointment scheduling, arrival check-in, token printing, priority bumping. **Strictly blocked from reading clinical notes or diagnoses.**
- **`NURSE` (Triage Assistant):** Patient vital signs entry (BP, Pulse, Temperature, SpO2, Height, Weight, BMI), queue visibility.
- **`PATIENT`:** Personal profile management, online appointment booking, live queue position tracking, personal prescription downloads.
- **`TV_DISPLAY`:** Unprivileged machine account scoped to display real-time queue states and play audiovisual announcements.

### 6.2 Permission Enforcement Matrix

| Domain Resource / Action | `OWNER` | `DOCTOR` | `RECEPTIONIST` | `NURSE` | `PATIENT` | `TV_DISPLAY` |
|---|---|---|---|---|---|---|
| Register Walk-in Patient | Allowed | Allowed | **Allowed** | Denied | Denied | Denied |
| Book Online Appointment | Allowed | Denied | Allowed | Denied | **Allowed (Own)** | Denied |
| Check-in Patient & Issue Live Token | Allowed | Denied | **Allowed** | Denied | Denied | Denied |
| Advance Doctor Queue (Call Next) | Allowed | **Allowed (Own)**| Denied | Denied | Denied | Denied |
| Record Triage Vitals | Allowed | Allowed | Denied | **Allowed** | Denied | Denied |
| View Demographics & Phone | Allowed | Allowed | Allowed | Allowed | Allowed (Own) | **Masked Only** |
| View Clinical Notes & Diagnoses | Allowed | **Allowed (Assigned)**| **DENIED (403)** | Denied | Allowed (Own) | **DENIED (403)** |
| Finalize Consultation & Sign Rx | Denied | **Allowed** | Denied | Denied | Denied | Denied |
| Access Full Audit Trails | **Allowed** | Denied | Denied | Denied | Denied | Denied |

---

## 7. Doctor-Specific Queue Architecture

### 7.1 Multi-Specialty Queue Partitioning
To guarantee that 10+ doctors operating across different specialties do not interfere with each other:
1. Each doctor has an independent `queue_days` partition per calendar date.
2. Token sequence numbers (1, 2, 3...) increment independently per doctor.
3. Tokens are formatted for public human distinction:
   - General Medicine: `GEN-001`, `GEN-002`
   - Cardiology: `CRD-001`, `CRD-002`
   - Pediatrics: `PED-001`, `PED-002`
   - Orthopedics: `ORT-001`, `ORT-002`

### 7.2 Configurable Queue Ordering Policy
The order in which waiting patients appear on the doctor's queue is governed by a configurable ordering engine:
- **Order Calculation Formula:**
  ```sql
  ORDER BY 
    is_priority DESC,          -- Emergency cases always float to top
    is_arrived DESC,           -- Checked-in patients before non-arrived
    scheduled_slot_time ASC,   -- Online booked patients within their slot window
    token_number ASC           -- Natural sequential walk-in sequence
  ```
- **Emergency Priority Control:** Rule 4 of `AGENTS.md` states priority bumping can only be executed by authorized users (`RECEPTIONIST`, `DOCTOR`, `OWNER`). Every priority bump requires a documented `priority_reason` and immediately triggers an audit event.

---

## 8. Appointment Lifecycle & Token Separation

### 8.1 Distinct Entity Model
An **Appointment** and a **QueueToken** are distinct architectural entities:
- `Appointment`: Represents future intent. Stored in `appointments` table.
- `QueueEntry`: Represents physical presence and real-time execution in today's queue. Stored in `queue_entries` table.

### 8.2 The "Confirmed vs Arrived" Rule
> [!IMPORTANT]
> When an online appointment is confirmed, the system may pre-reserve a token number for that doctor's day, but the token is marked with `status = 'RESERVED'` and `is_arrived = FALSE`. It **does not enter the active waiting queue** and is **not callable by the doctor** until the receptionist performs arrival check-in.

```mermaid
stateDiagram-v2
    [*] --> BOOKED_ONLINE: Patient Books via Web/App
    BOOKED_ONLINE --> CONFIRMED: Auto-confirmed / Pre-paid
    CONFIRMED --> TOKEN_RESERVED: Token Number Reserved (e.g. CRD-008, is_arrived=FALSE)
    
    TOKEN_RESERVED --> CHECKED_IN: Patient Arrives at Reception Desk
    note right of CHECKED_IN
      Receptionist confirms presence.
      is_arrived = TRUE.
      Status moves to WAITING.
      Token is now visible on Doctor Desk & TV!
    end note
    
    CHECKED_IN --> IN_CONSULTATION: Doctor Calls Token
    IN_CONSULTATION --> COMPLETED: Consultation Finalized
    
    TOKEN_RESERVED --> NO_SHOW: Patient Fails to Arrive within Slot Window
    TOKEN_RESERVED --> CANCELLED: Patient Cancels Booking
```

---

## 9. Token Lifecycle & State Machine

Every queue token adheres to a strict, validated Finite State Machine (FSM). Any illegal transition (e.g., trying to call a token that is already `COMPLETED` or `CANCELLED`) is rejected with `HTTP 409 Conflict`.

```mermaid
stateDiagram-v2
    [*] --> RESERVED: Online Booking Pre-allocation (is_arrived=FALSE)
    [*] --> WAITING: Walk-in Registration (is_arrived=TRUE)
    
    RESERVED --> WAITING: Desk Check-in (Patient Arrives)
    RESERVED --> CANCELLED: Cancelled prior to visit
    RESERVED --> NO_SHOW: Arrival window elapsed
    
    WAITING --> CALLED: Doctor Clicks "Call Patient" (Chime & TV Announce)
    CALLED --> IN_CONSULTATION: Patient Enters Cabin (Vitals & EMR Open)
    CALLED --> WAITING: Patient Not Immediately Available (Re-queue)
    CALLED --> NO_SHOW: Patient Fails to Respond After 3 Calls
    
    IN_CONSULTATION --> ON_HOLD: Sent to Lab / X-Ray / ECG
    ON_HOLD --> WAITING: Lab Results Returned (High Priority)
    
    IN_CONSULTATION --> COMPLETED: Doctor Finalizes Consultation & Signs Rx
    
    WAITING --> CANCELLED: Patient Leaves Before Consultation
    
    COMPLETED --> [*]
    NO_SHOW --> [*]
    CANCELLED --> [*]
```

---

## 10. Real-Time WebSocket Architecture

### 10.1 Protocol & Partitioning
- **URL:** `WSS /api/v1/ws/queue?clinic_id={clinic_id}&channel={tv|doctor|reception|patient}`
- **Channel Partitioning:**
  - `tv_display`: Broadcasts high-level cabin token status, calling events, and chime triggers (all patient names masked: `S*** P***`).
  - `doctor_cabin`: Scoped to `doctor_id`. Receives detailed patient vitals, queue advancements, and emergency alerts.
  - `reception_desk`: Receives global clinic check-in events and waiting count diffs.
  - `patient_tracker`: Scoped to a specific `token_id`, streaming estimated wait time and tokens ahead.

### 10.2 Handshake & Reconnection Guarantee
To prevent desynchronization during network hiccups:
1. **Authoritative Snapshot on Connect:** Immediately upon connection, the server sends a complete `QUEUE_SNAPSHOT` payload representing the current active state across all cabins.
2. **Incremental DTOs:** Subsequent updates are streamed as granular, typed event payloads (`TOKEN_CALLED`, `TOKEN_STATUS_CHANGED`).
3. **Heartbeat Protocol:** Client responds with `{"type": "PONG"}` to server `{"type": "PING"}` frames every 30 seconds. Dead connections are cleaned up immediately.

```json
// Example Outbound WebSocket Message: TOKEN_CALLED
{
  "event": "TOKEN_CALLED",
  "clinic_id": "8e3b8b1a-...",
  "timestamp": "2026-11-19T18:30:00+05:30",
  "data": {
    "token_id": "t-109283",
    "display_token": "CRD-008",
    "token_number": 8,
    "doctor_id": "d-90218",
    "doctor_name": "Dr. Subhashree Mohapatra",
    "specialty": "Cardiology",
    "room_number": "Cabin 102",
    "patient_name_masked": "P*** K***",
    "announcements": {
      "en": "Token number CRD-008, please proceed to Cabin 102, Dr. Subhashree Mohapatra",
      "hi": "टोकन संख्या CRD-008, कृपया केबिन 102, डॉक्टर शुभश्री महापात्रा के पास जाएं",
      "or": "ଟୋକନ ନମ୍ବର CRD-008, ଦୟାକରି କ୍ୟାବିନ 102, ଡାକ୍ତର ଶୁଭଶ୍ରୀ ମହାପାତ୍ରଙ୍କ ପାଖକୁ ଯାଆନ୍ତୁ"
    }
  }
}
```

---

## 11. Medical Record & EMR Architecture

### 11.1 Clinical Data Flow
```
Patient Arrival -> Triage Nurse (Vitals Entry) -> Doctor Cabin (Consultation & Exam) 
                -> Diagnoses (ICD-10) -> Digital Prescription -> Finalize & Lock
```

### 11.2 Vital Signs & Auto-BMI
The system captures:
- Systolic / Diastolic Blood Pressure (mmHg)
- Heart Rate (bpm), Respiratory Rate, Body Temperature (°F / °C), Oxygen Saturation (SpO2 %)
- Height (cm), Weight (kg) with server-side and client-side auto-BMI calculation:
  $$\text{BMI} = \frac{\text{Weight (kg)}}{(\text{Height (m)})^2}$$

### 11.3 Immutability of Finalized Notes
In adherence to Special Rule 2.3 of `AGENTS.md`:
- When a doctor clicks "Finalize Consultation", `consultations.is_finalized` is set to `TRUE` and `finalized_at` is stamped.
- Mutating endpoints (`PUT`, `PATCH`) explicitly check `is_finalized`. If `TRUE`, the request is rejected with `HTTP 403 Forbidden`.
- Any subsequent medical correction must be recorded via an append-only Addendum model (`consultation_addenda`) referencing the parent consultation, recording the author doctor, timestamp, and reason for amendment.

### 11.4 Digital Prescription & PDF Engine
- Generates standard tamper-evident prescriptions with frequency notation (`1-0-1`, `1-1-1`, `SOS`), timing with food, and duration.
- Generates a PDF containing clinic letterhead, doctor registration details, and a verification QR code linking to a read-only cryptographic validation URL.

---

## 12. Notification & Audio Chime Architecture

1. **Waiting Room Audio Chime:**
   - Synthesized hospital chime using the Web Audio API (dual-tone harmonic sine oscillators at 587.33 Hz [D5] and 880.00 Hz [A5]), ensuring crisp playback without requiring external audio asset downloads.
2. **Multilingual Speech Calling:**
   - Web Speech Synthesis API (`window.speechSynthesis`) triggers localized utterances in English, Hindi, and Odia.
   - For Odia numeral announcements where browser voices are missing, the frontend falls back to pre-recorded studio audio snippets for numbers and cabin letters.
3. **External Patient Alerts (SMS / WhatsApp):**
   - Encapsulated service interface (`NotificationGateway`) with pluggable adapters. Development mode uses mock logging; production binds to SMS/WhatsApp API gateways.

---

## 13. Multilingual Architecture (English, Hindi, Odia)

### 13.1 Translation Dictionaries & Hot Switching
- Universal localization via JSON translation dictionaries: `en.json`, `hi.json`, `or.json`.
- Dynamic runtime language switching without browser reloading.

### 13.2 Typography & Odia Conjunct Glyph Rendering
To prevent corrupt character rendering (tofu boxes) on low-cost TV displays or older mobile devices:
- Self-hosted Google **Noto Sans Odia** and **Noto Sans Devanagari** WOFF2 fonts bundled directly into static assets.
- CSS font-display configured as `swap` with explicit Unicode-range declarations.

---

## 14. Logging & Audit Architecture

### 14.1 Immutable Compliance Log
Every action involving Protected Health Information (PHI) or state mutation writes an append-only row to `audit_logs`:
- `id`: UUIDv7 (time-ordered)
- `clinic_id`: Tenant clinic reference
- `user_id`: Acting authenticated user
- `user_role`: Role at time of action
- `client_ip`: Remote IP address (forwarded by Nginx)
- `action`: `PHI_ACCESS`, `TOKEN_ISSUED`, `TOKEN_ADVANCED`, `CONSULTATION_FINALIZED`, `RX_PRINTED`
- `resource_type` & `resource_id`: Subject record
- `details_json`: Contextual metadata (passwords and raw clinical notes excluded)
- `created_at`: UTC timestamp

No API endpoint or database trigger allows `UPDATE` or `DELETE` on the `audit_logs` table.

---

## 15. Backup, Disaster Recovery & High Availability

1. **Automated Database Backups:**
   - Nightly automated `pg_dump` with gzip compression and AES-256 encryption.
   - Write-Ahead Logging (WAL) archiving enabled for Point-in-Time Recovery (PITR) up to 7 days.
2. **Recovery Time Objective (RTO) & Recovery Point Objective (RPO):**
   - Target RTO: < 30 minutes in case of complete host failure.
   - Target RPO: < 5 minutes (WAL continuous archiving).
3. **Database Health Probes:**
   - FastAPI `/health` and `/api/v1/health` perform active `SELECT 1` queries probing database connection pool availability.

---

## 16. Production Deployment & Containerization

### 16.1 Multi-Stage Container Pipeline
- **Backend Dockerfile:** Multi-stage Python 3.11-slim build. Runs as unprivileged system user `clinicflow`.
- **Frontend Dockerfile:** Multi-stage Node.js build producing tree-shaken static assets served by Alpine Nginx.
- **Reverse Proxy:** Production Nginx handling SSL/TLS termination, HTTP/2, WebSocket upgrades, and rate limiting.

### 16.2 Deployment Safety Gates
In accordance with Rule 22 of `AGENTS.md`:
- **No Automatic Deployments:** All deployments require explicit human command and review.
- Database migrations (`alembic upgrade head`) must execute and pass verification before container traffic is shifted.

---

## 17. Architectural Risks, Missing Requirements & Decisions for Clinic Approval

### 17.1 Missing Requirements Identified
1. **Walk-in Cutoff Time Policy:** Does the clinic have a daily registration cutoff time (e.g., 1:00 PM for morning shift, 8:00 PM for evening shift) after which receptionist registration is blocked?
2. **Cross-Doctor Referral Workflow:** When Dr. A (General Medicine) consults a patient and determines they need immediate evaluation by Dr. B (Cardiology), how should the queue handle them? (Proposed: System should support "Internal Referral", inserting the patient into Dr. B's queue with `is_priority = TRUE` without requiring a second walk-in registration).
3. **Medication Catalog Standard:** Is the clinic using an internal proprietary drug formulary or a standardized national/international drug list (e.g., WHO Essential Medicines / Indian Pharmacopoeia)?
4. **Billing & Consultation Fee Receipt:** Does the receptionist collect consultation fees before token generation or at checkout? (Current architecture supports pre-consultation fee tracking on the token).

### 17.2 Conflicting Assumptions Addressed
- *Assumption:* "Online appointments immediately sit in the doctor's queue waiting list."  
  *Correction:* Per the approved directive, online appointments reserve a token upon confirmation, but remain `is_arrived = FALSE`. They **only** enter the active calling pool when the patient physically checks in at the clinic desk.

### 17.3 Decisions Requiring Explicit Clinic Sign-Off
1. **Default Queue Calling Order:** Shall the default queue order be:
   - **Recommendation:** `Emergency Cases First` -> `Checked-in Appointment Slots (in their time window)` -> `Checked-in Walk-in Tokens (Sequential)`.
2. **Online Appointment Grace Period:** How many minutes after a booked slot time before an unarrived online appointment is marked `NO_SHOW` (e.g., 20 minutes)?
3. **Doctor Prefix Format:** Approval of Department/Doctor prefix format (e.g., `CRD-001`, `GEN-002`) vs Doctor Number (`DR1-001`).
