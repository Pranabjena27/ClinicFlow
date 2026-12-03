# ClinicFlow — Waiting Room TV Setup Instructions

**Role Used:** Restricted `TV_DISPLAY` Account (Recommended)  
**View URL:** `?view=waiting-room` (optional screen selector: `?view=waiting-room&screen=LOBBY-MAIN`)  
**Last Updated:** 2026-12-03

---

## 1. Privacy & Security Design for Waiting Room Displays

Waiting room monitors face public areas, so ClinicFlow enforces strict guardrails (`AGENTS.md` Rules 11, 17, 2.5):
- **Authenticated Restricted Role:** TV terminals must sign in using a dedicated **`TV_DISPLAY`** account provisioned by the Clinic Owner (never log in as Doctor, Receptionist, or Owner).
- **Zero PHI Exposure:** The `/api/v1/queues/tv-display` API and `tv_display` WebSocket feed transmit **only** token numbers, cabin labels, queue status, doctor name/specialty, masked patient initials (e.g., `S*** M***`), and clinic announcements. Patient full names, phone numbers, UHIDs, and diagnoses are never transmitted to the TV view.

---

## 2. Step-by-Step Setup

### Step 1 — Create the `TV_DISPLAY` Account & Screen Config (Owner Dashboard)
1. Sign in to **`Owner Dashboard` (`?view=owner`)** → **`Clinic Settings`** → **`Reception & Staff Accounts`**.
2. Create a staff account with Role = **`TV_DISPLAY`** (e.g., `tv-lobby@clinic.local`) and a strong password.
3. Switch to **`Languages & Waiting Room`** (`TVDisplayConfigManager`):
   - Create/verify your display config (for example, Screen Code **`LOBBY-MAIN`**).
   - Select layout mode:
     - **`SINGLE_DOCTOR`** — Large hero focus for 1 consulting room/cabin.
     - **`TWO_DOCTORS`** — Side-by-side split view for 2 active cabins.
     - **`MULTI_COLUMN`** — Multi-doctor grid for main clinic waiting halls.
   - Assign which doctors appear on this screen and configure default language (`EN`, `HI`, or `OR`).
   - Save settings.

### Step 2 — Connect the Display Hardware
- Connect the waiting room 1080p/4K TV or monitor to a dedicated mini-PC, Raspberry Pi, Android TV box with Chrome, or clinic display PC via HDMI.
- Disable OS screen sleep, screensavers, and automatic sleep timers so the display stays awake throughout clinic hours.
- Ensure stable clinic Wi-Fi or wired Ethernet (wired LAN preferred for sub-second WebSocket stability).

### Step 3 — Launch & Authenticate Browser
1. Open **Google Chrome** or **Microsoft Edge** and navigate to:
   - Default clinic screen: `https://<your-clinic-domain>/?view=waiting-room`
   - Specific multi-screen zone: `https://<your-clinic-domain>/?view=waiting-room&screen=LOBBY-MAIN`
2. Sign in with the **`TV_DISPLAY`** credentials created in Step 1.
3. Select the matching **Screen Code** if multiple screens exist and haven't been passed via `?screen=`.

### Step 4 — Unlock Browser Audio & Enter Fullscreen (Critical!)
Modern browsers block automated Web Audio chimes and SpeechSynthesis until a user clicks inside the page once after launch:
1. Click the **`Voice ON / Sound`** toggle button (or anywhere on the TV controls bar) **once** after signing in so the browser unlocks Web Audio (`AudioContext`) and speech announcements.
2. Select the spoken & display language using the TV language buttons:
   - **`EN`** — English display + `en-IN` voice (`"Token number ..., please proceed to Cabin ..."`)
   - **`हिन्दी`** — Hindi Devanagari display + `hi-IN` voice
   - **`ଓଡ଼ିଆ`** — Odia display (Noto Sans Odia bundled) + `or-IN` voice (note: voice synthesis pronunciation quality for `or-IN` depends on OS/browser TTS voice packs installed on the kiosk machine; visual Odia text displays cleanly on all systems via bundled fonts).
3. Click **`Fullscreen`** (or press `F11` in Chrome/Edge) to hide browser toolbars.

---

## 3. Verifying Live Operation

Before opening the clinic for patients:
1. Verify the header shows **`LIVE • WebSocket`** (green badge) and the live **`Asia/Kolkata (IST)`** clock matches wall time.
2. From Reception or Doctor Desk, check in a synthetic/test verification patient (or during live queue operation, call the first patient) and confirm:
   - Token appears under **`Now Serving`** (with **`PLEASE ENTER`** indicator).
   - Next up to 3 waiting tokens appear under **`Next Three Tokens`**.
   - Audio two-tone chime + voice announcement plays cleanly over waiting room speakers.
   - Only masked initials (`X*** Y***`) appear on screen.

---

## 4. Network Resilience & Auto-Reconnect

- If Wi-Fi drops briefly, the TV header updates to **`Reconnecting...`** and automatically executes exponential-backoff WebSocket reconnection (`PING`/`PONG` heartbeat every 30s).
- On reconnect, the backend automatically sends an **authoritative full queue snapshot** before streaming incremental updates — you do not need to manually refresh the TV browser.
- If a doctor clicks **`Pause Queue`**, the doctor's column displays **`Doctor Briefly Unavailable`** cleanly until resumed.

---

## Related Documentation
- [Owner User Manual](USER_MANUAL_OWNER.md)
- [Troubleshooting Guide](TROUBLESHOOTING.md)
- [Known Limitations](KNOWN_LIMITATIONS.md)
