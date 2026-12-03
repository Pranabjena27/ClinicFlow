# Requirements Traceability Matrix (RTM)
## ClinicFlow — End-to-End Architectural Traceability

**Document Version:** 1.0.0  
**Source Specification:** [SRS.md](SRS.md)  
**Governance Rules:** [AGENTS.md](../AGENTS.md)  
**Date:** November 2026

---

## 1. Traceability Methodology

Every functional requirement (`REQ-*`) and non-functional requirement (`NFR-*`) documented in `docs/SRS.md` is strictly traced across the engineering lifecycle:
1. **Domain Module:** Bounded monolith context.
2. **Backend Architectural Layer:** Service and repository abstractions.
3. **Database Entities:** Target PostgreSQL tables and foreign key constraints.
4. **API Endpoints:** REST routes and WebSocket event contracts.
5. **Frontend View:** React components, hooks, and UI pages.
6. **Security & Governance:** RBAC role, ABAC restriction, or audit requirement.
7. **Automated Verification:** Target Pytest unit/integration/concurrency tests or Playwright E2E specs.

---

## 2. Requirements Traceability Matrix

| Req ID | Requirement Summary | Domain Module | Backend Layer (Service/Repo) | DB Entities | API Endpoint | Frontend View | Security / RBAC | Verification Test |
|---|---|---|---|---|---|---|---|---|
| **REQ-AUTH-001** | Multi-clinic tenancy scoping | `auth`, `clinics` | `ClinicService`, `ClinicRepo` | `clinics`, `users` | Internal dependency (`get_current_clinic`) | Global App Shell | Scoped to active `clinic_id` | `test_auth_api.py` |
| **REQ-AUTH-002** | Secure password hashing (Argon2id) | `auth` | `SecurityCore` | `users` | `/auth/login` | Login Form | Min memory 64MB, time 3 | `test_security.py` |
| **REQ-AUTH-003** | Zero-localStorage HttpOnly cookies | `auth` | `AuthService` | `users` | `/auth/login`, `/auth/refresh` | Axios interceptor (`withCredentials`) | `HttpOnly; SameSite=Strict` | `test_auth_api.py` |
| **REQ-AUTH-004** | Role-Based Access Control (RBAC) | `auth` | `RBACMiddleware`, `deps.py` | `users.role` | All endpoints | `ProtectedRoute`, `RoleGuard` | Least privilege enforcement | `test_auth_api.py` |
| **REQ-AUTH-005** | Resource Access Control (ABAC - Mask PHI) | `auth`, `consultations` | `ConsultationService` | `consultations` | `/consultations/*` | Reception vs Doctor Views | Receptionist blocked from EMR | `test_consultation_api.py` |
| **REQ-AUTH-006** | Sliding-window brute force protection | `auth` | `RateLimiterMiddleware` | In-memory / Redis cache | `/auth/login` | Login Form (Error Toast) | Max 5 failures / 15 mins | `test_security.py` |
| **REQ-DOC-001** | 10+ Doctor Rosters, Rooms & Specialties | `doctors` | `DoctorService`, `DoctorRepo` | `doctors` | `GET/POST /doctors` | Doctor Admin, TV Screen | `OWNER` / Staff Read | `test_doctor_api.py` |
| **REQ-DOC-002** | Weekly shift & slot configuration | `doctors` | `ScheduleService` | `doctor_schedules` | `GET /doctors/{id}/slots` | Booking Calendar | Public / Staff | `test_doctor_api.py` |
| **REQ-DOC-003** | Doctor availability toggle | `doctors` | `DoctorService` | `doctors.status` | `PATCH /doctors/{id}/status` | Doctor Console Header | `DOCTOR`, `OWNER` | `test_doctor_api.py` |
| **REQ-PAT-001** | Master Patient Index & UHID generation | `patients` | `PatientService`, `PatientRepo` | `patients` | `POST /patients` | Reception Walk-in Desk | `RECEPTIONIST`, `DOCTOR` | `test_patient_api.py` |
| **REQ-PAT-002** | Walk-in patient registration | `patients` | `PatientService` | `patients` | `POST /patients` | Reception Walk-in Form | `RECEPTIONIST` | `test_patient_api.py` |
| **REQ-PAT-003** | Public online appointment booking | `appointments` | `AppointmentService` | `appointments` | `POST /appointments/book` | Public Booking Portal | Rate-limited public | `patient_booking.spec.ts` |
| **REQ-PAT-004** | Duplicate patient detection & linking | `patients` | `PatientService` | `patients` | `GET /patients` | Duplicate Alert Modal | Phone + DOB matching | `test_patient_api.py` |
| **REQ-PAT-005** | Booking notification stubs | `appointments` | `NotificationService` | N/A (Event log) | Internal event trigger | Confirmation Screen | SMS/WhatsApp stubs | `test_patient_api.py` |
| **REQ-QUE-001** | Independent queue per doctor per day | `queues` | `QueueService`, `QueueRepo` | `queue_days`, `queue_entries` | `/queues/doctor/{id}` | Doctor Desk, TV Display | Doctor Cabin Isolation | `test_queue_fsm.py` |
| **REQ-QUE-002** | Atomic, contiguous token allocation | `queues` | `QueueService` (`FOR UPDATE`) | `queue_days`, `queue_entries` | `POST /queues/token/walk-in` | Reception Desk | Zero duplicates guaranteed | `test_queue_race_conditions.py` |
| **REQ-QUE-003** | Authoritative Queue FSM transitions | `queues` | `QueueFSM` | `queue_entries.status` | `POST /queues/token/{id}/*` | Doctor Console | Enforce valid state moves | `test_queue_fsm.py` |
| **REQ-QUE-004** | Emergency & senior priority bumping | `queues` | `QueueService` | `queue_entries.is_priority` | `POST /queues/token/{id}/priority` | Reception Desk, Doctor Desk | Audit-logged staff action | `test_queue_fsm.py` |
| **REQ-QUE-005** | Real-time WebSocket sub-second updates | `queues` | `WSConnectionManager` | In-memory broadcast | `WSS /ws/queue` | TV Screen, Doctor Desk | Scoped channels | `test_ws_broadcaster.py` |
| **REQ-QUE-006** | Authoritative snapshot on reconnect | `queues` | `WSConnectionManager` | `queue_days`, `queue_entries` | `WSS /ws/queue` | TV Screen, Doctor Desk | State reconciliation | `test_ws_broadcaster.py` |
| **REQ-TV-001** | Fullscreen 1080p/4K Waiting Room TV | `tv`, `queues` | `WSConnectionManager` | `queue_days`, `queue_entries` | `GET /queues/today`, `WSS` | TV Display (`/display/tv`) | Public Display Token | `tv_display.spec.ts` |
| **REQ-TV-002** | Split multi-cabin status grid | `tv` | `QueueService` | `doctors`, `queue_entries` | `GET /queues/today` | TV Multi-Cabin Grid | Public Sanitized Data | `tv_display.spec.ts` |
| **REQ-TV-003** | Multilingual chimes & speech (EN, HI, OR)| `tv`, `frontend` | Audio Synth & Speech Engine | N/A | WebSocket Event Listener | TV Display Audio Layer | Web Audio API + TTS fallback | `tv_display.spec.ts` |
| **REQ-CON-001** | Doctor Consultation Workspace | `consultations` | `ConsultationService` | `consultations` | `/consultations` | Doctor Consultation Room | `DOCTOR` (Assigned Patient) | `doctor_consult.spec.ts` |
| **REQ-CON-002** | Triage Vitals recording with auto-BMI | `consultations` | `VitalsService` | `patient_vitals` | `POST /vitals` | Triage Entry Form | `NURSE`, `DOCTOR` | `test_bmi_calculator.py` |
| **REQ-CON-003** | Clinical notes & ICD-10 diagnosis coding | `consultations` | `ConsultationService` | `consultations`, `diagnoses` | `PATCH /consultations/{id}` | EMR Documentation Form | Auto-saving draft | `test_consultation_api.py` |
| **REQ-CON-004** | Immutability lock of finalized EMR notes| `consultations` | `ConsultationService` | `consultations.is_finalized` | `POST /consultations/{id}/finalize`| Doctor Consultation View | Permanently read-only | `test_consultation_api.py` |
| **REQ-RX-001** | Fast-entry digital prescription builder | `prescriptions` | `PrescriptionService` | `prescriptions`, `prescription_items` | `POST /prescriptions` | Prescription Drawer | `DOCTOR` Only | `test_prescription_api.py` |
| **REQ-RX-002** | Structured dosage, frequency & timing | `prescriptions` | `PrescriptionService` | `prescription_items` | `PUT /prescriptions/{id}/items` | Medication Line Inputs | Clinical validation | `test_prescription_api.py` |
| **REQ-RX-003** | Tamper-evident PDF with verification QR | `prescriptions` | `PDFGeneratorService` (ReportLab) | `prescriptions` | `GET /prescriptions/{id}/pdf` | PDF Preview & Print | Signed HMAC checksum | `test_prescription_api.py` |
| **REQ-ADM-001** | Staff account provisioning & RBAC | `admin`, `auth` | `AdminService` | `users` | `GET/POST /admin/users` | Admin Staff Table | `OWNER` Only | `test_auth_api.py` |
| **REQ-ADM-002** | Operational analytics & wait time metrics | `admin` | `AnalyticsService` | `queue_entries`, `appointments` | `GET /admin/metrics/daily` | Operational Charts | `OWNER` Only | `test_audit_api.py` |
| **REQ-ADM-003** | Immutable audit log viewer | `audit` | `AuditService` | `audit_logs` | `GET /admin/audit-logs` | Audit Log Table | Append-Only, `OWNER` Only | `test_audit_api.py` |

---

## 3. Non-Functional Traceability Matrix

| NFR ID | Requirement Summary | Target Threshold | Architecture Implementation | Verification Method |
|---|---|---|---|---|
| **NFR-PERF-001** | Backend response latency | p95 < 150ms | FastAPI async routes, connection pooling | Pytest Locust load test |
| **NFR-PERF-002** | WebSocket queue update latency | < 300ms | In-memory broadcast hub, light JSON DTOs | Real-time timestamp benchmark |
| **NFR-PERF-003** | Database query execution | < 50ms | Strategic composite B-Tree indexes | PostgreSQL `EXPLAIN ANALYZE` |
| **NFR-SEC-001** | Transport layer security | TLS 1.3 | Nginx SSL termination | SSL Labs / OpenSSL verification |
| **NFR-SEC-002** | Password hashing | Argon2id cost 12+ | `argon2-cffi` with unique salts | `test_security.py` |
| **NFR-SEC-003** | Token storage in browser | Zero localStorage | `HttpOnly; Secure; SameSite=Strict` cookies | Browser cookie inspection test |
| **NFR-SEC-004** | Security headers | HSTS, CSP, XFO | Strict Nginx & FastAPI middleware headers | Security audit test |
| **NFR-SEC-006** | PHI access tracking | 100% audit logging | Automatic transactional audit dispatch | `test_audit_api.py` |
| **NFR-REL-001** | WebSocket fault tolerance | Auto-reconnect | Exponential backoff + 5s polling fallback | `useQueueSocket` offline simulation |
| **NFR-REL-002** | Zero duplicate tokens | Contiguous sequence | PostgreSQL `SELECT FOR UPDATE` on queue day | `test_queue_race_conditions.py` |
| **NFR-UI-001** | Responsive cross-device UI | Mobile to 4K TV | Tailwind CSS fluid breakpoints | Playwright multi-viewport tests |
| **NFR-UI-002** | Trilingual interface | EN, HI, OR | JSON i18n dictionaries, self-hosted webfonts | UI language switch tests |

