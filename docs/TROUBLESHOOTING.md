# ClinicFlow — Troubleshooting Guide

**Audience:** Clinic IT Administrators, Deployment Engineers, Support Staff  
**Last Updated:** 2026-12-03

---

## 1. Backend & Database Issues

### 1.1 `/api/v1/health` Returns `503 Service Unavailable` or `"degraded"`
**Symptoms:** Browser header shows offline/degraded indicator, or Docker healthcheck fails.
**Causes & Resolution:**
1. **PostgreSQL not started / unreachable:**
   - Docker: Check `docker compose -f docker-compose.prod.yml ps` and `docker compose -f docker-compose.prod.yml logs postgres`.
   - Local dev: Verify PostgreSQL service is running or SQLite file path is writable.
2. **Invalid `DATABASE_URL`:**
   - Ensure `DATABASE_URL` matches `postgresql+psycopg2://<user>:<password>@<host>:5432/<db>` (production/staging) or `sqlite:///./clinicflow.db` (development only).
3. **Production config validation blocked startup:**
   - Run `python -m app.core.config --validate` inside `backend/` to inspect exact environment validation errors (e.g., default/short `SECRET_KEY`, `ENVIRONMENT=production` pointing to SQLite, `COOKIE_SECURE=false` in production, or missing `CORS_ORIGINS`).

### 1.2 Alembic Migration Error (`Multiple head revisions` or `Target database is not up to date`)
**Resolution:**
1. Inspect current migration status from `backend/`:
   ```bash
   python -m alembic current
   python -m alembic heads
   ```
2. Apply pending migrations cleanly:
   ```bash
   python -m alembic upgrade head
   ```
3. Never modify database tables with raw SQL; always generate and review an Alembic revision (`python -m alembic revision --autogenerate -m "..."`).

### 1.3 `409 Conflict` on Queue Transition (`Call Next`, `Start Consultation`, `Skip`, `Hold`)
**Cause:** ClinicFlow enforces strict Finite State Machine (FSM) rules on tokens (`WAITING` → `CALLED` → `IN_CONSULTATION` → `COMPLETED`) to prevent race conditions across tabs or roles.
**Resolution:**
- Refresh the Doctor Queue view (or wait ~1 second for WebSocket sync). Another desk tab or doctor click may have already updated the token's state.
- Ensure any currently `CALLED` or `IN_CONSULTATION` token is completed, put **`On Hold`**, or **`Skipped`** before calling the next waiting patient.

### 1.4 `403 Forbidden` or `401 Unauthorized` Errors
**Causes & Resolution:**
1. **Role Boundary Enforcement:** Receptionists and TV displays cannot access clinical consultation notes, diagnoses, or prescriptions (`403 Forbidden` by design). Sign in with a `DOCTOR` account for clinical views.
2. **Cookies Rejected Over HTTP in Staging/Production:**
   - If `COOKIE_SECURE=true` is set, browsers will **not** transmit `HttpOnly` auth cookies over plain `http://` URLs (except `localhost` in modern Chromium).
   - Ensure the site is served via **HTTPS (`https://...`)** behind Nginx TLS termination.
3. **Account Rate-Limited After 5 Failed Logins:**
   - Login sliding-window rate limiting blocks repeated failed attempts for 15 minutes. Wait 15 minutes or verify credentials before retrying.

---

## 2. Frontend, Build & Local Windows Issues

### 2.1 Windows PowerShell Blocks `npm` (`running scripts is disabled on this system`)
**Symptom:** Running `npm run dev` or `npm test` fails with `PSSecurityException` on `npm.ps1`.
**Fix:** Use `npm.cmd` explicitly in Windows PowerShell:
```powershell
npm.cmd --prefix frontend run dev
npm.cmd --prefix frontend run test -- --run
npm.cmd --prefix frontend run build
```

### 2.2 TypeScript / Vite Build Errors
**Symptom:** `npm.cmd --prefix frontend run build` fails.
**Fix:**
1. Reinstall clean dependencies inside `frontend/`: `npm.cmd ci` (or `npm.cmd install`).
2. Run typecheck alone to see exact line errors: `npx.cmd --prefix frontend tsc --noEmit`.

### 2.3 Stale PWA Cache After Upgrading Frontend Version
**Symptom:** Browser serves older UI text/assets after deployment.
**Fix:**
1. Perform a hard reload (`Ctrl + Shift + R`) or unregister the Service Worker in Chrome DevTools → **Application** → **Service Workers** → **Unregister**.
2. ClinicFlow intentionally configures `Cache-Control: no-store` on API responses and never caches PHI offline, so clinical data never goes stale across refreshes.

---

## 3. Waiting Room TV, WebSocket & Audio Issues

### 3.1 TV Shows `Reconnecting...` or `Disconnected`
**Causes & Resolution:**
1. Verify Nginx WebSocket proxy headers (`Upgrade $http_upgrade`, `Connection "upgrade"`) are enabled (`nginx/nginx.prod.conf`).
2. Verify `/api/v1/ws/clinic/{clinic_id}` is reachable and the TV browser session cookie (`TV_DISPLAY` role) has not expired or been signed out.
3. Click **`Sign In`** again if the refresh token expired (>7 days without refresh).

### 3.2 TV Updates Visually, But Plays No Chime or Voice Announcement
**Cause:** Chromium/Chrome Autoplay Policy blocks `AudioContext` and `window.speechSynthesis` until a human clicks or taps inside the browser tab after page load.
**Fix:**
1. On the TV kiosk browser, click the **`Voice ON`** / Sound icon in the TV top bar once.
2. Confirm speakers are unmuted and system volume is up.
3. For Hindi (`hi-IN`) or Odia (`or-IN`) spoken output, ensure the host OS has local or browser TTS voice packs installed; otherwise visual text updates in Hindi/Odia properly while speech falls back to available browser TTS voices.

---

## 4. Appointment Slots & Notifications Issues

### 4.1 "No Slots Available" for Today
**Causes & Resolution:**
1. **Past IST Cutoff / Late-Night `Asia/Kolkata` Check:** Slots before the current IST time are automatically excluded. If checking late at night (e.g., after 20:00 IST), all today slots will have passed — select **`Tomorrow`**.
2. **Doctor Weekly Schedule or Leave:** Check **`Owner Dashboard`** → **`Clinic Settings`** → **`Doctors, Schedules & Specialties`** to verify the doctor consults on today's weekday (`MON`–`SUN`) and does not have an active **Doctor Leave** entry.
3. **Daily Capacity Cap Reached:** Check daily booking/walk-in caps in **`Queue Policies & Limits`**.

### 4.2 External SMS / WhatsApp / Email Notifications Show `UNAVAILABLE`
**Cause:** ClinicFlow ships without live third-party messaging credentials configured by default.
**Resolution:**
- In-app notifications and audit logs continue functioning normally without affecting appointments or queues.
- When ready to enable external SMS/WhatsApp/Email dispatch, configure clinic provider API secrets in the production `.env` and Notification Preferences, then verify delivery in staging first.

---

## Related Documentation
- [Installation & Operations Guide](INSTALLATION_AND_OPERATIONS.md)
- [Known Limitations](KNOWN_LIMITATIONS.md)
- [Backup & Recovery Guide](BACKUP_AND_RECOVERY.md)
