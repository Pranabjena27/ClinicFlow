# ClinicFlow — Doctor User Manual

**Role:** Consulting Physician (`DOCTOR`)  
**View URL:** `?view=doctor-queue` (`Doctor Dashboard` navigation tab)  
**Last Updated:** 2026-12-03

---

## 1. Purpose & Clinical Governance

The Doctor Dashboard provides two tightly integrated clinical screens:
1. **`Doctor Queue`** — Manage your independent daily cabin queue (`WAITING` → `CALLED` → `IN_CONSULTATION` → `COMPLETED`) with one-click Waiting Room TV announcements and patient safety breaks.
2. **`Patient History & Consultation`** — Review longitudinal medical records, record vitals and diagnoses, author structured prescriptions, finalize immutable consultation records, append post-finalization addenda, and print/download signed prescriptions.

> [!IMPORTANT]
> - **Independent Doctor Queues (`AGENTS.md` Rule 13):** Calling, pausing, skipping, or completing tokens affects **only** your doctor daily queue (`queue_days` partition).
> - **Zero Offline PHI Caching (`AGENTS.md` Rule 16):** Patient histories, vitals, and prescriptions are never persisted to browser `localStorage` or offline storage. Closing or signing out leaves zero clinical records on the device.
> - **No Automated Clinical Diagnoses:** ClinicFlow is a clinical workflow tool; no AI auto-generates or alters diagnoses or prescriptions.

---

## 2. Signing In & Selecting Your Profile

1. Navigate to **`Doctor Dashboard`** (`?view=doctor-queue`).
2. Sign in with your **Doctor Account** Phone/Email and Password.
3. Your assigned doctor profile loads automatically (clinic owners/admins inspecting the desk can use the doctor selector if authorized, while doctors are scoped to their clinic records).
4. Ensure your top-bar language preference (`EN`, `हिन्दी`, `ଓଡ଼ିଆ`) matches how you want desk labels displayed.

---

## 3. Screen 1: Doctor Queue (`DoctorQueueConsole`)

### 3.1 Live Queue KPIs & Status Controls
At the top of your desk you see:
- **Cabin Label & Schedule Status** (shows whether you are scheduled for today in `Asia/Kolkata`, and any active leave status).
- **Queue Counters:** Waiting count, Called/In Consultation active patient, Hold count, and Completed Today count.
- **Pause / Resume Queue Toggle:** Click **`Pause Queue`** when stepping away for an emergency or break, and enter an optional break reason (e.g., `"Emergency ward round — 15 mins"`). The Waiting Room TV immediately reflects your cabin's temporary pause notice. Click **`Resume Queue`** when back.

### 3.2 Advancing Patients Through the Queue FSM
Tokens strictly follow valid state transitions (`WAITING` → `CALLED` → `IN_CONSULTATION` → `COMPLETED`, plus `ON_HOLD`, `SKIPPED`/`NO_SHOW`, `CANCELLED`). Illegal state jumps are blocked server-side (`409 Conflict`).

| Action Button | Valid From State | What Happens |
| :--- | :--- | :--- |
| **`Call Next Patient`** | `WAITING` (when no patient is actively `CALLED`/`IN_CONSULTATION`) | Promotes the highest-priority next waiting token (`is_priority DESC, token_number ASC`) to `CALLED` and triggers the Waiting Room TV audio chime + voice announcement in EN/HI/OR. |
| **`Recall`** | `CALLED` | Re-triggers the Waiting Room TV announcement if the patient did not enter immediately. |
| **`Start Consultation`** | `CALLED` or `WAITING` (direct start if promoted) | Transitions patient to `IN_CONSULTATION` and opens **Screen 2 (`Patient History & Consultation`)** automatically. |
| **`On Hold`** | `WAITING` / `CALLED` / `IN_CONSULTATION` | Moves patient out of the active chair slot into `ON_HOLD` (e.g., sent for diagnostic X-ray/lab sample) with a reason note. |
| **`Skip Patient`** | `CALLED` | Marks a patient who did not respond (`SKIPPED`) with an audit reason so the next waiting patient can be called. |
| **`Return`** | `ON_HOLD` or `SKIPPED` | Returns the patient back into the `WAITING` queue when they return to the clinic. |
| **`Cancel`** | `WAITING` / `ON_HOLD` | Cancels an unused token with reason. |
| **`Priority`** | `WAITING` | Marks urgent priority with reason without re-numbering tokens. |

### 3.3 Completed Today Panel
At the bottom of the Doctor Queue view, **`Completed Today`** lists patients finalized during the current IST day so you can reopen a finalized chart cleanly to **view**, **print**, or **append an addendum**.

---

## 4. Screen 2: Patient History & Consultation (`PatientConsultationScreen`)

When you click **`Start Consultation`** (or **`Open Consultation`** on an active token), Screen 2 opens with a two-column clinical layout:

### 4.1 Left Column — Longitudinal Patient Medical History (PHI)
- Displays **UHID**, Full Name, Age, Gender, Blood Group, and a prominent **Allergies Alert Banner** whenever documented allergies exist.
- Switch between three clinical history tabs:
  1. **`Previous Visits`**: Past finalized consultations, chief complaints, diagnoses, clinical notes, and addenda.
  2. **`Prescriptions`**: Historical prescriptions (`RX-YYYY-NNNNN`), medicines, dosage regimens, and verification status.
  3. **`Vitals`**: Historical blood pressure, pulse, temperature, $\text{SpO}_2$, height, weight, and calculated BMI.

### 4.2 Right Column — Current Consultation Form
1. **Chief Complaint** & **History of Present Illness (HPI)** / **Symptom Duration**.
2. **Vital Signs** (Systolic/Diastolic BP, Pulse BPM, Temperature °F/°C, Respiratory Rate, $\text{SpO}_2$ %, Height cm, Weight kg — **BMI** auto-calculates in real time).
3. **Clinical Examination Notes**.
4. **Structured Diagnoses**: Add one or more diagnoses (`Diagnosis Name`, optional `ICD-10 Code`, `Primary` vs `Differential`, `Confirmed` vs `Provisional`).
5. **Treatment Plan & Follow-up**: Care advice, diagnostic lab/imaging requests, follow-up date (`Asia/Kolkata` calendar), and follow-up instructions.
6. **Structured Prescription Builder**:
   - Add medicine rows (`Medicine Name`, `Dosage Strength`, `Form`: `TABLET`, `CAPSULE`, `SYRUP`, `INJECTION`, `DROPS`, `OINTMENT`, `INHALER`, `Frequency` e.g. `1-0-1`, `Duration Days`, `Food Timing`: `AFTER_MEAL`, `BEFORE_MEAL`, `WITH_MEAL`, `ANYTIME`, and special instructions).
   - Remove or reorder draft items freely prior to finalization.

### 4.3 Saving Draft vs. Finalizing (Immutability Rule)
- **`Save Draft`**: Saves work in progress (`is_finalized = false`) without closing the queue token. Use this if you step away or wait for an immediate test report while the patient is in consultation.
- **`Save & Finalize Consultation`**:
  1. Executes inside an atomic database transaction: locks the consultation (`is_finalized = true`), issues an official **tamper-evident Prescription (`RX-...`)** with a deterministic SHA-256 verification signature & QR verification payload (if medicines were prescribed), writes an immutable audit log, and marks the active queue token **`COMPLETED`**.
  2. **Immutability Warning (`AGENTS.md` Rule 2.3):** Once finalized, consultation notes, diagnoses, and issued prescriptions **cannot be edited or deleted**.

### 4.4 Appending Post-Finalization Addenda
If additional observations or test interpretations arrive after finalizing:
1. Reopen the completed consultation from **Completed Today** or patient history.
2. Scroll to the **Clinical Addendum** box, write the supplementary note, and click **`Append Addendum`**.
3. The backend appends a timestamped, doctor-attributed addendum while preserving the original finalized record untouched.

### 4.5 Printing & Verifying Prescriptions (`PrintablePrescriptionModal`)
- After finalization (when medicines exist), click **`Print / View Prescription`**.
- The printable layout includes:
  - Clinic header, registration number, address, and Doctor qualification/registration ID
  - Patient demographics (UHID, Age, Gender) and Consultation Date (`Asia/Kolkata`)
  - Diagnoses, structured medication table, dietary/food timings, and follow-up notes
  - **Verification QR Code & Checksum Reference** pointing to the read-only prescription verification endpoint (`/api/v1/prescriptions/{prescription_id}/verify?signature=...`)
- Click **`Print`** to send to the desk laser printer or save as PDF.

---

## 5. Returning to Queue & End-of-Shift Checklist

1. Click **`Back to Queue`** (`onBackToQueue`) after printing or finishing your notes to call the next waiting patient.
2. Confirm no patients remain unintentionally `CALLED` or `IN_CONSULTATION` at clinic close.
3. Click **`Sign Out`** in the header so clinical PHI sessions do not remain active on shared clinic hardware.

---

## Related Documentation
- [Security & PHI Protection Rules](SECURITY.md)
- [Troubleshooting Guide](TROUBLESHOOTING.md)
- [API Documentation](API_DOCUMENTATION.md)
