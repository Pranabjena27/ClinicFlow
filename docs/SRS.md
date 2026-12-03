# Software Requirements Specification (SRS)
## ClinicFlow — Multi-Specialty Clinic Management & Real-Time Queue System

**Document Version:** 1.0.0  
**Status:** Approved for Architecture & Design  
**Date:** November 2026  
**Standards Compliance:** IEEE Std 830-1998, DISHA (Digital Information Security in Healthcare Act) Guidelines, and ABDM (Ayushman Bharat Digital Mission) Architectural Principles.

---

## 1. Introduction

### 1.1 Purpose
This document specifies the software requirements for **ClinicFlow**, a production-grade, multi-specialty clinic management system engineered for high-throughput ambulatory healthcare facilities. ClinicFlow is designed for real-world clinics supporting over 10 concurrent doctors and accommodating more than 100 patient visits per day, providing end-to-end clinical workflow automation, trilingual patient engagement (English, Hindi, Odia), authoritative real-time queue orchestration, and strict clinical data governance.

### 1.2 Scope
ClinicFlow provides:
- Multi-specialty clinic boundary management and administrative ownership.
- Dual-channel patient intake: Public online appointment booking and on-site receptionist walk-in registration.
- Doctor-specific independent waiting queues synchronized in real time via WebSockets.
- Waiting room TV display mode with multilingual audiovisual token announcements (English, Hindi, Odia).
- Electronic Medical Records (EMR): Doctor consultation notes, vital signs tracking, medical/surgical history, allergy alerts, diagnosis coding, and digital prescription issuance.
- Role-Based Access Control (RBAC) and Resource-Based Access Control (ABAC) safeguarding Protected Health Information (PHI).
- Comprehensive immutable audit logging for all patient record access and clinical modifications.

### 1.3 Definitions, Acronyms, and Abbreviations
- **EMR:** Electronic Medical Record
- **PHI:** Protected Health Information
- **PII:** Personally Identifiable Information
- **RBAC:** Role-Based Access Control
- **ABAC:** Attribute/Resource-Based Access Control
- **RTM:** Requirements Traceability Matrix
- **OPD:** Outpatient Department
- **ICD-10:** International Classification of Diseases, 10th Revision
- **Rx:** Prescription
- **WS:** WebSocket

---

## 2. Overall Description

### 2.1 Product Perspective
ClinicFlow is a modular monolithic application with a clean decoupling between the backend core (Python FastAPI, SQLAlchemy 2, PostgreSQL) and the frontend clients (React, TypeScript, Tailwind CSS, TanStack Query). The system operates as an authoritative single-source-of-truth for patient queues and clinical records.

```
+-----------------------------------------------------------------------------------------+
|                                    CLINICFLOW PLATFORM                                  |
+-----------------------------------------------------------------------------------------+
|                                                                                         |
|   +-------------------+  +-------------------+  +-------------------+  +--------------+ |
|   | Patient Booking   |  | Receptionist Desk |  | Doctor EMR Portal |  | Waiting TV   | |
|   | Portal (Web/Mob)  |  | (Walk-in & Queue) |  | (Consult & Rx)    |  | Display      | |
|   +---------+---------+  +---------+---------+  +---------+---------+  +-------+------+ |
|             |                      |                      |                    |        |
|             +----------------------+----------------------+--------------------+        |
|                                    | HTTPS / WSS (REST & WebSockets)                    |
|                                    v                                                    |
|   +---------------------------------------------------------------------------------+   |
|   |                       FastAPI Application Gateway & API                         |   |
|   |  - Auth & Security (HttpOnly Cookies, RBAC)                                     |   |
|   |  - Domain Modules (Auth, Patient, Queue, Consultation, Prescription, Admin)     |   |
|   |  - Real-Time Hub (Authoritative Queue State Machine & WS Broadcaster)           |   |
|   |  - Audit Logging Engine                                                         |   |
|   +----------------------------------------+----------------------------------------+   |
|                                            | SQLAlchemy 2 (Async/Session)               |
|                                            v                                            |
|   +---------------------------------------------------------------------------------+   |
|   |                       PostgreSQL Relational Storage                             |   |
|   |  - Clinics, Users, Roles, Doctors, Schedules                                   |   |
|   |  - Patients, Appointments, Queues, Token Numbers                                |   |
|   |  - Consultations, Vitals, Histories, Prescriptions, Medications                |   |
|   |  - Immutable Security & Compliance Audit Logs                                   |   |
|   +---------------------------------------------------------------------------------+   |
+-----------------------------------------------------------------------------------------+
```

### 2.2 User Classes and Characteristics
1. **Clinic Owner / Medical Director (`OWNER`):** Full oversight over clinic configuration, doctor rosters, operating hours, consultation fees, audit trails, and clinic analytics.
2. **Doctor / Specialist (`DOCTOR`):** Manages real-time queue calling, examines patients, records vitals, documents chief complaints, records clinical histories, diagnoses illnesses, issues digital prescriptions, and refers patients.
3. **Receptionist / Front Desk Officer (`RECEPTIONIST`):** Registers walk-in patients, verifies online bookings, assigns queue tokens, collects consultation fees, handles check-ins, and manages patient departures.
4. **Nurse / Triage Assistant (`NURSE`):** Pre-consultation vitals recording (BP, Pulse, Temperature, SpO2, Height, Weight, BMI) and queue status assistance.
5. **Waiting Room Display (`TV_DISPLAY`):** Public digital display displaying doctor-wise active token numbers, calling status, and triggering multilingual chimes.
6. **Patient (`PATIENT`):** Books appointments online, tracks live queue position from mobile devices, and accesses personal digital prescriptions.

### 2.3 Operating Environment
- **Server:** Linux/Windows containerized environments (Docker), Python 3.11+, PostgreSQL 15+.
- **Client Devices:**
  - Modern desktop browsers (Chrome, Firefox, Edge, Safari) for Receptionist and Doctor portals.
  - Smart TVs / Large screens with Chromium-based browsers for Waiting Room TV displays.
  - Tablets and smartphones for Patients and on-floor clinical staff.

### 2.4 Design and Implementation Constraints
- **Zero LocalStorage for Tokens:** In adherence to strict security rules, JWT access/refresh tokens must never be stored in browser `localStorage` or `sessionStorage` due to XSS vulnerability. Authentication must use Secure, HttpOnly, SameSite cookies.
- **Authoritative Server Queue:** Queue sequence and token transitions (e.g., `WAITING` -> `IN_CONSULTATION` -> `COMPLETED`) must be enforced atomically in PostgreSQL via row-level locks (`SELECT FOR UPDATE`) or transactional state machines to prevent race conditions.
- **Trilingual Localization:** All user-facing strings, notifications, and TV displays must support English, Hindi (हिन्दी), and Odia (ଓଡ଼ିଆ).
- **Synthetic Data Compliance:** No actual patient health data shall ever be used for testing. All test suites must generate realistic synthetic datasets.

---

## 3. Specific Requirements

### 3.1 Functional Requirements

#### Module 1: Authentication, Authorization & Clinic Boundaries
- **REQ-AUTH-001:** System shall support multi-clinic scoping where all clinical records belong to a specific tenant clinic (`clinic_id`).
- **REQ-AUTH-002:** User authentication shall utilize email/phone and password hashed with Argon2id or bcrypt (minimum cost factor 12).
- **REQ-AUTH-003:** Authentication sessions must issue short-lived JWT access tokens (15 minutes) and rotating refresh tokens (7 days) delivered exclusively via `HttpOnly`, `Secure`, `SameSite=Strict` cookies.
- **REQ-AUTH-004:** Role-Based Access Control (RBAC) must enforce the principle of least privilege (`OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT`, `TV_DISPLAY`).
- **REQ-AUTH-005:** Resource-Based Access Control (ABAC) must prohibit receptionists from viewing clinical consultation notes or diagnostic history. Doctors may only view records of patients registered under their clinic or assigned to their care.
- **REQ-AUTH-006:** Failed login attempts shall be rate-limited (maximum 5 attempts per 15-minute window per IP/account) to prevent brute-force attacks.

#### Module 2: Doctor Rosters & Scheduling
- **REQ-DOC-001:** The system shall maintain profiles for more than 10 doctors, including name, specialization, medical council registration number, consultation room/cabin, default consultation duration, and consultation fee.
- **REQ-DOC-002:** The system shall support flexible schedule configuration per doctor: active days of the week, morning and evening shifts, slot durations (e.g., 10, 15, 20 mins), and daily patient caps (walk-in cap and online booking cap).
- **REQ-DOC-003:** Doctors can mark themselves `AVAILABLE`, `IN_CONSULTATION`, `ON_BREAK`, or `OFF_DUTY`.

#### Module 3: Patient Intake & Appointment Booking
- **REQ-PAT-001:** The system shall register patients uniquely using an auto-generated Master Patient Identifier (UHID - Universal Health ID format: `CF-YYYYMM-XXXXX`).
- **REQ-PAT-002:** Receptionists shall register walk-in patients capturing full name, age/DOB, gender, phone number, address, emergency contact, and existing known allergies.
- **REQ-PAT-003:** Online patient booking shall permit patients to select a clinic, doctor, date, available time slot, and provide their contact details.
- **REQ-PAT-004:** The system shall enforce duplicate patient prevention based on matching mobile number and date of birth/name with merge/link capabilities.
- **REQ-PAT-005:** The system shall send booking confirmations and queue tracking links (SMS/WhatsApp stubbed interface).

#### Module 4: Authoritative Real-Time Queue Management
- **REQ-QUE-001:** Each doctor shall have an independent daily queue partition (`queue_id`, `doctor_id`, `date`).
- **REQ-QUE-002:** Tokens shall be uniquely numbered per doctor per day (e.g., Token #1, Token #2, or Dr. prefix `DR1-001`).
- **REQ-QUE-003:** Tokens must advance through a deterministic Finite State Machine (FSM):
  - `REGISTERED` (Booked/Checked-in)
  - `WAITING` (In waiting area)
  - `CALLED` (Called to doctor's cabin)
  - `IN_CONSULTATION` (Currently in doctor's cabin)
  - `COMPLETED` (Consultation finished)
  - `ON_HOLD` (Awaiting diagnostic lab results)
  - `NO_SHOW` (Called multiple times without response)
  - `CANCELLED` (Cancelled by patient or reception)
- **REQ-QUE-004:** Priority bumping shall be supported for `EMERGENCY` cases and senior citizens, recalculating estimated wait times without breaking token numbering.
- **REQ-QUE-005:** Any state change must be broadcast within < 500ms via WebSockets to all connected clients (Doctor Portal, Receptionist Desk, TV Displays, and Patient live trackers).
- **REQ-QUE-006:** Reconnection resiliency: Clients disconnecting and reconnecting must immediately receive an authoritative snapshot of the queue state before receiving incremental diffs.

#### Module 5: Waiting Room Multilingual TV Display
- **REQ-TV-001:** The system shall provide a dedicated fullscreen, responsive TV display dashboard (`/display/tv`) optimized for 1080p and 4K displays.
- **REQ-TV-002:** The display must show a clean multi-doctor split-grid showing: Doctor Name, Specialty, Room/Cabin Number, Currently Serving Token, Next Waiting Tokens, and Doctor Status (`IN_CONSULTATION`, `AVAILABLE`, `ON_BREAK`).
- **REQ-TV-003:** When a doctor triggers "Call Next Patient", the TV display must trigger an auditory chime followed by an automated speech announcement:
  - English: *"Token number [X], please proceed to Cabin [Y], Dr. [Name]"*
  - Hindi: *"टोकन संख्या [X], कृपया केबिन [Y], डॉक्टर [Name] के पास जाएं"*
  - Odia: *"ଟୋକନ ନମ୍ବର [X], ଦୟାକରି କ୍ୟାବିନ [Y], ଡାକ୍ତର [Name]ଙ୍କ ପାଖକୁ ଯାଆନ୍ତୁ"*
- **REQ-TV-004:** The audio announcement language can be configured to alternate or play in the clinic's preferred primary and secondary languages using the Web Speech Synthesis API.
- **REQ-TV-005:** The TV display must run continuously without memory leaks and automatically reconnect upon network drops.

#### Module 6: Doctor Consultation & Clinical Records (EMR)
- **REQ-CON-001:** Doctor dashboard shall display the active patient, recent medical history, and pre-recorded vitals recorded by the triage nurse.
- **REQ-CON-002:** Vitals tracking: Blood Pressure (Systolic/Diastolic), Heart Rate (bpm), Respiratory Rate, Body Temperature (°F/°C), Oxygen Saturation (SpO2 %), Height (cm), Weight (kg), and auto-calculated BMI.
- **REQ-CON-003:** Consultation notes must capture:
  - Chief complaints with duration
  - Clinical observations and physical examination findings
  - Provisional and final diagnoses (searchable with standard terminology/ICD-10)
  - Known allergies and adverse drug reactions (with high-visibility clinical alerts)
  - Past medical, surgical, and family history
  - Recommended laboratory investigations
  - General advice, dietary recommendations, and follow-up date (e.g., "Review after 5 days")
- **REQ-CON-004:** Once finalized by the doctor, consultation notes become immutable. Amendments require an appended addendum with timestamp and doctor ID.

#### Module 7: Digital Prescription Management
- **REQ-RX-001:** The system shall provide a fast-entry prescription builder allowing doctors to prescribe medications.
- **REQ-RX-002:** Each prescription item must capture:
  - Drug Name (Generic and Brand name)
  - Dosage Form (Tablet, Capsule, Syrup, Injection, Ointment, Drops)
  - Strength (e.g., 500mg, 5ml)
  - Frequency (e.g., 1-0-1, 1-1-1, Once daily, PRN/As needed)
  - Timing relation to food (Before food, After food, With food)
  - Duration in days
  - Specific instructions (in English, Hindi, or Odia)
- **REQ-RX-003:** The prescription must generate a printable, tamper-evident PDF featuring clinic letterhead, doctor registration number, patient UHID, QR code for digital verification, and legal disclaimer.
- **REQ-RX-004:** The system shall support customizable prescription templates for common diagnoses (e.g., Acute URTI, Hypertension initial regimen, Type 2 Diabetes follow-up).

#### Module 8: Clinic Owner Administration & Analytics
- **REQ-ADM-001:** Clinic owners shall manage staff accounts, roles, access permissions, and account activation/deactivation.
- **REQ-ADM-002:** The administration portal shall provide operational analytics:
  - Total daily patient footfall (walk-in vs online)
  - Average patient waiting time per doctor
  - Average consultation duration per doctor
  - Peak arrival hours distribution
  - Doctor cancellation and no-show rates
- **REQ-ADM-003:** Audit Log Viewer: Filterable log interface displaying timestamp, actor ID, IP address, action performed, entity type, and entity ID.

---

## 4. Non-Functional Requirements (NFR)

### 4.1 Performance & Scalability
- **NFR-PERF-001:** The backend must handle at least 50 concurrent requests with p95 response time under 150ms.
- **NFR-PERF-002:** WebSocket queue update latency from backend event to frontend client rendering must be under 300ms.
- **NFR-PERF-003:** Database queries must execute in under 50ms through strategic index utilization on `clinic_id`, `doctor_id`, `patient_id`, `created_at`, and queue statuses.

### 4.2 Security & Data Privacy
- **NFR-SEC-001:** All communication must be encrypted in transit using TLS 1.3.
- **NFR-SEC-002:** Passwords stored using Argon2id with unique cryptographic salt per user.
- **NFR-SEC-003:** Zero storage of JWT tokens in browser `localStorage`. Cookies must be `HttpOnly`, `Secure`, `SameSite=Strict`.
- **NFR-SEC-004:** Strict Cross-Origin Resource Sharing (CORS) and Content Security Policy (CSP) headers enabled.
- **NFR-SEC-005:** Comprehensive input sanitization and parameter binding to eliminate SQL Injection, XSS, and CSRF vulnerabilities.
- **NFR-SEC-006:** Full audit trail for every PHI read, export, update, or deletion event.

### 4.3 Availability & Fault Tolerance
- **NFR-REL-001:** Real-time WebSockets must have automatic exponential backoff reconnection. If WebSockets are unavailable, frontend gracefully falls back to short polling (5s).
- **NFR-REL-002:** Database transactions must adhere strictly to ACID properties, ensuring atomic token assignment and zero duplicate token IDs.

### 4.4 Usability & Accessibility
- **NFR-UI-001:** Responsive layout designed for:
  - Desktop (1920x1080, 1366x768) for Reception and Doctor EMR.
  - Tablet (1024x768) for mobile doctor rounds or nursing triage.
  - Mobile (375x667 to 414x896) for patient booking and status check.
  - TV Fullscreen (1920x1080 and 3840x2160) for waiting rooms.
- **NFR-UI-002:** Native trilingual interface: Dynamic language switching without page reload between English, Hindi, and Odia.
- **NFR-UI-003:** High contrast, clear typography, and tactile status indicators suitable for fast-paced clinical environments.

