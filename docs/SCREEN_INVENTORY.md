# Screen Inventory & Role-Specific UX Specifications
## ClinicFlow — Screen-by-Screen Interaction Architecture

**Document Version:** 1.0.0  
**Design Role:** Senior Healthcare SaaS UI/UX Designer  
**Date:** November 2026  

---

## 1. Master Screen Inventory

| Screen ID | Screen Title | Primary User Role | Primary Device | Primary Function |
|---|---|---|---|---|
| **SCR-01** | Unified Portal Login | All Roles (`OWNER`, `DOCTOR`, `RECEPTIONIST`, etc.) | Desktop & Mobile | Role-aware secure credential entry and session initialization |
| **SCR-02** | Patient Online Booking | `PATIENT` | Mobile & Desktop | Specialty filter, doctor selection, slot reservation, confirmation |
| **SCR-03** | Patient Live Token Tracker | `PATIENT` | Mobile First | Real-time queue position, estimated wait time, audio prompt |
| **SCR-04** | Reception Desk & Queue Hub | `RECEPTIONIST` | Desktop (Wide) | Walk-in registration, search, check-in, token slip print |
| **SCR-05** | Walk-in Patient Modal | `RECEPTIONIST` | Desktop & Tablet | Rapid demographic entry (UHID auto-generation), triage intake |
| **SCR-06** | Doctor Consultation Workspace | `DOCTOR` | Desktop & Tablet | Queue advancement, vitals inspection, chief complaint, ICD-10 |
| **SCR-07** | Digital Prescription Drawer | `DOCTOR` | Desktop | Medication search, dosage calculator, instructions, signed PDF |
| **SCR-08** | Waiting Room TV Display | Public / `TV_DISPLAY` | Fullscreen 1080p/4K | Multi-cabin live tokens, calling announcements, bilingual alerts |
| **SCR-09** | Owner Operational Dashboard | `OWNER` | Desktop & Tablet | Daily footfall, average wait times, doctor throughput, revenue |
| **SCR-10** | Immutable Audit Log Viewer | `OWNER` | Desktop | Chronological PHI access and mutation logs with filter by actor |

---

## 2. Role-Specific UX Specifications

### 2.1 Screen SCR-01: Unified Portal Login
- **Layout:** Centered card on a subtle slate canvas with soft ambient blue blur.
- **Components:**
  - Clinic branding logo and title: *"ClinicFlow Health System"*.
  - Role pill selector (`DOCTOR`, `RECEPTION`, `ADMIN/OWNER`, `NURSE`, `PATIENT`) for fast profile context.
  - Input fields: Mobile Number / Email and Password (with show/hide eye toggle).
  - Submit Button: Full-width primary blue button with loading spinner state.
  - Footer: Security compliance badge (*"Protected by 256-bit encryption • DISHA Compliant"*).
- **Responsive:**
  - Desktop: 440px wide centered card.
  - Mobile: Fullscreen edge-to-edge container with bottom-anchored submit button for one-handed thumb ergonomics.

### 2.2 Screen SCR-02: Patient Online Booking (Mobile-First)
- **Layout:** Step-by-step progress flow with high-contrast tactile selection cards.
- **Step 1: Specialty & Doctor Selection:** Visual specialty pills (Cardiology, Pediatrics, Orthopedics, General Medicine) with doctor avatar, qualifications, room number, and consultation fee.
- **Step 2: Date & Slot Picker:** Horizontal date scrollbar followed by available time slots grouped into Morning (9:00 AM–1:00 PM) and Evening (4:00 PM–8:00 PM).
- **Step 3: Patient Identification:** Mobile number verification with auto-filled demographic profile if previously registered.
- **Step 4: Token Reservation Ticket:** Generates confirmed booking card showing:
  - Doctor Name & Specialty
  - Date & Slot Time (e.g., `10:15 AM - 10:30 AM`)
  - Reserved Token Prefix (e.g., `CRD-008`)
  - Prominent Arrival Notice: *"Please check in at the reception desk 10 minutes prior to your slot to activate your queue token."*

### 2.3 Screen SCR-03: Patient Live Token Tracker
- **Layout:** Clean, distraction-free mobile card interface.
- **Hero Element:** Large circular status pulse showing:
  - Current Serving Token in Doctor's Cabin (e.g. `CRD-005`).
  - Your Reserved Token (e.g. `CRD-008`).
  - Remaining Tokens Ahead: `3 patients ahead`.
  - Estimated Wait Time: `~25 minutes`.
- **Live State Switcher:**
  - When token changes to `CALLED`, the screen pulses amber/blue with an auditory chime and vibrates the mobile device, displaying: *"Proceed to Cabin 102 (Dr. Subhashree Mohapatra)"*.

### 2.4 Screen SCR-04 & SCR-05: Reception Desk & Walk-in Modal
- **Layout:** High-density, professional dual-column desktop layout.
- **Left Column (Search & Intake):**
  - Instant Omni-search bar (searches by UHID `CF-YYYYMM-XXXXX`, Phone, or Full Name with 200ms debounce).
  - Prominent Primary Button: `+ Register Walk-in Patient (Ctrl+N)`.
  - Today's Appointments table with one-click **"Check-in & Issue Token"** button that changes status from `CONFIRMED` to `WAITING`.
- **Right Column (Live Cabin Overview):**
  - Doctor queue summary cards showing 10+ doctors, current serving token, waiting count, and doctor availability status (`AVAILABLE`, `IN_CONSULTATION`, `ON_BREAK`).
- **Emergency Action:** Dedicated `Bump Priority` button allowing receptionist to flag emergency trauma or senior citizen cases with required clinical reason.

### 2.5 Screen SCR-06 & SCR-07: Doctor Consultation Workspace
- **Layout:** Three-panel master-detail clinical cockpit designed for minimum mouse travel.
- **Left Panel (Queue Navigator):**
  - Active waiting tokens ordered by priority and arrival time.
  - Big prominent tactile action button: **"Call Next Patient"** (with hotkey `Alt+N`).
  - Patient cards showing: Token #, Full Name, Age/Gender, Vitals Alert Badge (e.g., `BP 150/95 ⚠️ High`).
- **Center Panel (EMR Examination):**
  - Patient banner: Name, UHID, Blood Group, Age, Allergies in red pill tags.
  - Triage Vitals Bar: Systolic/Diastolic BP, Heart Rate, SpO2, Temperature, Height, Weight, and Auto-calculated BMI (`22.4 - Normal`).
  - Chief Complaints tagger with duration input.
  - Clinical examination notes (rich textarea with voice-to-text dictation support).
  - Searchable ICD-10 diagnostic coding field.
- **Right Panel / Slide-Over (Prescription Builder):**
  - Medication autocomplete search (Generic + Brand names).
  - Fast dosage pills (`1-0-1`, `1-1-1`, `0-0-1`, `SOS`), food relation (`After Food`), and duration stepper (`5 days`, `10 days`).
  - Immediate action: **"Finalize Consultation & Sign Prescription"** (Locks medical record and generates PDF).

### 2.6 Screen SCR-08: Waiting Room Multilingual TV Display (1080p/4K)
- **Layout:** Clean high-contrast grid divided into 6 to 12 doctor cabin cards.
- **Visual Design:**
  - Deep Navy header with Clinic Name, Real-time Clock (`Asia/Kolkata`), and live emergency ticker.
  - Multi-cabin split cards:
    - Top: Cabin # (e.g., `CABIN 102`) & Specialty (`Cardiology`).
    - Middle: Doctor Name (`Dr. Subhashree Mohapatra`).
    - Hero: Massive high-contrast active token box (`CRD-008`).
    - Bottom: Horizontal queue of next 3 tokens (`CRD-009`, `CRD-010`, `CRD-011`).
- **Calling Event Animation:**
  - When a doctor calls a patient, the corresponding cabin card illuminates with a sapphire glow and pulsing border.
  - The screen displays a trilingual banner:
    - English: *"Token CRD-008 -> Cabin 102"*
    - Hindi: *"टोकन CRD-008 -> केबिन 102"*
    - Odia: *"ଟୋକନ CRD-008 -> କ୍ୟାବିନ 102"*
  - Dual-tone hospital chime plays through the TV soundbar.

### 2.7 Screen SCR-09 & SCR-10: Owner Operational Analytics & Audit Log
- **Layout:** Spacious executive dashboard with 4 top-line KPI cards:
  1. *Total Patient Footfall:* `124 Patients` (`+14% vs avg`).
  2. *Average Wait Time:* `18.4 mins` (`-3.2 mins improvement`).
  3. *Average Consult Time:* `11.8 mins`.
  4. *Doctor Utilization Rate:* `89.2%`.
- **Interactive Visualizations:**
  - Hourly arrival distribution chart (identifying 10:00 AM peak rush).
  - Doctor-wise patient volume and average consultation duration bar chart.
- **Compliance Audit Viewer:**
  - Filterable table displaying actor ID, timestamp, client IP, action type (`PHI_ACCESS`, `TOKEN_ISSUED`, `RX_PRINTED`), and affected resource.

---

## 3. Trilingual UI String Layout & Odia Expansion Support

In Odia (ଓଡ଼ିଆ) and Hindi (हिन्दी), clinical phrases expand in character count and vertical glyph space:
- English: *"In Consultation"* (15 chars) $\rightarrow$ Hindi: *"परामर्श जारी है"* (16 chars) $\rightarrow$ Odia: *"ଡାକ୍ତରୀ ପରାମର୍ଶ ଚାଲିଛି"* (22 chars, +46% length).
- English: *"Doctor Cabin"* (12 chars) $\rightarrow$ Hindi: *"डॉक्टर केबिन"* (13 chars) $\rightarrow$ Odia: *"ଡାକ୍ତରଙ୍କ କ୍ୟାବିନ"* (16 chars).
- English: *"Waiting Time"* (12 chars) $\rightarrow$ Hindi: *"प्रतीक्षा समय"* (13 chars) $\rightarrow$ Odia: *"ଅପେକ୍ଷା ସମୟ"* (12 chars).

**Defensive Layout Rules Implemented:**
1. All button containers use `min-w-[120px]` or `w-full` on mobile, avoiding fixed narrow widths that clip text.
2. Odia conjunct lines enforce `line-height: 1.6` (`leading-relaxed`) to prevent vowel marker collision.
3. Card titles use `flex-wrap` and `break-words` with `overflow-visible`.

