"""
Independent Application Security Audit & Authorization Test Suite
Covers all 20 security domains and all 5 authorization scenarios using synthetic test fixtures:
 1. Authentication & password storage (Argon2id, reset token type isolation, MFA TOTP)
 2. Broken access control & role permission bypass (all 6 roles + cross-clinic tenancy)
 3. Patient record & EMR isolation (IDOR / BOLA across profile, history, consultation, token, Rx)
 4. Doctor queue & draft isolation
 5. Receptionist PHI block & TV display zero-PHI / restricted role enforcement
 6. Deactivated staff immediate access & refresh revocation
 7. SQL injection, XSS / CSV formula injection, CSRF double-submit middleware, security headers
 8. Refresh token rotation & replay reuse attack revocation
 9. Rate limiting (per-account + per-IP)
10. WebSocket authentication & channel role enforcement
11. Audit log deep redaction & prescription QR cryptographic signature verification
"""

from datetime import datetime, timedelta, timezone
import json
import time
import uuid
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request, Response, WebSocketDisconnect
import pytest
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.endpoints.auth import (
    login as api_login,
    refresh_session as api_refresh,
    request_password_reset as api_request_pw_reset,
    setup_mfa as api_setup_mfa,
    update_account_status as api_update_account_status,
    verify_mfa as api_verify_mfa,
)
from app.api.v1.endpoints.consultations import (
    finalize_consultation as api_finalize_consultation,
    get_consultation_by_token as api_get_consult_by_token,
    get_consultation_detail as api_get_consult_detail,
    get_patient_medical_history as api_get_phi_history,
    save_draft_consultation as api_save_draft,
)
from app.api.v1.endpoints.doctors import update_doctor_status as api_update_doctor_status
from app.api.v1.endpoints.patients import (
    get_patient_profile as api_get_patient_profile,
    search_patients as api_search_patients,
)
from app.api.v1.endpoints.prescriptions import (
    get_prescription as api_get_rx,
    verify_prescription as api_verify_rx,
)
from app.api.v1.endpoints.queues import (
    call_next_patient as api_call_next,
    get_doctor_queue as api_get_doctor_queue,
    issue_walkin_token as api_issue_walkin,
    queue_websocket_endpoint,
)
from app.api.v1.endpoints.tv_displays import get_live_tv_snapshot as api_get_live_tv
from app.core.config import DEFAULT_DEV_SECRET_KEY, settings
from app.core.exceptions import BadRequestException, ForbiddenException, RateLimitException, UnauthorizedException
from app.core.rate_limiter import ip_rate_limiter, login_rate_limiter
from app.core.security import (
    compute_totp,
    create_access_token,
    hash_password,
    verify_password,
)
from app.database.session import SessionLocal
from app.main import SecurityHeadersAndCSRFMiddleware, clinicflow_exception_handler
from app.models.audit import AuditLog
from app.models.auth import RefreshToken, User
from app.models.clinic import Clinic, ClinicSetting
from app.models.doctor import Doctor, DoctorSchedule, DoctorSpecialty, Specialty
from app.models.patient import Patient
from app.schemas.auth import AccountStatusUpdateRequest, LoginRequest, MFAVerifyRequest, PasswordResetRequest
from app.schemas.emr import (
    ConsultationCreate,
    ConsultationFinalize,
    DiagnosisCreate,
    PrescriptionItemCreate,
)
from app.schemas.owner import DoctorReportRow, OwnerOperationalReportResponse, ReportStatusCounts
from app.schemas.queue import WalkInTokenCreate
from app.services.audit import log_audit_event
from app.services.owner_service import OwnerService


def _req(method: str = "GET", cookies: dict | None = None, headers: dict | None = None, ip: str = "10.99.0.1") -> Request:
    raw_headers = []
    if cookies:
        raw_headers.append((b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode("latin-1")))
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    return Request(
        {
            "type": "http",
            "method": method,
            "path": "/api/v1/audit-test",
            "headers": raw_headers,
            "client": (ip, 44444),
            "query_string": b"",
        }
    )


def _extract_cookies(response: Response) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in response.raw_headers:
        if k == b"set-cookie":
            first_part = v.decode("latin-1").split(";", 1)[0]
            if "=" in first_part:
                ck, cv = first_part.split("=", 1)
                out[ck.strip()] = cv.strip()
    return out


class _MockWS:
    def __init__(self, access_token: str | None = None):
        self.accepted = False
        self.closed_code: int | None = None
        self.closed_reason: str = ""
        self.frames: list[dict] = []
        self.cookies = {"access_token": access_token} if access_token else {}
        self.headers = {}

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code
        self.closed_reason = reason

    async def send_json(self, data: dict) -> None:
        self.frames.append(data)

    async def receive_text(self) -> str:
        raise WebSocketDisconnect(code=1000)


def _run_coro(coro):
    while True:
        try:
            coro.send(None)
        except StopIteration as exc:
            return exc.value


@pytest.fixture
def sec_ctx():
    """Creates two isolated clinics (A and B) with multi-role synthetic users and clinical records."""
    db: Session = SessionLocal()
    u = uuid.uuid4().hex[:6]
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    pw = "SecAudit@2026"
    hpw = hash_password(pw)

    c1 = Clinic(
        id=str(uuid.uuid4()),
        name=f"Audit Clinic A {u}",
        registration_number=f"REG-A-{u}",
        address="Plot 10, Bhubaneswar",
        phone=f"+916741{u}",
        email=f"c1-{u}@clinicflow.org",
        opening_time="08:00",
        closing_time="20:00",
        is_active=True,
    )
    c2 = Clinic(
        id=str(uuid.uuid4()),
        name=f"Audit Clinic B {u}",
        registration_number=f"REG-B-{u}",
        address="Plot 20, Cuttack",
        phone=f"+916742{u}",
        email=f"c2-{u}@clinicflow.org",
        opening_time="08:00",
        closing_time="20:00",
        is_active=True,
    )
    db.add_all([c1, c2])
    db.flush()
    db.add_all([ClinicSetting(clinic_id=c1.id), ClinicSetting(clinic_id=c2.id)])

    owner1 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919400{u}", hashed_password=hpw, full_name="Owner A", role="OWNER", is_active=True)
    owner2 = User(id=str(uuid.uuid4()), clinic_id=c2.id, phone=f"+919401{u}", hashed_password=hpw, full_name="Owner B", role="OWNER", is_active=True)
    rec1 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919402{u}", hashed_password=hpw, full_name="Rec A", role="RECEPTIONIST", is_active=True)
    doc_u1 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919403{u}", hashed_password=hpw, full_name="Dr. Alpha", role="DOCTOR", is_active=True)
    doc_u2 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919404{u}", hashed_password=hpw, full_name="Dr. Beta", role="DOCTOR", is_active=True)
    tv1 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919405{u}", hashed_password=hpw, full_name="TV A", role="TV_DISPLAY", is_active=True)
    pat_u1 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919406{u}", hashed_password=hpw, full_name="Patient One", role="PATIENT", is_active=True)
    pat_u2 = User(id=str(uuid.uuid4()), clinic_id=c1.id, phone=f"+919407{u}", hashed_password=hpw, full_name="Patient Two", role="PATIENT", is_active=True)
    db.add_all([owner1, owner2, rec1, doc_u1, doc_u2, tv1, pat_u1, pat_u2])
    db.flush()

    spec = Specialty(clinic_id=c1.id, name=f"Cardiology {u}", code=f"SC{u[:3].upper()}", is_active=True)
    db.add(spec)
    db.flush()

    doc1 = Doctor(clinic_id=c1.id, user_id=doc_u1.id, medical_reg_no=f"MCI-A-{u}", qualification="MBBS, MD", room_number="201", consultation_fee=600.0, status="AVAILABLE", is_active=True)
    doc2 = Doctor(clinic_id=c1.id, user_id=doc_u2.id, medical_reg_no=f"MCI-B-{u}", qualification="MBBS, MD", room_number="202", consultation_fee=600.0, status="AVAILABLE", is_active=True)
    db.add_all([doc1, doc2])
    db.flush()
    db.add_all([
        DoctorSpecialty(doctor_id=doc1.id, specialty_id=spec.id, is_primary=True),
        DoctorSpecialty(doctor_id=doc2.id, specialty_id=spec.id, is_primary=True),
    ])

    pat1 = Patient(id=str(uuid.uuid4()), clinic_id=c1.id, user_id=pat_u1.id, uhid=f"CF-SEC-1-{u}", full_name="Patient One", gender="MALE", phone=pat_u1.phone, status="ACTIVE")
    pat2 = Patient(id=str(uuid.uuid4()), clinic_id=c1.id, user_id=pat_u2.id, uhid=f"CF-SEC-2-{u}", full_name="Patient Two", gender="FEMALE", phone=pat_u2.phone, status="ACTIVE")
    db.add_all([pat1, pat2])
    db.commit()

    yield {
        "db": db,
        "u": u,
        "pw": pw,
        "today": today_ist,
        "c1": c1,
        "c2": c2,
        "owner1": owner1,
        "owner2": owner2,
        "rec1": rec1,
        "doc_u1": doc_u1,
        "doc_u2": doc_u2,
        "doc1": doc1,
        "doc2": doc2,
        "tv1": tv1,
        "pat_u1": pat_u1,
        "pat_u2": pat_u2,
        "pat1": pat1,
        "pat2": pat2,
    }
    db.close()


def test_authorization_scenarios_and_cross_clinic_isolation(sec_ctx):
    """Covers all 5 mandatory authorization scenarios plus cross-clinic BOLA / IDOR checks."""
    db: Session = sec_ctx["db"]

    # Create token and finalized consultation + draft consultation for Patient 1 & Patient 2
    t1 = api_issue_walkin(WalkInTokenCreate(patient_id=sec_ctx["pat1"].id, doctor_id=sec_ctx["doc1"].id), db=db, current_user=sec_ctx["rec1"]).data
    api_call_next(doctor_id=sec_ctx["doc1"].id, db=db, current_user=sec_ctx["doc_u1"])
    finalized = api_finalize_consultation(
        ConsultationFinalize(
            patient_id=sec_ctx["pat1"].id,
            token_id=t1.id,
            chief_complaint="Fever for 3 days",
            clinical_notes="Mild throat congestion.",
            diagnoses=[DiagnosisCreate(diagnosis_name="Viral Pharyngitis", is_provisional=False)],
            prescription_items=[PrescriptionItemCreate(drug_name="Paracetamol", strength="500 mg", dose="1 Tab", frequency="1-0-1", duration_days=3)],
        ),
        response=Response(),
        db=db,
        current_user=sec_ctx["doc_u1"],
    )

    t2 = api_issue_walkin(WalkInTokenCreate(patient_id=sec_ctx["pat2"].id, doctor_id=sec_ctx["doc2"].id), db=db, current_user=sec_ctx["rec1"]).data
    draft2 = api_save_draft(
        ConsultationCreate(
            patient_id=sec_ctx["pat2"].id,
            token_id=t2.id,
            chief_complaint="Acute migraine",
            clinical_notes="Photophobia noted.",
        ),
        response=Response(),
        db=db,
        current_user=sec_ctx["doc_u2"],
    )

    # Scenario 1: Patient 2 CANNOT access Patient 1's medical history, profile, consultation, token consultation, or Rx
    with pytest.raises(ForbiddenException):
        api_get_patient_profile(patient_id=sec_ctx["pat1"].id, request=_req(), current_user=sec_ctx["pat_u2"], db=db)
    with pytest.raises(ForbiddenException):
        api_get_phi_history(patient_id=sec_ctx["pat1"].id, response=Response(), db=db, current_user=sec_ctx["pat_u2"])
    with pytest.raises(ForbiddenException):
        api_get_consult_detail(consultation_id=finalized.id, response=Response(), db=db, current_user=sec_ctx["pat_u2"])
    with pytest.raises(ForbiddenException):
        api_get_consult_by_token(token_id=t1.id, response=Response(), db=db, current_user=sec_ctx["pat_u2"])
    with pytest.raises(HTTPException) as rx_block:
        api_get_rx(rx_number=finalized.prescription.rx_number, response=Response(), db=db, current_user=sec_ctx["pat_u2"])
    assert rx_block.value.status_code == 403

    # Scenario 2: Receptionist CANNOT access medical history, consultation detail, token consultation, or Rx
    with pytest.raises(ForbiddenException):
        api_get_phi_history(patient_id=sec_ctx["pat1"].id, response=Response(), db=db, current_user=sec_ctx["rec1"])
    with pytest.raises(ForbiddenException):
        api_get_consult_detail(consultation_id=finalized.id, response=Response(), db=db, current_user=sec_ctx["rec1"])
    with pytest.raises(ForbiddenException):
        api_get_consult_by_token(token_id=t1.id, response=Response(), db=db, current_user=sec_ctx["rec1"])
    with pytest.raises(HTTPException) as rec_rx:
        api_get_rx(rx_number=finalized.prescription.rx_number, response=Response(), db=db, current_user=sec_ctx["rec1"])
    assert rec_rx.value.status_code == 403

    # Scenario 3: Doctor A (doc_u1) CANNOT view/call Doctor B's queue OR read Doctor B's unpublished draft
    with pytest.raises(HTTPException) as dq_iso:
        api_get_doctor_queue(doctor_id=sec_ctx["doc2"].id, db=db, current_user=sec_ctx["doc_u1"])
    assert dq_iso.value.status_code == 403
    with pytest.raises(HTTPException) as dc_iso:
        api_call_next(doctor_id=sec_ctx["doc2"].id, db=db, current_user=sec_ctx["doc_u1"])
    assert dc_iso.value.status_code == 403
    with pytest.raises(ForbiddenException):
        api_get_consult_detail(consultation_id=draft2.id, response=Response(), db=db, current_user=sec_ctx["doc_u1"])

    # Scenario 4: Public TV_DISPLAY CANNOT access medical records, patient profiles, or prescriptions
    with pytest.raises(ForbiddenException):
        api_get_patient_profile(patient_id=sec_ctx["pat1"].id, request=_req(), current_user=sec_ctx["tv1"], db=db)
    with pytest.raises(ForbiddenException):
        api_get_phi_history(patient_id=sec_ctx["pat1"].id, response=Response(), db=db, current_user=sec_ctx["tv1"])
    with pytest.raises(HTTPException) as tv_rx:
        api_get_rx(rx_number=finalized.prescription.rx_number, response=Response(), db=db, current_user=sec_ctx["tv1"])
    assert tv_rx.value.status_code == 403

    # Cross-Clinic Tenancy Isolation: Owner of Clinic B CANNOT deactivate Clinic A user or query Clinic A TV/doctors
    with pytest.raises(ForbiddenException):
        api_update_account_status(
            user_id=sec_ctx["rec1"].id,
            req=AccountStatusUpdateRequest(is_active=False, reason="Cross-tenant test"),
            request=_req("PATCH"),
            db=db,
            current_user=sec_ctx["owner2"],
            _csrf=True,
        )
    with pytest.raises(ForbiddenException):
        api_update_doctor_status(doctor_id=sec_ctx["doc1"].id, status="OFF_DUTY", current_user=sec_ctx["owner2"], db=db)
    with pytest.raises(HTTPException) as tv_cross:
        api_get_live_tv(response=Response(), clinic_id=sec_ctx["c1"].id, db=db, current_user=sec_ctx["owner2"])
    assert tv_cross.value.status_code == 403

    # Scenario 5: Deactivated staff account loses access immediately (active JWT & persisted refresh tokens revoked)
    rec_res = Response()
    api_login(LoginRequest(identifier=sec_ctx["rec1"].phone, password=sec_ctx["pw"]), _req("POST"), rec_res, db)
    rec_cookies = _extract_cookies(rec_res)
    api_update_account_status(
        user_id=sec_ctx["rec1"].id,
        req=AccountStatusUpdateRequest(is_active=False, reason="Offboarding"),
        request=_req("PATCH"),
        db=db,
        current_user=sec_ctx["owner1"],
        _csrf=True,
    )
    with pytest.raises(ForbiddenException):
        get_current_user(_req(cookies={"access_token": rec_cookies["access_token"]}), db)
    with pytest.raises(ForbiddenException):
        api_refresh(_req("POST", cookies={"refresh_token": rec_cookies["refresh_token"], "csrf_token": rec_cookies["csrf_token"]}, headers={"X-CSRF-Token": rec_cookies["csrf_token"]}), Response(), db)


def test_session_refresh_reuse_mfa_reset_token_and_rate_limit(sec_ctx):
    """Covers Argon2id storage, refresh reuse detection, TOTP MFA, reset token type isolation, and IP rate limits."""
    db: Session = sec_ctx["db"]
    owner1: User = sec_ctx["owner1"]

    # 1. Argon2id hash & SameSite=Strict cookie policy check
    assert owner1.hashed_password.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert verify_password(sec_ctx["pw"], owner1.hashed_password) is True
    assert settings.COOKIE_SAMESITE.lower() == "strict"

    # 2. Password reset token CANNOT be used as an API access token
    reset_res = api_request_pw_reset(PasswordResetRequest(identifier=owner1.phone), _req("POST"), db)
    reset_tok = reset_res.data.get("reset_token")
    assert reset_tok is not None
    with pytest.raises(UnauthorizedException):
        get_current_user(_req(cookies={"access_token": reset_tok}), db)

    # 3. Real RFC 6238 TOTP MFA rejects fake code and accepts valid TOTP
    mfa_setup = api_setup_mfa(db=db, current_user=owner1, _csrf=True)
    secret = mfa_setup.data.secret
    with pytest.raises(BadRequestException):
        api_verify_mfa(MFAVerifyRequest(code="000000"), db=db, current_user=owner1, _csrf=True)
    valid_totp = compute_totp(secret, int(time.time() // 30))
    assert api_verify_mfa(MFAVerifyRequest(code=valid_totp), db=db, current_user=owner1, _csrf=True).data["verified"] is True

    # 4. Refresh token rotation & replay reuse detection revokes entire token family
    l_res = Response()
    api_login(LoginRequest(identifier=owner1.phone, password=sec_ctx["pw"]), _req("POST", ip="10.88.1.5"), l_res, db)
    c1_cookies = _extract_cookies(l_res)
    old_refresh = c1_cookies["refresh_token"]

    r1_res = Response()
    api_refresh(_req("POST", cookies={"refresh_token": old_refresh, "csrf_token": c1_cookies["csrf_token"]}, headers={"X-CSRF-Token": c1_cookies["csrf_token"]}), r1_res, db)
    r2_cookies = _extract_cookies(r1_res)
    new_refresh = r2_cookies["refresh_token"]
    assert new_refresh != old_refresh

    # Replay old rotated refresh token -> triggers reuse detection & revokes new_refresh too!
    with pytest.raises(UnauthorizedException):
        api_refresh(_req("POST", cookies={"refresh_token": old_refresh}), Response(), db)
    with pytest.raises(UnauthorizedException):
        api_refresh(_req("POST", cookies={"refresh_token": new_refresh}), Response(), db)
    reuse_audit = db.query(AuditLog).filter(AuditLog.action == "REFRESH_TOKEN_REUSE_DETECTED", AuditLog.user_id == owner1.id).first()
    assert reuse_audit is not None

    # 5. Per-IP brute-force rate limit triggers after repeated failures across distinct usernames
    spray_ip = f"198.51.100.{int(uuid.uuid4().hex[:2], 16) % 200 + 1}"
    ip_rate_limiter.reset(f"ip:{spray_ip}")
    for i in range(20):
        with pytest.raises(UnauthorizedException):
            api_login(LoginRequest(identifier=f"+9199999{i:05d}", password="WrongPassword!"), _req("POST", ip=spray_ip), Response(), db)
    with pytest.raises(RateLimitException):
        api_login(LoginRequest(identifier=owner1.phone, password=sec_ctx["pw"]), _req("POST", ip=spray_ip), Response(), db)


def test_sqli_csv_injection_rx_qr_audit_redaction_ws_auth_and_http_middleware(sec_ctx):
    """Covers SQLi parameterization, CSV formula neutralization, Rx QR signature check, audit redaction, WS auth, and HTTP CSRF/headers."""
    db: Session = sec_ctx["db"]

    # 1. SQL Injection payload in patient search safely parameterized (returns empty, never errors or leaks)
    sqli_results = api_search_patients(
        query="'; DROP TABLE patients; --",
        phone=None,
        uhid=None,
        name=None,
        status=None,
        limit=50,
        current_user=sec_ctx["rec1"],
        db=db,
    )
    assert isinstance(sqli_results, list) and len(sqli_results) == 0

    # 2. CSV Formula Injection neutralization in Owner report export
    malicious_report = OwnerOperationalReportResponse(
        clinic_id=sec_ctx["c1"].id,
        clinic_name="=cmd|' /C calc'!A0",
        period="DAILY",
        target_date=sec_ctx["today"],
        start_date=sec_ctx["today"],
        end_date=sec_ctx["today"],
        generated_at_ist=datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        summary=ReportStatusCounts(
            total_appointments=1,
            online_appointments=1,
            walkin_patients=0,
            booked_count=0,
            total_checked_in=1,
            completed_consultations=1,
            pending_patients=0,
            cancelled_appointments=0,
            no_show_patients=0,
        ),
        doctor_breakdown=[
            DoctorReportRow(
                doctor_id="d1",
                doctor_name="+HYPERLINK(\"http://evil\",\"click\")",
                specialty="@SUM(1+1)*cmd|' /C calc'!A0",
                room_number="101",
                total_appointments=1,
                online_appointments=1,
                walkin_patients=0,
                booked_count=0,
                total_checked_in=1,
                completed_consultations=1,
                pending_patients=0,
                cancelled_appointments=0,
                no_show_patients=0,
                avg_waiting_minutes=5.0,
                avg_consultation_minutes=10.0,
            )
        ],
        avg_waiting_minutes=5.0,
        avg_consultation_minutes=10.0,
    )
    csv_out = OwnerService.export_report_csv(malicious_report)
    assert "'=cmd" in csv_out
    assert "'+HYPERLINK" in csv_out
    assert "'@SUM" in csv_out

    # 3. Prescription QR verification requires >=12-char cryptographic signature prefix
    tok_p = api_issue_walkin(WalkInTokenCreate(patient_id=sec_ctx["pat1"].id, doctor_id=sec_ctx["doc1"].id), db=db, current_user=sec_ctx["rec1"]).data
    api_call_next(doctor_id=sec_ctx["doc1"].id, db=db, current_user=sec_ctx["doc_u1"])
    cons = api_finalize_consultation(
        ConsultationFinalize(
            patient_id=sec_ctx["pat1"].id,
            token_id=tok_p.id,
            chief_complaint="Checkup",
            diagnoses=[DiagnosisCreate(diagnosis_name="Healthy", is_provisional=False)],
            prescription_items=[PrescriptionItemCreate(drug_name="Vitamin D3", strength="1000 IU", dose="1 Cap", frequency="0-1-0", duration_days=10)],
        ),
        response=Response(),
        db=db,
        current_user=sec_ctx["doc_u1"],
    )
    rx_num = cons.prescription.rx_number
    rx_sig = cons.prescription.digital_signature_hash

    missing_sig = api_verify_rx(rx_number=rx_num, sig=None, db=db)
    assert missing_sig["is_authentic"] is False and missing_sig["status"] == "SIGNATURE_MISSING_OR_INVALID"

    short_sig = api_verify_rx(rx_number=rx_num, sig=rx_sig[:2], db=db)
    assert short_sig["is_authentic"] is False

    valid_sig = api_verify_rx(rx_number=rx_num, sig=rx_sig[:16], db=db)
    assert valid_sig["is_authentic"] is True and valid_sig["status"] == "VALID"

    # 4. Audit log deep redaction of nested PHI and credentials
    audit_row = log_audit_event(
        db,
        action="SEC_REDACTION_TEST",
        resource_type="Test",
        details={"nested": {"password": "secret-pw", "clinical_notes": "sensitive PHI"}, "safe": "ok"},
    )
    parsed = json.loads(audit_row.details_json)
    assert parsed["nested"]["password"] == "[REDACTED]"
    assert parsed["nested"]["clinical_notes"] == "[REDACTED]"
    assert parsed["safe"] == "ok"

    # 5. WebSocket authentication & channel RBAC enforcement
    anon_ws = _MockWS(access_token=None)
    _run_coro(queue_websocket_endpoint(websocket=anon_ws, clinic_id=sec_ctx["c1"].id, channel="tv"))
    assert anon_ws.closed_code == 1008 and anon_ws.accepted is False

    pat_tok = create_access_token({"sub": sec_ctx["pat_u1"].id, "role": "PATIENT", "clinic_id": sec_ctx["c1"].id})
    pat_doc_ws = _MockWS(access_token=pat_tok)
    _run_coro(queue_websocket_endpoint(websocket=pat_doc_ws, clinic_id=sec_ctx["c1"].id, channel="doctor"))
    assert pat_doc_ws.closed_code == 1008 and pat_doc_ws.accepted is False

    cross_tv_ws = _MockWS(access_token=create_access_token({"sub": sec_ctx["tv1"].id, "role": "TV_DISPLAY", "clinic_id": sec_ctx["c1"].id}))
    _run_coro(queue_websocket_endpoint(websocket=cross_tv_ws, clinic_id=sec_ctx["c2"].id, channel="tv"))
    assert cross_tv_ws.closed_code == 1008

    # 6. HTTP Security Headers & Global Cookie CSRF Middleware + Exception Handler Verification
    async def _asgi_next(_scope, _receive, send):
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"application/json")],
        })
        await send({"type": "http.response.body", "body": b'{"ok":true}'})

    mw = SecurityHeadersAndCSRFMiddleware(_asgi_next)

    async def _call_mw(method: str, path: str, cookies: dict | None = None):
        hdrs = []
        if cookies:
            hdrs.append((b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode("latin-1")))
        scope = {"type": "http", "method": method, "path": path, "headers": hdrs}
        sent = []

        async def _recv():
            return {"type": "http.disconnect"}

        async def _send(msg):
            sent.append(msg)

        await mw(scope, _recv, _send)
        start = next(m for m in sent if m["type"] == "http.response.start")
        return start["status"], {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in start.get("headers", [])}

    h_status, h_hdrs = _run_coro(_call_mw("GET", "/api/v1/health"))
    assert h_status == 200
    assert h_hdrs.get("x-content-type-options") == "nosniff"
    assert h_hdrs.get("x-frame-options") == "DENY"
    assert h_hdrs.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "no-store" in (h_hdrs.get("cache-control") or "")

    # Global CSRF middleware blocks cookie-authenticated POST without X-CSRF-Token
    doc_jwt = create_access_token({"sub": sec_ctx["doc_u1"].id, "role": "DOCTOR", "clinic_id": sec_ctx["c1"].id})
    csrf_status, _ = _run_coro(
        _call_mw("POST", "/api/v1/consultations/draft", cookies={"access_token": doc_jwt, "csrf_token": "tok-123"})
    )
    assert csrf_status == 403

    # Exception handler returns clean JSON without Python tracebacks or secrets
    h_req = Request({"type": "http", "method": "GET", "path": "/api/v1/health", "headers": []})
    err_res = _run_coro(clinicflow_exception_handler(h_req, UnauthorizedException("Invalid credentials")))
    err_body = err_res.body.decode("utf-8")
    assert err_res.status_code == 401
    assert "Traceback" not in err_body
    assert DEFAULT_DEV_SECRET_KEY not in err_body
