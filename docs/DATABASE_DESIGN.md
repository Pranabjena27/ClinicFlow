# Database Design & Schema Specification
## ClinicFlow — Relational Data Model (PostgreSQL / SQLAlchemy 2)

**Document Version:** 2.1.0  
**Target RDBMS:** PostgreSQL 15+ (Local development & CI verified on SQLite via SQLAlchemy 2 abstraction)  
**ORM:** SQLAlchemy 2.0 (Declarative with Mapped Types)  
**Migration Tool:** Alembic  
**Timezone Standard:** Timestamps stored in UTC (`TIMESTAMPTZ` / `DateTime(timezone=True)`), business queries and display evaluated in `Asia/Kolkata` (IST, UTC+05:30)  
**Date:** November 2026

---

## 1. Schema Design Principles

1. **Strict Data Integrity:** Foreign keys enforce explicit `ON DELETE RESTRICT` on core medical and financial entities (`patients`, `doctors`, `consultations`, `prescriptions`, `payments`) to prevent accidental cascade deletion of Protected Health Information (PHI).
2. **Decoupled Appointments & Tokens:** Appointments track future calendar commitments (`appointments`); Queue tokens track physical presence and daily consultation order (`tokens` on daily `token_sequences`).
3. **Pessimistic Concurrency Locking:** The daily queue counter `last_assigned_token` in `token_sequences` is locked via `SELECT ... FOR UPDATE` during token allocation, guaranteeing contiguous, zero-duplicate tokens per doctor daily partition.
4. **Clinical Immutability & Digital Signatures:** Once `consultations.is_finalized` is set to `TRUE`, clinical notes become permanently read-only. Prescriptions feature cryptographic HMAC-SHA256 signatures and QR verification codes.
5. **Multi-Clinic Tenancy Boundary:** Every domain table contains `clinic_id` foreign key for explicit data isolation across healthcare centers.
6. **Immutable Audit Logging:** All PHI reads/writes, privilege elevations, and queue status transitions write immutable audit logs to `audit_logs` and `queue_events`.
7. **No Phone Numbers as Primary Keys:** Universal Health IDs (`uhid`) with format `CF-YYYYMM-XXXXX` and UUID primary keys are used exclusively.

---

## 2. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    CLINICS ||--o| CLINIC_SETTINGS : configures
    CLINICS ||--o{ USERS : employs
    CLINICS ||--o{ SPECIALTIES : defines
    CLINICS ||--o{ DOCTORS : hosts
    CLINICS ||--o{ PATIENTS : registers
    CLINICS ||--o{ TOKEN_SEQUENCES : operates
    CLINICS ||--o{ TV_DISPLAYS : configures
    CLINICS ||--o{ AUDIT_LOGS : records

    ROLES ||--o{ USER_ROLES : assigned_to
    USERS ||--o{ USER_ROLES : has
    USERS ||--o{ REFRESH_TOKENS : issues
    USERS ||--o| DOCTORS : links_profile
    USERS ||--o{ AUDIT_LOGS : triggers

    DOCTORS ||--o{ DOCTOR_LEAVES : schedules_absence

    SPECIALTIES ||--o{ DOCTOR_SPECIALTIES : maps
    DOCTORS ||--o{ DOCTOR_SPECIALTIES : specializes
    DOCTORS ||--o{ DOCTOR_SCHEDULES : configures
    DOCTORS ||--o{ APPOINTMENTS : receives
    DOCTORS ||--o{ TOKEN_SEQUENCES : owns_daily_queue
    DOCTORS ||--o{ CONSULTATIONS : conducts
    DOCTORS ||--o{ PRESCRIPTIONS : signs

    PATIENTS ||--o{ CONSENT_RECORDS : grants
    PATIENTS ||--o{ PATIENT_CORRECTIONS : tracks_history
    PATIENTS ||--o{ APPOINTMENTS : books
    PATIENTS ||--o{ TOKENS : waits_as
    PATIENTS ||--o{ VITALS : records
    PATIENTS ||--o{ CONSULTATIONS : receives
    PATIENTS ||--o{ PRESCRIPTIONS : receives
    PATIENTS ||--o{ PAYMENTS : pays

    TOKEN_SEQUENCES ||--o{ TOKENS : contains
    APPOINTMENTS ||--o| TOKENS : links_reserved
    TOKENS ||--o{ QUEUE_EVENTS : logs_transitions
    TOKENS ||--o| CONSULTATIONS : fulfills

    CONSULTATIONS ||--o{ VITALS : includes
    CONSULTATIONS ||--o{ DIAGNOSES : contains
    CONSULTATIONS ||--o| PRESCRIPTIONS : issues
    PRESCRIPTIONS ||--o{ PRESCRIPTION_ITEMS : contains
```

---

## 3. Data Dictionary & Table Schemas (28 Managed Tables across Migrations `001`–`011`)

### 3.1 Organization & Security

#### 1. `clinics`
Primary healthcare facility tenant record.
- `id` (VARCHAR(36), PK): UUID identifier.
- `name` (VARCHAR(255), NOT NULL): Official facility name.
- `registration_number` (VARCHAR(100), UNIQUE, NOT NULL): Clinical establishment registration number.
- `phone` (VARCHAR(20), NOT NULL), `email` (VARCHAR(255), NOT NULL).
- `address` (TEXT, NOT NULL), `city` (VARCHAR(100), NOT NULL), `state` (VARCHAR(100), NOT NULL), `pincode` (VARCHAR(20), NOT NULL).
- `timezone` (VARCHAR(50), NOT NULL, default 'Asia/Kolkata').
- `opening_time` (VARCHAR(10), NOT NULL, default '08:30'), `closing_time` (VARCHAR(10), NOT NULL, default '20:30'), `working_days_json` (TEXT, NOT NULL).
- `is_active` (BOOLEAN, NOT NULL, default TRUE).
- `created_at`, `updated_at` (TIMESTAMPTZ, NOT NULL).

#### 2. `clinic_settings`
Operational thresholds, queue policies, appointment limits, languages, waiting room & notification preferences per clinic (Migration `009_owner_clinic_settings_enhancements`).
- `id` (VARCHAR(36), PK): UUID identifier.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE, UNIQUE, NOT NULL).
- `daily_walkin_cutoff_time` (VARCHAR(10), default '20:00'): Registration cutoff time.
- `online_appointment_grace_minutes` (INT, default 20): Arrival buffer before auto-cancellation.
- `default_queue_ordering_policy` (VARCHAR(50), default 'SLOT_AND_EMERGENCY').
- `skipped_patient_return_policy` (VARCHAR(50), default 'NEXT_IN_LINE').
- `max_advance_booking_days` (INT, default 14), `default_online_slots_per_shift` (INT, default 12), `default_walkin_slots_per_shift` (INT, default 20), `allow_same_day_online_booking` (BOOLEAN, default TRUE), `max_appointments_per_patient_per_day` (INT, default 2).
- `default_language` (VARCHAR(10), default 'en'), `supported_languages` (VARCHAR(50), default 'en,hi,or'), `enable_audio_chime` (BOOLEAN, default TRUE), `audio_languages` (VARCHAR(50), default 'en,hi,or').
- `waiting_room_refresh_seconds` (INT, default 15), `waiting_room_show_next_count` (INT, default 3), `waiting_room_mask_patient_names` (BOOLEAN, default TRUE).
- `notify_sms_enabled` (BOOLEAN, default TRUE), `notify_whatsapp_enabled` (BOOLEAN, default FALSE), `notify_email_enabled` (BOOLEAN, default TRUE), `notify_on_appointment_confirm` (BOOLEAN, default TRUE), `notify_on_token_issued` (BOOLEAN, default TRUE), `notify_near_turn_threshold` (INT, default 3).

#### 3. `roles`
System-wide RBAC role definitions (`OWNER`, `DOCTOR`, `RECEPTIONIST`, `NURSE`, `PATIENT`, `TV_DISPLAY`).
- `id` (VARCHAR(36), PK): UUID.
- `name` (VARCHAR(50), UNIQUE, NOT NULL): Role identifier.
- `description` (VARCHAR(255), NULLABLE).

#### 4. `permissions`
Granular authorization capability flags.
- `id` (VARCHAR(36), PK): UUID.
- `code` (VARCHAR(100), UNIQUE, NOT NULL): E.g. `patient:register`, `consultation:write`.
- `description` (VARCHAR(255), NULLABLE), `module` (VARCHAR(50), NOT NULL).

#### 5. `users`
Authentication credentials and core profiles for all human and machine actors.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT, NOT NULL).
- `email` (VARCHAR(255), UNIQUE, NULLABLE).
- `phone` (VARCHAR(20), UNIQUE, NOT NULL): Primary mobile identifier for login.
- `hashed_password` (VARCHAR(255), NOT NULL): Argon2id / bcrypt salted hash.
- `full_name` (VARCHAR(255), NOT NULL).
- `role` (VARCHAR(50), NOT NULL, default 'PATIENT'): Fast lookup primary role.
- `is_active` (BOOLEAN, default TRUE).
- `last_login_at` (TIMESTAMPTZ, NULLABLE).

#### 6. `user_roles`
Multi-role assignment mapping within a clinic boundary.
- `id` (VARCHAR(36), PK): UUID.
- `user_id` (VARCHAR(36), FK -> `users.id` ON DELETE CASCADE).
- `role_id` (VARCHAR(36), FK -> `roles.id` ON DELETE RESTRICT).
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- **Constraint:** UNIQUE `(user_id, role_id, clinic_id)`.

---

### 3.2 Medical Specialties & Clinical Staff

#### 7. `specialties`
Clinical departments (Cardiology, Pediatrics, Orthopedics, etc.).
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `name` (VARCHAR(100), NOT NULL), `code` (VARCHAR(20), NOT NULL, e.g. `CRD`).
- `description` (TEXT, NULLABLE), `is_active` (BOOLEAN, default TRUE).
- **Constraint:** UNIQUE `(clinic_id, code)`.

#### 8. `doctors`
Doctor clinical profiles and cabin assignments.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT).
- `user_id` (VARCHAR(36), FK -> `users.id` ON DELETE RESTRICT, UNIQUE).
- `medical_reg_no` (VARCHAR(100), NOT NULL): Medical Council registration number.
- `qualification` (VARCHAR(255), NOT NULL): Degrees & fellowships.
- `room_number` (VARCHAR(50), NOT NULL): Consultation cabin (e.g. `Cabin 101`).
- `consultation_fee` (NUMERIC(10,2), default 0.00).
- `avg_consult_minutes` (INT, default 15).
- `status` (VARCHAR(50), default 'AVAILABLE'): `AVAILABLE`, `IN_CONSULTATION`, `ON_BREAK`, `OFF_DUTY`.
- `is_active` (BOOLEAN, default TRUE).
- `daily_token_limit` (INT, default 50): Configurable daily token cutoff per doctor.
- `auto_call_next` (BOOLEAN, default FALSE): Automated queue advance on consultation completion.
- `buffer_minutes` (INT, default 0): Rest or transit gap between consecutive consultations.
- **Constraint:** UNIQUE `(clinic_id, medical_reg_no)`.

#### 9. `doctor_specialties`
Cross-mapping between doctors and specialties.
- `id` (VARCHAR(36), PK): UUID.
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE CASCADE).
- `specialty_id` (VARCHAR(36), FK -> `specialties.id` ON DELETE RESTRICT).
- `is_primary` (BOOLEAN, default TRUE).
- **Constraint:** UNIQUE `(doctor_id, specialty_id)`.

#### 10. `doctor_schedules`
Weekly recurring shift timings and slot quotas per doctor.
- `id` (VARCHAR(36), PK): UUID.
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE CASCADE).
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `day_of_week` (SMALLINT, NOT NULL): 0=Monday through 6=Sunday.
- `shift_name` (VARCHAR(50), default 'Morning Shift').
- `start_time` (VARCHAR(8), NOT NULL, e.g. '09:00:00').
- `end_time` (VARCHAR(8), NOT NULL, e.g. '13:00:00').
- `slot_duration_mins` (INT, default 15).
- `max_online_slots` (INT, default 10).
- `max_walkin_slots` (INT, default 20).
- `is_active` (BOOLEAN, default TRUE).

#### 11. `doctor_leaves`
Doctor absence, annual vacation, medical leave, and conference calendar.
- `id` (VARCHAR(36), PK): UUID.
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE CASCADE, index=True).
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE, index=True).
- `start_date` (DATE, NOT NULL, index=True).
- `end_date` (DATE, NOT NULL, index=True).
- `reason` (VARCHAR(255), NOT NULL).
- `leave_type` (VARCHAR(50), default 'ANNUAL'): `ANNUAL`, `CASUAL`, `SICK`, `CONFERENCE`.
- `is_approved` (BOOLEAN, default TRUE).
- `created_at`, `updated_at` (TIMESTAMPTZ, NOT NULL).

---

### 3.3 Patient Master Index & Digital Consent

#### 11. `patients`
Universal Master Patient Index (MPI).
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT).
- `uhid` (VARCHAR(50), NOT NULL): Universal Health ID `CF-YYYYMM-XXXXX`.
- `user_id` (VARCHAR(36), FK -> `users.id` ON DELETE SET NULL, NULLABLE).
- `full_name` (VARCHAR(255), NOT NULL), `gender` (VARCHAR(20), NOT NULL).
- `date_of_birth` (DATE, NULLABLE), `age_years` (INT, NULLABLE).
- `phone` (VARCHAR(20), NOT NULL), `email` (VARCHAR(255), NULLABLE).
- `address` (TEXT, NULLABLE), `blood_group` (VARCHAR(10), NULLABLE).
- `known_allergies` (TEXT, NULLABLE).
- `emergency_contact_name` (VARCHAR(100), NULLABLE), `emergency_contact_phone` (VARCHAR(20), NULLABLE).
- `status` (VARCHAR(20), default 'ACTIVE'): `ACTIVE`, `INACTIVE`, `SUSPENDED`.
- **Constraint:** UNIQUE `(clinic_id, uhid)`.

#### 12. `patient_corrections`
Immutable audit log tracking field-level corrections to patient demographic records.
- `id` (VARCHAR(36), PK): UUID.
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE CASCADE, NOT NULL).
- `field_name` (VARCHAR(50), NOT NULL): Demographic or contact field modified.
- `old_value` (TEXT, NULLABLE): Historical value prior to modification.
- `new_value` (TEXT, NULLABLE): Updated replacement value.
- `reason` (TEXT, NOT NULL): Mandatory clinical or identity verification reason.
- `changed_by_user_id` (VARCHAR(36), FK -> `users.id` ON DELETE SET NULL, NULLABLE).
- `created_at` (TIMESTAMPTZ, NOT NULL): Timestamp of correction in UTC.

#### 13. `consent_records`
Patient data processing and medical treatment consent audit records.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE CASCADE).
- `consent_type` (VARCHAR(50), NOT NULL).
- `is_granted` (BOOLEAN, default TRUE).
- `granted_at` (TIMESTAMPTZ, NOT NULL).
- `ip_address` (VARCHAR(45), NULLABLE).
- `signature_hash` (VARCHAR(255), NULLABLE).

---

### 3.4 Appointments vs Real-Time Queue Tokens

#### 13. `appointments`
Calendar consultation bookings (Decoupled from live queue tokens; supports both online bookings and reception walk-in/phone bookings).
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT).
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE RESTRICT).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE RESTRICT).
- `appointment_date` (DATE, NOT NULL).
- `slot_start_time` (VARCHAR(8), NOT NULL), `slot_end_time` (VARCHAR(8), NOT NULL).
- `source` (VARCHAR(50), default 'ONLINE'): `ONLINE`, `WALK_IN`, `PHONE`.
- `status` (VARCHAR(50), default 'CONFIRMED'): `PENDING`, `CONFIRMED`, `CHECKED_IN`, `CANCELLED`, `COMPLETED`, `NO_SHOW`.
- `reason` (TEXT, NULLABLE).
- `cancellation_reason` (TEXT, NULLABLE): Reason logged upon cancellation.
- `rescheduled_from_id` (VARCHAR(36), FK -> `appointments.id` ON DELETE SET NULL, NULLABLE): Audit lineage reference to predecessor appointment.
- `checked_in_at` (TIMESTAMPTZ, NULLABLE): Physical front-desk verification timestamp.
- **Constraint / Partial Index:** Partial unique index `uq_appointment_active_slot` on `(doctor_id, appointment_date, slot_start_time)` WHERE `status != 'CANCELLED'`. Allows cancelled slots to be freed and immediately rebooked by another patient while preventing overlapping active bookings.

#### 14. `token_sequences`
Authoritative daily queue partition per doctor with row-level counter locking.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE RESTRICT).
- `sequence_date` (DATE, NOT NULL).
- `current_serving_token` (INT, NULLABLE): Token number currently in cabin.
- `last_assigned_token` (INT, default 0): Monotonic counter locked via `SELECT ... FOR UPDATE`.
- `is_active` (BOOLEAN, default TRUE).
- `is_paused` (BOOLEAN, default FALSE): Queue pause flag for doctor breaks / emergencies.
- `paused_reason` (VARCHAR(255), NULLABLE): Rationale broadcast to waiting displays.
- `paused_at` (TIMESTAMPTZ, NULLABLE): Timestamp queue was paused.
- **Constraint:** UNIQUE `(doctor_id, sequence_date)`.

#### 15. `tokens`
Real-time physical waiting queue tokens.
- `id` (VARCHAR(36), PK): UUID.
- `token_sequence_id` (VARCHAR(36), FK -> `token_sequences.id` ON DELETE CASCADE).
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE RESTRICT).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE RESTRICT).
- `appointment_id` (VARCHAR(36), FK -> `appointments.id` ON DELETE SET NULL, NULLABLE).
- `token_number` (INT, NOT NULL): Monotonic sequence number (1, 2, 3...).
- `display_token` (VARCHAR(50), NOT NULL, e.g. `CRD-001`).
- `source` (VARCHAR(50), default 'WALK_IN'): `ONLINE`, `WALK_IN`, `EMERGENCY`.
- `is_arrived` (BOOLEAN, default TRUE): **FALSE for online reserved tokens until desk check-in**.
- `status` (VARCHAR(50), default 'WAITING'): `RESERVED`, `WAITING`, `CALLED`, `IN_CONSULTATION`, `ON_HOLD`, `COMPLETED`, `SKIPPED`, `NO_SHOW`, `CANCELLED`.
- `is_priority` (BOOLEAN, default FALSE).
- `priority_reason` (VARCHAR(255), NULLABLE).
- `priority_set_by` (VARCHAR(36), FK -> `users.id` ON DELETE SET NULL, NULLABLE).
- `call_count` (INT, default 0): Number of times token was announced/recalled.
- `checked_in_at`, `called_at`, `consultation_start_at`, `consultation_end_at` (TIMESTAMPTZ, NULLABLE).
- `skipped_at` (TIMESTAMPTZ, NULLABLE): Timestamp patient was skipped.
- `skip_reason` (VARCHAR(255), NULLABLE): Reason for skipping.
- `returned_at` (TIMESTAMPTZ, NULLABLE): Timestamp skipped patient was returned to queue.
- `estimated_wait_minutes` (INT, default 0).
- **Constraint:** UNIQUE `(token_sequence_id, token_number)` (Guaranteed zero duplicate tokens).

#### 16. `queue_events`
Audit history recording every queue state transition and call action.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `token_id` (VARCHAR(36), FK -> `tokens.id` ON DELETE CASCADE).
- `previous_status` (VARCHAR(50), NULLABLE).
- `new_status` (VARCHAR(50), NOT NULL).
- `triggered_by_user_id` (VARCHAR(36), FK -> `users.id` ON DELETE SET NULL, NULLABLE).
- `event_reason` (VARCHAR(255), NULLABLE).
- `created_at` (TIMESTAMPTZ, NOT NULL).

---

### 3.5 Electronic Medical Records (EMR)

#### 17. `consultations`
Clinical examination notes, chief complaints, and observations.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT).
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE RESTRICT).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE RESTRICT).
- `token_id` (VARCHAR(36), FK -> `tokens.id` ON DELETE SET NULL, NULLABLE).
- `appointment_id` (VARCHAR(36), FK -> `appointments.id` ON DELETE SET NULL, NULLABLE).
- `chief_complaint` (TEXT, NOT NULL).
- `clinical_notes`, `past_medical_history`, `investigations_ordered`, `treatment_plan`, `advice_instructions` (TEXT, NULLABLE).
- `follow_up_date` (DATE, NULLABLE).
- `is_finalized` (BOOLEAN, default FALSE): **Permanent immutability lock**.
- `finalized_at` (TIMESTAMPTZ, NULLABLE).
- `addendum_notes` (TEXT, NULLABLE): Timestamped post-finalization amendment trail preserving authorship (Migrations 006 & 007).

#### 18. `vitals`
Patient triage vital signs.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE CASCADE).
- `consultation_id` (VARCHAR(36), FK -> `consultations.id` ON DELETE SET NULL, NULLABLE).
- `recorded_by_user_id` (VARCHAR(36), FK -> `users.id` ON DELETE RESTRICT).
- `systolic_bp`, `diastolic_bp`, `pulse_rate`, `respiratory_rate` (INT, NULLABLE).
- `temperature_f` (NUMERIC(4,1), NULLABLE), `spo2_percent` (INT, NULLABLE).
- `height_cm`, `weight_kg` (NUMERIC(5,1), NULLABLE), `bmi` (NUMERIC(4,1), NULLABLE).
- `recorded_at` (TIMESTAMPTZ, NOT NULL).

#### 19. `diagnoses`
ICD-10 diagnostic conditions.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `consultation_id` (VARCHAR(36), FK -> `consultations.id` ON DELETE CASCADE).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE CASCADE).
- `icd10_code` (VARCHAR(20), NULLABLE), `diagnosis_name` (VARCHAR(255), NOT NULL).
- `is_provisional` (BOOLEAN, default FALSE), `notes` (TEXT, NULLABLE).

#### 20. `prescriptions`
Prescription header record with cryptographic digital signature and QR verification code.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT).
- `consultation_id` (VARCHAR(36), FK -> `consultations.id` ON DELETE RESTRICT, UNIQUE).
- `doctor_id` (VARCHAR(36), FK -> `doctors.id` ON DELETE RESTRICT).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE RESTRICT).
- `rx_number` (VARCHAR(50), UNIQUE, NOT NULL, e.g. `RX-202611-00001`).
- `digital_signature_hash` (VARCHAR(255), NOT NULL): Cryptographic HMAC-SHA256 signature.
- `qr_verification_code` (VARCHAR(255), NOT NULL): Tamper-proof validation token.
- `pdf_storage_path` (VARCHAR(500), NULLABLE).
- `is_finalized` (BOOLEAN, default FALSE).

#### 21. `prescription_items`
Medication lines on an issued prescription.
- `id` (VARCHAR(36), PK): UUID.
- `prescription_id` (VARCHAR(36), FK -> `prescriptions.id` ON DELETE CASCADE).
- `drug_name` (VARCHAR(255), NOT NULL).
- `form` (VARCHAR(50), NOT NULL, e.g. `TABLET`, `CAPSULE`, `SYRUP`).
- `strength` (VARCHAR(50), NOT NULL, e.g. `500 mg`).
- `dose` (VARCHAR(50), NULLABLE, e.g. `1 Tablet`, `5 ml`, Migration 007).
- `frequency` (VARCHAR(50), NOT NULL, e.g. `1-0-1`, `0-0-1`, `SOS`).
- `timing` (VARCHAR(50), NOT NULL, e.g. `AFTER_MEAL`).
- `duration_days` (INT, NOT NULL), `total_quantity` (INT, NULLABLE).
- `instructions` (TEXT, NULLABLE): Multilingual intake directions.

---

### 3.6 Billing, Notifications & Audit Governance

#### 22. `payments`
Financial transactions for consultations and services.
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE RESTRICT).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE RESTRICT).
- `appointment_id` (VARCHAR(36), FK -> `appointments.id` ON DELETE SET NULL, NULLABLE).
- `token_id` (VARCHAR(36), FK -> `tokens.id` ON DELETE SET NULL, NULLABLE).
- `receipt_number` (VARCHAR(50), UNIQUE, NOT NULL, e.g. `RCP-202611-00001`).
- `amount` (NUMERIC(10,2), NOT NULL).
- `payment_method` (VARCHAR(50), NOT NULL): `CASH`, `UPI`, `CARD`, `NETBANKING`.
- `status` (VARCHAR(50), default 'COMPLETED'): `PENDING`, `COMPLETED`, `REFUNDED`, `FAILED`.
- `transaction_reference` (VARCHAR(100), NULLABLE).
- `collected_by_user_id` (VARCHAR(36), FK -> `users.id` ON DELETE RESTRICT).
- `notes` (TEXT, NULLABLE).

#### 23. `notifications`
External patient messaging log (SMS, WhatsApp, Web Push, Email).
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `user_id` (VARCHAR(36), FK -> `users.id` ON DELETE SET NULL, NULLABLE).
- `patient_id` (VARCHAR(36), FK -> `patients.id` ON DELETE SET NULL, NULLABLE).
- `channel` (VARCHAR(50), NOT NULL): `SMS`, `WHATSAPP`, `WEB_PUSH`, `EMAIL`.
- `notification_type` (VARCHAR(50), NOT NULL): `APPOINTMENT_CONFIRMED`, `TOKEN_ISSUED`, `NEAR_TURN`, `TOKEN_DELAY`.
- `recipient` (VARCHAR(100), NOT NULL).
- `message_body` (TEXT, NOT NULL).
- `status` (VARCHAR(50), default 'PENDING'): `PENDING`, `SENT`, `DELIVERED`, `FAILED`.
- `sent_at` (TIMESTAMPTZ, NULLABLE), `delivery_response` (TEXT, NULLABLE).

#### 24. `audit_logs`
Immutable compliance and security audit log (Special Rule 1.15).
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE SET NULL, NULLABLE).
- `user_id` (VARCHAR(36), FK -> `users.id` ON DELETE SET NULL, NULLABLE).
- `user_role` (VARCHAR(50), NOT NULL).
- `client_ip` (VARCHAR(45), NOT NULL).
- `user_agent` (VARCHAR(255), NULLABLE).
- `action` (VARCHAR(100), NOT NULL): E.g. `LOGIN_SUCCESS`, `PHI_VIEW`, `TOKEN_ISSUED`, `CONSULTATION_FINALIZED`.
- `resource_type` (VARCHAR(100), NOT NULL), `resource_id` (VARCHAR(100), NULLABLE).
- `details_json` (TEXT, NULLABLE): Sensitive PHI/passwords redacted.
- `created_at` (TIMESTAMPTZ, NOT NULL).

#### 25. `tv_displays`
Waiting Room TV display screen configurations (Migration `008_tv_displays_configuration`).
- `id` (VARCHAR(36), PK): UUID.
- `clinic_id` (VARCHAR(36), FK -> `clinics.id` ON DELETE CASCADE).
- `screen_code` (VARCHAR(50), NOT NULL): Unique code per clinic (e.g., `LOBBY-MAIN`, `CARDIO-1`).
- `display_name` (VARCHAR(150), NOT NULL): Human-readable label for TV placement.
- `layout_mode` (VARCHAR(30), default `'MULTI_COLUMN'`): `SINGLE_DOCTOR`, `TWO_DOCTORS`, or `MULTI_COLUMN`.
- `visible_doctor_ids_json` (TEXT, NOT NULL, default `'[]'`): JSON array of ordered doctor IDs visible on this TV (empty = all active doctors).
- `announcement_text` (TEXT, NULLABLE): Optional clinic-wide banner announcement.
- `announcement_enabled` (BOOLEAN, default `FALSE`).
- `show_masked_patient_name` (BOOLEAN, default `TRUE`): Toggle masked patient initials vs strict token-only display.
- `is_active` (BOOLEAN, default `TRUE`).
- Unique constraint: `uq_tv_display_clinic_screen` (`clinic_id`, `screen_code`).

---

## 4. Performance Indexes & Optimization

```sql
-- Queue lookup and ordering optimization
CREATE INDEX idx_token_sequences_lookup ON token_sequences(clinic_id, doctor_id, sequence_date);
CREATE INDEX idx_tokens_sequence_lookup ON tokens(token_sequence_id, token_number);
CREATE INDEX idx_tokens_doctor_status ON tokens(doctor_id, status);
CREATE INDEX idx_tokens_patient_id ON tokens(patient_id);
CREATE INDEX idx_queue_events_token_id ON queue_events(token_id);

-- Appointment slot lookup
CREATE INDEX idx_appointments_lookup ON appointments(doctor_id, appointment_date, status);
CREATE INDEX idx_appointments_patient_id ON appointments(patient_id);

-- Patient master search indexes
CREATE INDEX idx_patients_clinic_uhid ON patients(clinic_id, uhid);
CREATE INDEX idx_patients_phone ON patients(phone);
CREATE INDEX idx_patients_full_name ON patients(full_name);

-- EMR & Prescription lookups
CREATE INDEX idx_consultations_patient ON consultations(patient_id);
CREATE INDEX idx_consultations_doctor ON consultations(doctor_id);
CREATE INDEX idx_prescriptions_rx_number ON prescriptions(rx_number);
CREATE INDEX idx_prescriptions_patient_id ON prescriptions(patient_id);
CREATE INDEX idx_vitals_patient_id ON vitals(patient_id);
CREATE INDEX idx_diagnoses_consultation ON diagnoses(consultation_id);

-- Audit log indexing
CREATE INDEX idx_audit_logs_action ON audit_logs(action);
CREATE INDEX idx_audit_logs_created_at ON audit_logs(created_at);
```

---

## 5. Verification & Testing

Every table, constraint, foreign key, index, and reversible migration has been verified via the automated Pytest suite in `backend/tests/test_database_full.py`:
- **Connection probe:** Tested and passed.
- **Table creation:** All 27 schema tables (including `tv_displays` and enhanced `notifications`) verified.
- **Foreign keys:** Relationships across all tables verified.
- **Unique constraints:** Verified duplicate token rejection, overlapping slot rejection, and duplicate UHID rejection.
- **Indexes:** Verified presence of all search, lookup, and notification feed/tracking indexes (`ix_notifications_clinic_channel`, `ix_notifications_user_read`, `ix_notifications_event_status`).
- **Data insertion & retrieval:** Full synthetic seed verified (1 clinic, 8 specialties, 12 doctors in cabins 101-112, 10 patients, sample appointments, tokens, EMR, and audit logs).
- **Transaction rollback:** Verified rollback cleans state without orphaned records.
- **Alembic migration:** Verified `upgrade head` (`010_notification_events_and_inapp`) -> `downgrade -1` -> `upgrade head` in local PostgreSQL/SQLite.
