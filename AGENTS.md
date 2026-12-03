# AGENTS.md — Permanent Engineering & Operational Rules for ClinicFlow

**Project:** ClinicFlow — Multi-Specialty Clinic Management & Real-Time Queue System  
**Audience:** All AI Agents, Autonomous Systems, and Software Engineers working on this codebase  
**Authority:** Absolute project directives. Do not delete, override, or relax any rule without explicit written user approval.

---

## 1. Core Engineering Directives

1. **Always Read `docs/SRS.md` Before Implementation:**  
   Before creating or modifying any feature, module, API, or database entity, read the relevant sections of `docs/SRS.md` completely. Implementations must strictly align with documented functional and non-functional requirements.

2. **Follow the Approved Architecture:**  
   Adhere strictly to the modular monolith architecture documented in `docs/ARCHITECTURE.md`. Domain modules (`auth`, `clinics`, `doctors`, `patients`, `appointments`, `queues`, `consultations`, `prescriptions`, `audit`) must maintain strict boundaries and interact via clean service interfaces, not ad-hoc cross-boundary queries.

3. **Keep Frontend and Backend Separated:**  
   The backend (Python FastAPI) and frontend (React + TypeScript) are completely decoupled codebases. The frontend communicates with the backend exclusively via documented REST APIs (`/api/v1/*`) and WebSocket channels (`/api/v1/ws/*`). Never mix server rendering logic into client bundles or vice versa.

4. **Follow PEP 8 and Python Typing:**  
   All Python backend code must follow PEP 8 standards. Strict type hinting (`typing`, `pydantic` v2, SQLAlchemy 2 `Mapped[...]`) is mandatory for all functions, methods, parameters, and return types. No untyped dictionaries as domain models.

5. **Follow TypeScript Strict Mode:**  
   The React frontend must enforce `"strict": true` in `tsconfig.json`. The use of `any` is strictly prohibited. All API responses, state variables, component props, and event handlers must be explicitly typed with TypeScript interfaces or types.

6. **Use Reusable React Components:**  
   Build modular, reusable UI components using Tailwind CSS following a coherent design system (`components/ui/`, `components/layout/`, `components/common/`). Avoid duplicating UI markup across pages.

7. **Keep Business Logic Out of UI Components:**  
   React components must focus exclusively on presentation and user interaction. Business logic, state transitions, API calls, and calculations must reside in custom hooks, dedicated service files (`services/`), or state managers, never inside JSX rendering trees.

8. **Validate All Backend Inputs:**  
   Every payload, query parameter, header, and route parameter entering the FastAPI backend must be validated using Pydantic v2 schemas. Never trust incoming client data. Sanitize inputs to prevent SQL Injection, Cross-Site Scripting (XSS), and Command Injection.

9. **Enforce Server-Side Role Permissions:**  
   UI hiding of buttons or links is purely cosmetic and never a security control. Every single backend endpoint must enforce server-side Role-Based Access Control (`RBAC`) and Resource-Based Access Control (`ABAC`) via FastAPI dependency injection.

10. **Use SQL Transactions for Critical Operations:**  
    All multi-step operations—including patient registration, appointment booking, queue token allocation, consultation finalization, and prescription issuance—must execute inside atomic database transactions (`async with db.begin():`). If any step fails, roll back completely.

11. **Never Expose Medical Data Through Public APIs:**  
    Clinical consultation notes, diagnoses, symptoms, and medical histories are strictly classified as Protected Health Information (PHI). They must never be accessible via unauthenticated or public endpoints. Public endpoints (such as TV waiting display or patient live token status) must display only masked patient initials (e.g., `S*** P***`) and token numbers.

12. **Keep Patient, Doctor, and Clinic Records Correctly Related:**  
    All domain records must be explicitly scoped by foreign keys (`clinic_id`, `doctor_id`, `patient_id`). Enforce relational integrity using foreign key constraints with appropriate `ON DELETE RESTRICT` rules to prevent orphaned medical records.

13. **Keep Separate Doctor-Specific Queues:**  
    Each doctor operates an independent daily queue partition (`queue_days` linked to `doctor_id` and `queue_date`). A doctor's queue transitions must never block, interfere with, or re-order another doctor's queue.

14. **Never Generate Duplicate Active Tokens:**  
    A doctor's daily queue must never issue duplicate token numbers. Sequential token numbers must be strictly unique and contiguous per doctor per day, guaranteed through database row-level locking (`SELECT ... FOR UPDATE`) and database-level unique constraints.

15. **Record Important Changes in Audit Logs:**  
    Every access to Protected Health Information (PHI) and every state-changing operation (patient registration, queue status advance, consultation lock, prescription generation, user role modification) must write an immutable entry to `audit_logs` capturing `user_id`, `client_ip`, `action`, `resource_type`, `resource_id`, and `timestamp`.

16. **Do Not Cache Medical Records Offline:**  
    Clinical notes, diagnoses, prescription details, and patient medical histories must never be written to `localStorage`, `sessionStorage`, `IndexedDB`, or service worker caches on client devices. Prevent browser caching of PHI using `Cache-Control: no-store, no-cache, must-revalidate, private` headers.

17. **Support English, Hindi, and Odia Correctly:**  
    All user interfaces, public screens, and automated voice announcements must support **English**, **Hindi (हिन्दी)**, and **Odia (ଓଡ଼ିଆ)**. Use UTF-8 encoding universally. Ensure proper rendering of Odia conjunct scripts without glyph corruption by bundling standard webfonts (e.g., Noto Sans Odia).

18. **Use `Asia/Kolkata` for Clinic-Local Display:**  
    All timestamps must be stored internally in the database as UTC (`TIMESTAMPTZ`). All user-facing representations, queue dates, appointment schedules, and TV display clocks must convert and display in the clinic's local timezone: `Asia/Kolkata` (IST, UTC+05:30).

19. **Write Unit, Integration, and End-to-End Tests:**  
    Every module must include automated verification:
    - Backend: Pytest unit tests for domain logic, integration tests for APIs, and concurrency tests for queue counters.
    - Frontend: Component and Playwright end-to-end tests for critical user workflows.
    - Code must pass 100% of tests before any phase is marked complete.

20. **Update Documentation After Each Feature:**  
    Whenever a model, endpoint, workflow, or configuration is added or changed, immediately update the relevant documentation in `docs/` (`API_DOCUMENTATION.md`, `DATABASE_DESIGN.md`, `ARCHITECTURE.md`, `SECURITY.md`, `TESTING.md`, `CHANGELOG.md`). Never allow code and documentation to drift.

21. **Never Leave Fake or Non-Functional Buttons:**  
    Every button, toggle, dropdown, modal trigger, or form input visible on any screen must be connected to its actual operational backend handler or workflow. Do not place dummy buttons, hardcoded placeholder actions, or dead UI elements. If a feature is scheduled for a future phase, do not render its UI controls until that phase is implemented.

22. **Never Deploy Without Human Approval:**  
    Do not initiate automatic deployments to staging or production environments. Every deployment, schema migration on persistent databases, or destructive operation requires explicit human review and authorization.

23. **Never Use Actual Patient Information in Development or Test Environments:**  
    Never use real-world patient records, real names, real contact numbers, or actual clinical histories in development, staging, or testing environments. All test fixtures and seeds must use realistic synthetic data generated by test factories.

---

## 2. Special Rules by Domain

### 2.1 Special Rules for Authentication & Sessions
- **Zero LocalStorage Rule:** Auth tokens (access and refresh tokens) must **NEVER** be stored in browser `localStorage`, `sessionStorage`, or JavaScript global variables.
- **Secure Cookies:** Tokens must be transmitted exclusively via cookies marked with `HttpOnly`, `SameSite=Strict`, and `Secure` (with `Secure` dynamically toggled off only in local `development` mode over plain HTTP).
- **Token Lifecycles:** Access tokens must be short-lived (15 minutes maximum). Refresh tokens must rotate on each use and expire within 7 days.
- **Password Storage:** Passwords must be hashed using **Argon2id** (minimum parameters: time cost 3, memory cost 64 MB, parallelism 4) or **Bcrypt** (cost 12+). Plaintext passwords must never appear in logs, error messages, or memory dumps.
- **Brute-Force Defense:** Login endpoints must enforce sliding-window rate limiting (maximum 5 failed attempts per 15-minute window per IP/account).

### 2.2 Special Rules for Database Migrations
- **Alembic Exclusively:** All schema modifications must be executed through versioned Alembic migration scripts. Never execute manual or unversioned DDL directly against the database.
- **Reversible Migrations:** Every migration must implement both `upgrade()` and `downgrade()` functions. Test both directions during verification.
- **Zero Destructive Alterations Without Consent:** Never drop tables, drop columns, or truncate data without explaining the impact, receiving explicit human approval, and providing a data preservation backup plan.
- **Index Preservation:** Foreign key columns, composite lookup keys (`clinic_id`, `doctor_id`, `queue_date`), and search fields (`uhid`, `phone`) must always have explicit indexes defined in the migration.

### 2.3 Special Rules for Medical Records (EMR & PHI)
- **Role Isolation (Receptionist Block):** Front-desk receptionists are strictly prohibited from reading consultation notes, symptoms, diagnostic codes, or prescription details. Backend endpoints must reject receptionist requests for clinical data with `403 Forbidden`.
- **Immutability of Finalized Notes:** Once a doctor finalizes a consultation (`is_finalized = true`), the consultation notes and diagnoses become permanently read-only. No `PUT` or `PATCH` endpoint may modify a finalized consultation. Any medical correction must be appended as a timestamped addendum.
- **Prescription Tamper-Evidence:** Prescriptions must generate a deterministic checksum / digital signature and an authenticity verification QR code linking to a signed, read-only validation endpoint.

### 2.4 Special Rules for Token Allocation & Queue Management
- **Row-Level Counter Locks:** Token allocation must use PostgreSQL row-level locks:
  ```sql
  SELECT last_assigned_token 
  FROM queue_days 
  WHERE doctor_id = :doctor_id AND queue_date = :today 
  FOR UPDATE;
  ```
- **Monotonic & Contiguous:** Tokens must increment monotonically (1, 2, 3...) per doctor daily partition. No gaps caused by uncommitted reads.
- **Strict FSM Transitions:** Token status transitions must follow the valid lifecycle:
  `WAITING` -> `CALLED` -> `IN_CONSULTATION` -> `COMPLETED` (with permitted branches to `ON_HOLD`, `NO_SHOW`, or `CANCELLED`). An illegal transition (e.g. `COMPLETED` -> `IN_CONSULTATION`) must raise an explicit HTTP 409 Conflict.
- **Priority Rule:** Priority bumping for emergencies and senior citizens alters queue display order (`ORDER BY is_priority DESC, token_number ASC`) without re-numbering previously printed physical tokens.

### 2.5 Special Rules for WebSocket Events
- **Authoritative Snapshot on Connect:** When a client (TV display, doctor desk, or patient tracker) connects or reconnects to a WebSocket channel, the server must first transmit an authoritative full snapshot of the queue state before streaming incremental diffs.
- **Typed Message Contract:** Every WebSocket message must follow a strict JSON schema:
  `{"event": "EVENT_NAME", "clinic_id": "...", "timestamp": "ISO-8601", "data": { ... }}`.
- **Heartbeat Protocol:** Clients must respond with `{"type": "PONG"}` to server `{"type": "PING"}` frames every 30 seconds. Drop dead sockets and clean up memory structures immediately.
- **Public TV Masking:** WebSocket payloads broadcast to public channels (`tv_display`, `patient_tracker`) must never include full patient names, contact numbers, or diagnoses.

### 2.6 Special Rules for Security Testing
- **Automated Privilege Escalation Tests:** Test suites must actively attempt unauthorized role access (e.g. Receptionist attempting to call doctor consultation endpoint, Patient attempting to view another patient's prescription) and assert `403 Forbidden` or `401 Unauthorized`.
- **Concurrency Stress Verification:** The test suite must include multi-threaded concurrency tests (`tests/concurrency/test_queue_race_conditions.py`) that simulate simultaneous token requests and assert zero duplicates.
- **Zero Secrets in Code:** Never hardcode secrets, private keys, database passwords, or JWT secrets in code or repository files. Use `.env` with environment variable overrides.

### 2.7 Special Rules for Production Deployment
- **Human Gatekeeper:** No automated tool or agent may initiate production deployments without explicit user command and review.
- **Non-Root Execution:** All Docker containers must run under an unprivileged system user (`clinicflow`).
- **Health Probes:** Deployment topologies must include functional health checks (`/api/v1/health`) probing database connectivity before accepting incoming traffic.
- **Reverse Proxy Header Forwarding:** Production reverse proxies (Nginx) must properly forward `X-Forwarded-For`, `X-Forwarded-Proto`, and handle `Upgrade` / `Connection` headers for WebSockets.

---

## 3. Enforcement & Verification

Any pull request, commit, or code modification generated by an agent must be verified against this checklist before presenting work as complete:
- [ ] Has `docs/SRS.md` been consulted for this feature?
- [ ] Is frontend and backend code strictly decoupled?
- [ ] Are all backend inputs validated via Pydantic v2 schemas?
- [ ] Is server-side RBAC/ABAC enforced on all new endpoints?
- [ ] Are tokens stored in HttpOnly cookies with zero `localStorage` usage?
- [ ] Are database operations wrapped in atomic transactions with Alembic migrations?
- [ ] Is Protected Health Information (PHI) masked and shielded from unauthorized roles?
- [ ] Are tokens guaranteed unique without duplicate race conditions?
- [ ] Are all state changes recorded in `audit_logs`?
- [ ] Do all visible buttons execute actual working functionality?
- [ ] Are all tests passing with 100% success rate using synthetic data?
- [ ] Are English, Hindi, and Odia strings and fonts correctly configured?
- [ ] Has documentation in `docs/` and `CHANGELOG.md` been updated?

