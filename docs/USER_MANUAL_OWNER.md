# ClinicFlow — Clinic Owner / Administrator Manual

**Role:** Clinic Owner / Administrator (`OWNER`, `CLINIC_OWNER`, `ADMIN`, `SYSTEM_ADMIN`)  
**View URL:** `?view=owner` (`Owner Dashboard` navigation tab)  
**Last Updated:** 2026-12-03

---

## 1. Initial Provisioning & Signing In

### 1.1 First-Owner Provisioning (Production / New Clinics)
ClinicFlow **does not** ship with a hardcoded public admin account in production. The initial Clinic Owner must be created securely on the server CLI using:

```bash
python backend/scripts/provision_owner.py
```

See [Installation & Operations Guide](INSTALLATION_AND_OPERATIONS.md) and [Deployment Guide](DEPLOYMENT.md) for exact flags and password strength requirements (minimum 12 characters).

### 1.2 Signing In to Owner Console
1. Open ClinicFlow (`?view=owner`) and select **`Owner Dashboard`**.
2. Enter your provisioned Owner **Phone or Email** and **Password**.
3. Click **`Sign In to Owner Console`**.
4. Switch languages anytime via **`EN` / `हिन्दी` / `ଓଡ଼ିଆ`** in the top bar.

---

## 2. Screen 1: Daily & Period Reports (`reports`)

The Owner Reports screen provides zero-PHI operational analytics across the clinic in `Asia/Kolkata` (IST).

### 2.1 Filters & Time Windows
- **Period Mode:** Switch between **`DAILY`**, **`WEEKLY`**, and **`MONTHLY`**.
- **Target Date:** Pick any reference IST date (defaults to today in `Asia/Kolkata`).
- **Doctor Filter:** Inspect clinic-wide aggregates or filter down to a specific physician.
- **Refresh:** Pull latest live totals at any time.

### 2.2 Key Metrics Displayed
- **Total Appointments & Check-Ins**
- **Walk-In vs. Pre-Booked Split**
- **Completed Consultations, No-Shows, and Cancellations**
- **Average Wait Time & Consultation Duration**
- **Per-Doctor Workload Breakdown**

### 2.3 Exporting Reports
- Click **`Export CSV`** or **`Export JSON`** to download zero-PHI operational summaries (`clinicflow-report-...`) for clinic accounting, staffing reviews, and regulatory MIS.

---

## 3. Screen 2: Clinic Settings (`settings`)

The Settings workspace has **6 configuration sub-tabs**. Every change saves directly to PostgreSQL/SQLite and records an audit entry in `audit_logs`.

### 3.1 `Clinic Profile & Timings`
- Update clinic display name, registration number, phone, email, address, and opening/closing timings.
- Toggle active **Working Days** (`MON`–`SUN`).
- Click **`Save Clinic Profile`**.

### 3.2 `Doctors, Schedules & Specialties`
Manage clinical capacity without touching database rows:
- **Specialties:** Add or toggle medical specialties (e.g., General Medicine, Pediatrics, Gynecology, Orthopedics).
- **Doctor Profiles:**
  - Create new doctor user + physician profile (Name, Phone, Email, Password, Qualification, Registration No., Specialty, Cabin/Room Label, Consultation Fee, Average Consultation Minutes, Daily Max Walk-In/Appointment caps).
  - Edit existing doctor details, reassign cabins, or deactivate/reactivate doctors.
- **Weekly Schedules:** Configure morning/evening shift windows per weekday and slot duration.
- **Doctor Leaves:** Schedule planned leave dates so the Patient Portal and Reception Desk automatically show **`On Leave`** and block bookings on those days.

### 3.3 `Reception & Staff Accounts`
Manage non-physician clinic logins safely:
- **Create Staff Account:** Provision accounts with role **`RECEPTIONIST`**, **`NURSE`**, or **`TV_DISPLAY`**, assigning Full Name, Phone, Email, and initial strong password.
- **Edit / Deactivate Staff:** Update contact fields or deactivate accounts immediately when staff leave (`is_active = false`). All login revocation takes effect via session/refresh token invalidation.
- **Best Practice:** Create a dedicated **`TV_DISPLAY`** account exclusively for waiting room monitors — never sign a waiting room TV in with a Receptionist or Owner account!

### 3.4 `Queue Policies & Limits`
Configure clinic-wide operational rules:
- Walk-in vs. appointment allocation limits and daily queue caps
- No-show grace window minutes
- Priority bump enablement rules
- Default slot buffer minutes

### 3.5 `Languages & Waiting Room` (`TVDisplayConfigManager`)
- **Supported Display Languages:** Toggle enabled languages (`en`, `hi`, `or`) and clinic default display language.
- **Audio Announcement Languages:** Configure voice announcement languages (`English`, `Hindi`, `Odia`).
- **Waiting Room TV Screens (`tv_displays`):**
  - Create and configure multiple physical lobby displays by `screen_code` (e.g., `LOBBY-MAIN`, `FIRST-FLOOR`, `PEDIATRICS-WING`).
  - Choose each screen's layout mode: **`SINGLE_DOCTOR`**, **`TWO_DOCTORS`**, or **`MULTI_COLUMN`**.
  - Assign specific doctors to each physical screen, toggle chime/voice announcements, and manage custom clinic ticker notices.

### 3.6 `Notification Preferences`
- Toggle notification channels (`SMS`, `WhatsApp`, `Email`, `In-App`) and reminder lead times (e.g., tokens-ahead alert when 3 patients remain before turn).
- Note: External SMS/WhatsApp/Email delivery requires configuring provider credentials in server environment variables; when unconfigured, notifications gracefully remain in in-app/audit log status (`UNAVAILABLE` external dispatch) without breaking clinic queues.

---

## 4. Security & Operational Governance Responsibilities

1. **Rotate Credentials Periodically:** Enforce strong unique passwords for every staff member and doctor; prohibit credential sharing.
2. **Audit Review:** Ensure system administrators maintain nightly encrypted backups (see [Backup & Recovery Guide](BACKUP_AND_RECOVERY.md)).
3. **Never Leave Unattended Terminals Open:** Sign out when stepping away from reception or owner dashboards.

---

## Related Documentation
- [Installation & Operations Guide](INSTALLATION_AND_OPERATIONS.md)
- [Backup & Recovery Guide](BACKUP_AND_RECOVERY.md)
- [Waiting Room TV Setup Guide](WAITING_ROOM_TV_SETUP.md)
- [Security & Permission Architecture](SECURITY.md)
