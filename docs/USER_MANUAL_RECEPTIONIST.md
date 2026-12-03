# ClinicFlow — Receptionist User Manual

**Role:** Front-Desk Receptionist (`RECEPTIONIST`, also accessible to authorized `NURSE` and `OWNER` roles)  
**View URL:** `?view=reception` (`Reception Desk` navigation tab)  
**Last Updated:** 2026-12-03

---

## 1. Purpose & Access Scope

The Reception Desk workspace enables front-desk staff to register patients, manage daily scheduled appointments, verify patient identity, check in arrivals to activate queue tokens, issue walk-in tokens, and flag verified priority cases (emergencies or senior citizens).

> [!IMPORTANT]
> **Strict Privacy Shielding (`AGENTS.md` Rule 11 & Rule 2.3):** Receptionists manage administrative demographics and queue flow only. Consultation notes, diagnoses, vitals, and prescription details are Protected Health Information (PHI) and are strictly blocked (`403 Forbidden`) for Receptionist accounts. Never share clinical details on desk monitors or waiting room sheets.

---

## 2. Signing In & Switching Languages

1. Open ClinicFlow in Chrome/Edge and select **`Reception Desk`** (`?view=reception`).
2. Enter your clinic-issued **Phone or Email** and **Password**, then click **`Sign In to Reception Desk`**.
   - Sessions use `HttpOnly` secure cookies (`SameSite=Strict`) — never leave a shared front-desk terminal signed in when unattended. Click **`Sign Out`** at the end of your shift.
3. To switch interface languages at any time, click **`EN`** (English), **`हिन्दी`** (Hindi), or **`ଓଡ଼ିଆ`** (Odia) in the top bar.

---

## 3. Navigation Overview (3 Primary Screens)

| Screen Tab | Purpose |
| :--- | :--- |
| **`Today's Patient List`** | Daily roster, check-in activation, priority tagging, no-show, and cancellation |
| **`Walk-In Registration`** | 6-step wizard to search/verify/register walk-in patients and issue a live queue token |
| **`Patient Search`** | Lookup by UHID, Name, or Phone; view demographics/appointment summary; start walk-in |

All date filters, timestamps, and queues operate in **clinic local time (`Asia/Kolkata` / IST)**.

---

## 4. Screen 1: Today's Patient List (`today-roster`)

Use this screen throughout the day to check in arriving patients with pre-booked appointments.

### 4.1 Filtering & Monitoring
- **Date Picker:** Defaults to today in IST (`Asia/Kolkata`).
- **Doctor Dropdown:** Filter by a specific doctor or view all doctors.
- **Status Filter:** Filter by `ALL`, `BOOKED` (pre-reserved), `WAITING`, `CALLED`, `IN_CONSULTATION`, `COMPLETED`, `NO_SHOW`, or `CANCELLED`.
- **Search Box:** Filter the current list by patient name, UHID, phone, or token number.
- **Live Updates:** Connected to the clinic WebSocket channel so status updates from doctors reflect automatically.

### 4.2 Checking In a Pre-Booked Patient
When a patient arrives at the front desk with an appointment (`BOOKED` status):
1. Locate the patient row and **verbally confirm identity** (Full Name + Age + Phone Number).
2. Click **`Check In`**.
3. In the confirmation modal:
   - Leave **Priority** unchecked for standard sequential arrival, OR check **`Emergency / Senior Priority`** and enter a clear **`Priority Reason`** (e.g., `"Senior citizen (78y)"` or `"Acute chest discomfort"`) when clinically/administratively justified.
   - Priority moves the patient ahead in the active waiting display order **without** re-numbering existing tokens.
4. Click **`Confirm Check-In`**. The patient's pre-reserved token immediately transitions into the doctor's active `WAITING` queue and appears on the Waiting Room TV (with masked initials).

### 4.3 Handling Cancellations & No-Shows
- **Cancel Appointment:** Click **`Cancel`**, select/enter a **Cancellation Reason**, and confirm. Cancelled slots release back to availability where applicable.
- **Mark No-Show:** If a patient does not arrive within clinic grace policy after their slot time, click **`Mark No-Show`**.

---

## 5. Screen 2: Walk-In Registration (`walk-in`)

Use this 6-step wizard when an unscheduled patient walks into the clinic.

### Step 1 — Patient Lookup
- Search by **UHID**, **Full Name**, or **10-digit Phone Number**.
- Always search **before** creating a new patient to prevent duplicate UHID records.

### Step 2 — Verify Identity (Existing Patient) or Create New Patient (Step 3)
- **If found:** Review Name, UHID, Phone, Age, and Gender with the patient at the counter, check the identity verification confirmation box, and proceed.
- **If no match found:** Switch to **Create New Patient**, enter:
  - **Full Name**
  - **Gender** (`MALE`, `FEMALE`, `OTHER`)
  - **Age (Years)** or Date of Birth
  - **Phone Number** (validated 10-digit/E.164 format)
  - Optional: Email, Address, Blood Group, Known Allergies, Emergency Contact Name & Phone
  - Confirm **Patient treatment and data privacy consent verified** (`consent_granted = true`).
  - Save patient to generate a unique clinic **UHID** (e.g., `UHID-YYYY-NNNNN`).

### Step 4 — Select Specialty & Doctor
- Choose the required **Specialty** and available **Doctor** (cabin label and current queue status are shown).
- Note: Doctors marked **`On Leave`** or with full daily caps cannot receive walk-ins unless reopened by the Clinic Owner.

### Step 5 — Visit Reason & Priority Review
- Enter the concise **Visit Reason** (e.g., `"Walk-in Consultation"`, `"Follow-up fever"`).
- Optionally mark **Priority** with an explicit **Priority Reason** if urgent/senior citizen.
- Click **`Issue Walk-In Token`**. The backend uses PostgreSQL row-level locking (`FOR UPDATE`) so two counters can never generate duplicate token numbers.

### Step 6 — Token Confirmation & Printing
- View the issued **Token Number** (e.g., `D02-014`), **Assigned Doctor & Cabin**, and **Estimated Wait**.
- Click **`Print Token Slip`** if giving a paper slip to the patient, or return to **`Today's Patient List`**.

---

## 6. Screen 3: Patient Search (`patient-search`)

1. Enter a **UHID**, **Full Name**, or **Phone Number** and run search.
2. Click a matching patient to inspect:
   - Demographics, emergency contact, allergies banner (non-EMR registration intake field), and consent status.
   - Administrative appointment history (dates, doctors, token status — **zero clinical consultation notes**).
3. Click **`Register Walk-In`** directly from the profile card to jump straight into Step 4 of the Walk-In Wizard pre-loaded with that verified patient.

---

## 7. Operational Best Practices & Dos/Don'ts

- **DO** confirm Phone + Full Name before checking in or linking an existing UHID.
- **DO** enter accurate priority reasons — all priority flags are recorded in immutable **`audit_logs`**.
- **DO NOT** attempt to photograph or export patient lists onto personal phones.
- **DO NOT** bookmark `?view=doctor-queue` for clinical note entry; clinical routes are enforced server-side (`403 Forbidden`).

---

## Related Documentation
- [Troubleshooting Guide](TROUBLESHOOTING.md)
- [Security & Permission Architecture](SECURITY.md)
- [Owner User Manual](USER_MANUAL_OWNER.md)
