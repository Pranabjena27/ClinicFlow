# ClinicFlow Performance & Load Acceptance Report

**Test Date:** 2026-12-02 (IST `Asia/Kolkata`)  
**Scope:** Pre-deployment concurrency, throughput, and WebSocket fan-out benchmark (`scratch/perf_benchmark.py` -> `scratch/perf_results.json`) against a live single-worker `uvicorn` FastAPI server backed by SQLite WAL mode.

---

## 1. Benchmark Topology & Workload

The synthetic clinic dataset seeded and exercised the full initial acceptance profile:
- **Concurrent Doctors:** `10` active doctors with independent daily queues (`TokenSequence` partitions)
- **Concurrent Receptionists:** `4` front-desk accounts
- **Waiting Room TV Displays:** `6` concurrent authenticated WebSocket clients (`/api/v1/ws/queue?channel=tv`)
- **Simultaneous Active Authenticated Sessions:** `200` (`1` Owner, `4` Receptionists, `6` TV Displays, `10` Doctors, `179` Patients)
- **Daily Patient Volume Simulated:** `130` clinic patients (`80` concurrent online appointment bookings + `50` concurrent walk-in registrations/token allocations, exceeding the `>100` patients/day target)

### Benchmark Waves Executed
1. **Wave 1 (200 Concurrent Reads):** 200 simultaneous `GET` requests across `/api/v1/owner/reports`, `/api/v1/appointments/summary`, `/api/v1/tv-displays/live`, `/api/v1/queues/doctor/{id}`, and `/api/v1/queues/my-status`.
2. **Wave 2 (80 Concurrent Online Bookings):** 80 simultaneous `POST /api/v1/appointments` booking requests distributed across 10 doctors.
3. **Wave 3 (50 Concurrent Walk-In Token Allocations):** 50 simultaneous `POST /api/v1/queues/token/walk-in` requests dispatched across 4 receptionists and 10 doctors.
4. **Wave 4 (10 Doctors Call Next + Live WebSocket Fan-Out):** 10 doctors simultaneously calling next patient (`POST /api/v1/queues/doctor/{id}/call-next`) while 6 TV WebSocket clients measure end-to-end `TOKEN_CALLED` delivery latency (`60` expected broadcast frames).

---

## 2. Measured Latency & Reliability Results

All numbers below are exact measurements recorded from `perf_results.json`:

| Workload / Metric | Requests / Frames | Failed | Within 2s | `<= 2s` Rate | Avg (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Wave 1: 200 Active Sessions Reads** | 200 | 0 | 200 | **100.00%** | 1181.09 | 1151.60 | 1893.69 | 1966.70 | 1982.28 |
| **Wave 2: 80 Concurrent Bookings** | 80 | 0 | 50 | **62.50%** | 1731.60 | 1727.16 | 2814.18 | 3017.57 | 3131.02 |
| **Wave 3: 50 Concurrent Walk-In Tokens** | 50 | 0 | 50 | **100.00%** | 874.17 | 781.77 | 1426.63 | 1481.40 | 1481.40 |
| **Wave 4: 10 Doctors Call Next** | 10 | 0 | 10 | **100.00%** | 260.77 | 235.99 | 382.93 | 382.93 | 382.93 |
| **Overall Combined HTTP (Waves 1–4)** | **340** | **0** | **310** | **91.18%** | **1238.42** | **1165.39** | **2436.07** | **2874.24** | **3131.02** |
| **WebSocket TV Fan-Out (`TOKEN_CALLED`)** | **60 / 60** | **0** | **60** | **100.00%** | **211.31** | **199.29** | **368.91** | **369.11** | **369.14** |

- **Duplicate Active Tokens Generated:** `0` (`duplicate_tokens_count: 0`)
- **HTTP Request Failures:** `0` (`failed_requests: 0` across all 340 requests)
- **WebSocket Dropped Frames:** `0` (`60 / 60` expected frames received across 6 concurrent displays)

---

## 3. Target Acceptance Assessment

| Acceptance Target | Measured Result | Verdict |
| :--- | :--- | :--- |
| **> 100 patients/day** | `130` patients processed (`80` booked + `50` walk-in) | **ACHIEVED** |
| **>= 10 doctors concurrently + multiple receptionists & TVs** | `10` doctors, `4` receptionists, `6` TV WS displays | **ACHIEVED** |
| **200 simultaneous active sessions** | `200` concurrent authenticated sessions, `0` errors | **ACHIEVED** |
| **Queue updates reach connected WS clients <= 2s** | **100.0% <= 2s** (`p95 = 368.91 ms`, `max = 369.14 ms`) | **ACHIEVED** |
| **95% of normal API requests <= 2s** | Reads (`100%`), Walk-Ins (`100%`), Call-Next (`100%`) met `<= 2s`; **Overall HTTP measured `91.18% <= 2s` (`p95 = 2436.07 ms`)** due to Wave 2 simultaneous 80-write SQLite lock serialization | **PARTIAL / NOT MET UNDER 80-WRITE SQLITE BURST** |

---

## 4. Root-Cause Analysis, Fixes Applied & Staging Recommendations

1. **Concurrency Defect Fixed (`appointment_service.py`):** Initial Wave 2 load testing uncovered an `IntegrityError` race (`Slot reservation conflict` on concurrent distinct slots) because `book_appointment` updated `TokenSequence` on SQLite (which ignores `FOR UPDATE`) without synchronizing on `queue_service._sqlite_lock`. Adding `_sqlite_lock` around the SQLite critical section eliminated all `409` false conflicts (`failed_requests` dropped to `0`, `duplicate_tokens_count = 0`).
2. **Transaction & Startup Tuning Applied (`main.py`, `session.py`, `notification_service.py`):** Enabled SQLite WAL mode + `busy_timeout=15000` + `pool_size=30/max_overflow=30`, warmed up ORM mappers and DB connection pool during FastAPI lifespan startup, and consolidated `book_appointment` audit + notification writes into one atomic database commit instead of three separate commits.
3. **Why Wave 2 Exceeded 2s in Local Testing & Production Mitigation:** SQLite supports only a single active writer across the entire database, so 80 simultaneous `POST /api/v1/appointments` requests arriving in the exact same millisecond serialized onto one SQLite write lock (`~3131 ms` tail). Production deployment on **PostgreSQL** (`SELECT ... FOR UPDATE` row-level locking per doctor queue rather than global DB locking) across **multi-worker ASGI (`uvicorn --workers 4` / `gunicorn`)** removes cross-doctor write contention. That PostgreSQL staging topology has not yet been benchmarked in this workspace and must be measured in staging before signing off on the `95% <= 2s` SLA under extreme simultaneous write spikes.
