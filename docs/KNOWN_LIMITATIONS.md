# ClinicFlow — Known Limitations & Pre-Production Caveats

**Product Version:** 1.0.0-rc1 (`0.18.0` Delivery Package)  
**Last Updated:** 2026-12-03

This document transparently lists verified technical, operational, and environment limitations observed in the current ClinicFlow handover package so clinic leadership and DevOps teams can plan pilot mitigation cleanly.

---

## 1. Concurrency & Scaling Constraints

1. **In-Memory Single-Process WebSocket Hub (`ws_manager`):**
   - `backend/app/websocket/manager.py` keeps active WebSocket connections in process memory (`asyncio` per ASGI worker).
   - **Operational Impact:** Running multiple Uvicorn/Gunicorn workers (`--workers N > 1`) behind Nginx without an external Pub/Sub backplane (such as Redis Pub/Sub) means broadcasts triggered in Worker A will not fan out to WebSockets connected to Worker B.
   - **Current Production Topology Mitigation:** `backend/Dockerfile` intentionally runs **1 Uvicorn worker** (`--workers 1`) paired with synchronous connection pooling (`DB_POOL_SIZE=10`) and PostgreSQL `SELECT ... FOR UPDATE`, or requires adding Redis Pub/Sub before multi-worker horizontal scaling.

2. **PostgreSQL Production Write Burst Benchmark Not Yet Executed:**
   - In local benchmark runs (`docs/PERFORMANCE_REPORT.md`), WebSocket fan-out achieved `100% <= 2s` (`p95 = 368.91 ms`), and non-burst HTTP waves achieved `100% <= 2s`. However, Wave 2 (80 simultaneous booking writes on local single-writer SQLite WAL) hit `62.5% <= 2s` (`overall HTTP = 91.18% <= 2s`, `p95 = 2436.07 ms`).
   - **Pre-Production Requirement:** Execute the benchmark against a staging **PostgreSQL 15+** instance prior to clinic pilot sign-off to verify `>= 95% <= 2s` end-to-end SLA under concurrent write load.

---

## 2. Deployment & Infrastructure Environment Gaps

3. **Docker Build & Multi-Container Runtime Not Executed Locally:**
   - Docker CLI was not installed on the handover development workstation (`Get-Command docker` unavailable).
   - `backend/Dockerfile`, `frontend/Dockerfile`, `nginx/nginx.prod.conf`, `docker-compose.yml`, `docker-compose.staging.yml`, and `docker-compose.prod.yml` were authored and reviewed statically, while actual runtime verification ran natively via Uvicorn, Vite/TypeScript (`tsc && vite build`), Vitest, and Pytest.
   - **Pre-Production Requirement:** Build and smoke-test the full Docker Compose stack in a Docker-enabled staging host before production approval.

4. **External Notification Channels Unconfigured (`UNAVAILABLE` State):**
   - External SMS, WhatsApp, and SMTP/Email gateway credentials are not provisioned by default. Notification records log cleanly and in-app alerts work normally, while external dispatch gracefully reports `UNAVAILABLE` until clinic-owned provider keys are configured.

5. **Optional External Error Monitoring (`SENTRY_DSN`):**
   - Structured JSON logging and `X-Request-ID` tracing are active locally (`init_error_monitoring()` logs `"local_logs_only"` when `SENTRY_DSN` is empty). External APM/error alerting requires setting `SENTRY_DSN` (or log forwarder) during clinic infrastructure setup.

---

## 3. Application & UX Limitations

6. **Patient Portal Hero Auth Button Static English Copy:**
   - In `frontend/src/patient/DoctorDirectory.tsx` line 440, the hero auth action button label `"Patient Register / Sign In"` renders in English even when Hindi or Odia is selected (while form labels, tabs, directory content, and confirmation messages are localized across EN/HI/OR).

7. **Browser-Dependent Odia Speech Synthesis (`speechSynthesis`):**
   - Visual Odia (`ଓଡ଼ିଆ`) text renders reliably across devices via bundled **Noto Sans Odia** fonts. Spoken Waiting Room announcements (`or-IN`) rely on the client operating system/browser having an Odia Web Speech TTS voice installed; terminals without `or-IN` system voices fall back silently or use default browser voices while still playing the Web Audio chime and displaying the banner text.

8. **Browser Audio Autoplay Policy on Waiting Room TV:**
   - Chromium/Edge prevents Web Audio chime synthesis until a staff member clicks inside the TV page (e.g., tapping the sound button once after login). See [Waiting Room TV Setup](WAITING_ROOM_TV_SETUP.md).

9. **No Arbitrary Diagnostic File / DICOM / PDF Attachment Uploads:**
   - Prescriptions are structured digital records with verification QR codes and printable views, and consultations support vitals, diagnoses, structured regimens, and addenda. Upload/storage of external scanned lab PDFs or radiology DICOM images is out of scope for v1.0.0-rc1.

10. **Single Frontend JS Bundle Chunk Advisory (>500 kB):**
    - `vite build` produces a single optimized JS bundle exceeding Vite's default 500 kB chunk-size warning threshold (non-blocking). Dynamic code-splitting (`React.lazy`) by portal view can reduce initial download size in future releases.

11. **Legacy Diagnostic Router Mounted (`rbac_demo`):**
    - `backend/app/api/v1/router.py` mounts `rbac_demo.router` under authenticated RBAC checks. While protected by role dependencies, it can be removed before final clinical production hardening if not needed by QA.

---

## Related Documentation
- [Troubleshooting Guide](TROUBLESHOOTING.md)
- [Performance Report](PERFORMANCE_REPORT.md)
- [Release Notes & Readiness Checklist](RELEASE_NOTES.md)
