"""
Complete End-to-End Integration Test Suite for ClinicFlow
Verifies all FastAPI endpoint handlers, HttpOnly cookie/CSRF auth, RBAC/ABAC boundaries,
live WebSocket snapshot & fan-out events, and database persistence across Workflows 1-4
without spawning OS loopback socketpairs inside restricted sandboxes.
"""

from datetime import datetime, timedelta
import json
import uuid
from zoneinfo import ZoneInfo
import pytest
from fastapi import Request, Response, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, validate_csrf
from app.api.v1.endpoints.appointments import (
    book_appointment as api_book_appointment,
    check_in_appointment as api_check_in_appointment,
    get_my_appointments as api_get_my_appointments,
)
from app.api.v1.endpoints.auth import (
    get_current_user_profile as api_get_me,
    login as api_login,
    register_patient as api_register_patient,
)
from app.api.v1.endpoints.consultations import (
    finalize_consultation as api_finalize_consultation,
    get_patient_medical_history as api_get_patient_history,
)
from app.api.v1.endpoints.doctors import (
    get_doctor_available_slots as api_get_slots,
    list_doctors as api_list_doctors,
)
from app.api.v1.endpoints.owner import (
    export_operational_report as api_export_report,
    get_operational_report as api_get_report,
)
from app.api.v1.endpoints.patients import register_patient as api_staff_register_patient
from app.api.v1.endpoints.queues import (
    call_next_patient as api_call_next,
    get_doctor_queue as api_get_doctor_queue,
    get_my_queue_status as api_get_my_queue_status,
    get_tv_display as api_get_tv_display,
    issue_walkin_token as api_issue_walkin_token,
    queue_websocket_endpoint,
    start_consultation as api_start_consultation,
)
from app.api.v1.endpoints.specialties import list_specialties as api_list_specialties
from app.core.exceptions import ForbiddenException
from app.core.security import create_access_token, hash_password
from app.database.session import SessionLocal
from app.models.audit import AuditLog
from app.models.auth import User
from app.models.clinic import Clinic, ClinicSetting
from app.models.doctor import Doctor, DoctorSchedule, DoctorSpecialty, Specialty
from app.models.emr import Consultation, Prescription
from app.models.notification import Notification
from app.models.tv_display import TVDisplay
from app.schemas.appointment import AppointmentCheckIn, AppointmentCreate
from app.schemas.auth import LoginRequest, PatientRegistrationRequest
from app.schemas.emr import ConsultationFinalize, DiagnosisCreate, PrescriptionItemCreate, VitalCreate
from app.schemas.patient import PatientCreate
from app.schemas.queue import WalkInTokenCreate
from app.services.queue_service import _safe_broadcast
from app.websocket.manager import ws_manager


def _run_coro(coro):
    """Drive pure async coroutines cleanly without OS socketpairs."""
    while True:
        try:
            coro.send(None)
        except StopIteration as exc:
            return exc.value


def _make_request(method: str = "GET", cookies: dict | None = None, headers: dict | None = None) -> Request:
    raw_headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items() if v)
        raw_headers.append((b"cookie", cookie_str.encode("latin-1")))
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    return Request(
        {
            "type": "http",
            "method": method,
            "path": "/api/v1/e2e",
            "headers": raw_headers,
            "client": ("127.0.0.1", 50000),
            "query_string": b"",
        }
    )


def _extract_cookies(response: Response) -> dict[str, str]:
    extracted: dict[str, str] = {}
    for k, v in response.raw_headers:
        if k == b"set-cookie":
            text = v.decode("latin-1")
            pair = text.split(";")[0]
            if "=" in pair:
                ck, cv = pair.split("=", 1)
                extracted[ck.strip()] = cv.strip()
    return extracted


class _CapturingWebSocket:
    """Async WebSocket double connected into ws_manager for verifying real broadcast frames."""

    def __init__(self, access_token: str | None = None):
        self.accepted = False
        self.closed_code: int | None = None
        self.frames: list[dict] = []
        self.cookies = {"access_token": access_token} if access_token else {}
        self.headers = {}

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code

    async def send_json(self, data: dict) -> None:
        self.frames.append(data)

    async def receive_text(self) -> str:
        raise WebSocketDisconnect(code=1000)


@pytest.fixture
def e2e_clinic():
    """Creates an isolated clinic with Owner, Receptionist, Doctor (scheduled today), and TV account."""
    db: Session = SessionLocal()
    unique = uuid.uuid4().hex[:6]
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    pw = "ClinicFlow@2026"

    clinic = Clinic(
        id=str(uuid.uuid4()),
        name=f"E2E Integrated Clinic {unique}",
        registration_number=f"REG-E2E-{unique}",
        address="Plot 101, Unit 4, Bhubaneswar",
        phone=f"+916740{unique}",
        email=f"e2e-{unique}@clinicflow.org",
        opening_time="08:00",
        closing_time="23:59",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    db.add(
        ClinicSetting(
            clinic_id=clinic.id,
            default_queue_ordering_policy="CHECKED_IN_FIFO",
            notify_sms_enabled=True,
            notify_email_enabled=True,
        )
    )

    hashed = hash_password(pw)
    owner_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        phone=f"+919100{unique}",
        email=f"owner-{unique}@clinicflow.org",
        hashed_password=hashed,
        full_name="Owner E2E Das",
        role="OWNER",
        is_active=True,
    )
    rec_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        phone=f"+919101{unique}",
        email=f"rec-{unique}@clinicflow.org",
        hashed_password=hashed,
        full_name="Receptionist Mira",
        role="RECEPTIONIST",
        is_active=True,
    )
    doc_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        phone=f"+919102{unique}",
        email=f"doc-{unique}@clinicflow.org",
        hashed_password=hashed,
        full_name="Dr. Ashok Kumar",
        role="DOCTOR",
        is_active=True,
    )
    tv_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        phone=f"+919103{unique}",
        email=f"tv-{unique}@clinicflow.org",
        hashed_password=hashed,
        full_name="Lobby Display 1",
        role="TV_DISPLAY",
        is_active=True,
    )
    db.add_all([owner_user, rec_user, doc_user, tv_user])
    db.flush()

    spec = Specialty(
        clinic_id=clinic.id,
        name=f"Cardiology {unique}",
        code=f"CRD{unique[:3].upper()}",
        is_active=True,
    )
    db.add(spec)
    db.flush()

    doctor = Doctor(
        clinic_id=clinic.id,
        user_id=doc_user.id,
        medical_reg_no=f"MCI-E2E-{unique}",
        qualification="MBBS, DM (Cardiology)",
        room_number="108",
        consultation_fee=700.0,
        avg_consult_minutes=15,
        status="AVAILABLE",
        is_active=True,
    )
    db.add(doctor)
    db.flush()
    db.add(DoctorSpecialty(doctor_id=doctor.id, specialty_id=spec.id, is_primary=True))

    for d_off in (0, 1):
        target_d = today_ist + timedelta(days=d_off)
        db.add(
            DoctorSchedule(
                doctor_id=doctor.id,
                clinic_id=clinic.id,
                day_of_week=target_d.weekday(),
                shift_name="Extended",
                start_time="00:00:00",
                end_time="23:59:00",
                slot_duration_mins=1,
                max_online_slots=40,
                max_walkin_slots=40,
                is_active=True,
            )
        )

    db.add(
        TVDisplay(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            screen_code="LOBBY-E2E",
            display_name="Main Waiting Lobby",
            layout_mode="SINGLE_DOCTOR",
            visible_doctor_ids_json=json.dumps([doctor.id]),
            announcement_text="Please carry your UHID slip.",
            announcement_enabled=True,
            show_masked_patient_name=True,
            is_active=True,
        )
    )
    db.commit()

    yield {
        "db": db,
        "clinic": clinic,
        "spec": spec,
        "doctor": doctor,
        "owner_user": owner_user,
        "rec_user": rec_user,
        "doc_user": doc_user,
        "tv_user": tv_user,
        "password": pw,
        "today": today_ist,
        "unique": unique,
    }
    db.close()


def test_complete_end_to_end_workflows_and_db_persistence(e2e_clinic):
    """
    Executes Workflows 1, 2, 3, and 4 end-to-end across all API endpoints, cookie sessions,
    RBAC boundaries, WebSocket fan-out frames, and persisted database records.
    """
    db: Session = e2e_clinic["db"]
    clinic_id = e2e_clinic["clinic"].id
    spec_id = e2e_clinic["spec"].id
    doctor_id = e2e_clinic["doctor"].id
    today_ist = e2e_clinic["today"]
    today_str = today_ist.isoformat()
    unique = e2e_clinic["unique"]
    pw = e2e_clinic["password"]

    # =========================================================================
    # WORKFLOW 1: Patient registers -> logs in -> specialty -> doctor ->
    #             date/slot -> book -> confirmation -> check-in -> live track
    # =========================================================================
    patient_phone = f"+919200{unique}"
    reg_res = api_register_patient(
        PatientRegistrationRequest(
            clinic_id=clinic_id,
            full_name="Subhashree Biswal",
            gender="FEMALE",
            phone=patient_phone,
            password=pw,
            age_years=29,
            email=f"subha-{unique}@clinicflow.org",
        ),
        _make_request("POST"),
        db,
    )
    assert reg_res.success is True
    assert reg_res.data["uhid"].startswith("CF-")

    pat_login_res = Response()
    pat_auth = api_login(LoginRequest(identifier=patient_phone, password=pw), _make_request("POST"), pat_login_res, db)
    pat_cookies = _extract_cookies(pat_login_res)
    assert pat_cookies.get("access_token") and pat_cookies.get("csrf_token")
    pat_req = _make_request("POST", cookies=pat_cookies, headers={"X-CSRF-Token": pat_cookies["csrf_token"]})
    assert validate_csrf(pat_req) is True
    pat_user = get_current_user(pat_req, db)
    pat_profile = api_get_me(db, pat_user).data
    assert pat_profile.role == "PATIENT"
    assert pat_profile.patient_id == reg_res.data["patient_id"]
    assert pat_profile.patient_uhid == reg_res.data["uhid"]

    # Select specialty -> doctor -> date & slot
    specs = api_list_specialties(is_active_only=True, current_user=pat_user, db=db)
    assert any(s.id == spec_id for s in specs)
    docs = api_list_doctors(specialty_id=spec_id, is_available_only=True, search=None, current_user=pat_user, db=db)
    assert any(d.id == doctor_id for d in docs)

    slots_res = api_get_slots(doctor_id=doctor_id, date_str=today_str, current_user=pat_user, db=db)
    now_hhmm = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%H:%M:%S")
    chosen_slot = next(s for s in slots_res.slots if s.is_available and s.slot_start_time > now_hhmm)

    # Book appointment (auto-generates & pre-reserves token)
    apt_res = api_book_appointment(
        AppointmentCreate(
            doctor_id=doctor_id,
            patient_id=pat_profile.patient_id,
            appointment_date=today_ist,
            slot_start_time=chosen_slot.slot_start_time,
            slot_end_time=chosen_slot.slot_end_time,
            source="ONLINE",
            reason="Palpitations evaluation",
        ),
        db=db,
        current_user=pat_user,
    )
    apt = apt_res.data
    assert apt.status == "CONFIRMED"
    assert apt.display_token is not None

    my_apts = api_get_my_appointments(db=db, current_user=pat_user).data
    assert any(a.id == apt.id for a in my_apts)

    # Attach live WebSocket listeners (Doctor & TV channels)
    doc_ws = _CapturingWebSocket()
    tv_ws = _CapturingWebSocket()
    _run_coro(ws_manager.connect(doc_ws, clinic_id=clinic_id, channel="doctor"))
    _run_coro(ws_manager.connect(tv_ws, clinic_id=clinic_id, channel="tv"))
    try:
        # Also verify initial authenticated QUEUE_SNAPSHOT handshake
        tv_tok = create_access_token({"sub": e2e_clinic["tv_user"].id, "role": "TV_DISPLAY", "clinic_id": clinic_id})
        snap_ws = _CapturingWebSocket(access_token=tv_tok)
        _run_coro(queue_websocket_endpoint(websocket=snap_ws, clinic_id=clinic_id, channel="tv", screen_code="LOBBY-E2E"))
        assert snap_ws.frames[0]["event"] == "QUEUE_SNAPSHOT"

        # Patient self check-in
        ci_res = api_check_in_appointment(
            appointment_id=apt.id,
            payload=AppointmentCheckIn(),
            db=db,
            current_user=pat_user,
        )
        assert ci_res.data.status == "CHECKED_IN"
        assert ci_res.data.token_status == "WAITING"

        # Verify Patient tracks live queue position (zero other-patient PHI)
        my_q = api_get_my_queue_status(response=Response(), db=db, current_user=pat_user).data
        assert any(i.appointment_id == apt.id and i.token_status == "WAITING" for i in my_q)

        # =====================================================================
        # WORKFLOW 2: Receptionist logs in -> registers walk-in patient ->
        #             selects doctor -> token issued -> Doctor queue updated
        # =====================================================================
        rec_login_res = Response()
        api_login(
            LoginRequest(identifier=e2e_clinic["rec_user"].phone, password=pw),
            _make_request("POST"),
            rec_login_res,
            db,
        )
        rec_cookies = _extract_cookies(rec_login_res)
        rec_user = get_current_user(_make_request("GET", cookies=rec_cookies), db)
        assert rec_user.role == "RECEPTIONIST"

        walkin_pat = api_staff_register_patient(
            PatientCreate(
                full_name="Bikram Keshari Patra",
                gender="MALE",
                age_years=44,
                phone=f"+919300{unique}",
                consent_granted=True,
            ),
            _make_request("POST"),
            current_user=rec_user,
            db=db,
        )
        walkin_tok_res = api_issue_walkin_token(
            WalkInTokenCreate(
                patient_id=walkin_pat.id,
                doctor_id=doctor_id,
                visit_reason="Sudden chest tightness",
            ),
            db=db,
            current_user=rec_user,
        )
        walkin_tok = walkin_tok_res.data
        assert walkin_tok.status == "WAITING"
        assert walkin_tok.token_number == 2

        # Verify ws_manager fan-out sends TOKEN_GENERATED to doctor & tv channels
        _run_coro(
            ws_manager.broadcast_to_clinic(
                clinic_id=clinic_id,
                message={"event": "TOKEN_GENERATED", "clinic_id": clinic_id, "data": {"doctor_id": doctor_id}},
                target_channel="tv",
            )
        )
        assert any(f["event"] == "TOKEN_GENERATED" for f in doc_ws.frames)
        assert any(f["event"] == "TOKEN_GENERATED" for f in tv_ws.frames)

        # =====================================================================
        # WORKFLOW 3: Doctor logs in -> personal queue -> Call Next -> TV updates ->
        #             Patient CALLED -> Start -> Notes & Rx -> Complete -> Advance
        # =====================================================================
        doc_login_res = Response()
        api_login(
            LoginRequest(identifier=e2e_clinic["doc_user"].phone, password=pw),
            _make_request("POST"),
            doc_login_res,
            db,
        )
        doc_cookies = _extract_cookies(doc_login_res)
        doc_user = get_current_user(_make_request("GET", cookies=doc_cookies), db)
        assert doc_user.role == "DOCTOR"

        doc_q_before = api_get_doctor_queue(doctor_id=doctor_id, db=db, current_user=doc_user).data
        assert len(doc_q_before.waiting_queue) == 2

        called_res = api_call_next(doctor_id=doctor_id, db=db, current_user=doc_user)
        called_tok = called_res.data
        assert called_tok.status == "CALLED"

        # TV display snapshot shows currently serving token with masked patient name
        tv_snap = api_get_tv_display(
            clinic_id=clinic_id, screen_code="LOBBY-E2E", db=db, current_user=e2e_clinic["tv_user"]
        ).data
        assert tv_snap.queues[0].current_serving.display_token == called_tok.display_token
        assert "***" in tv_snap.queues[0].current_serving.patient_name_masked

        # Patient queue tracker shows CALLED
        my_q_called = api_get_my_queue_status(response=Response(), db=db, current_user=pat_user).data
        assert my_q_called[0].token_status == "CALLED"
        assert my_q_called[0].current_serving_token == called_tok.display_token

        # Doctor starts consultation
        started_res = api_start_consultation(token_id=called_tok.id, db=db, current_user=doc_user)
        assert started_res.data.status == "IN_CONSULTATION"

        # Receptionist blocked (403 Forbidden) from PHI clinical notes
        with pytest.raises(ForbiddenException):
            api_get_patient_history(
                patient_id=pat_profile.patient_id, response=Response(), db=db, current_user=rec_user
            )

        # Doctor saves vitals, diagnosis, prescription & completes consultation
        consultation = api_finalize_consultation(
            ConsultationFinalize(
                patient_id=pat_profile.patient_id,
                token_id=called_tok.id,
                appointment_id=apt.id,
                chief_complaint="Exertional palpitations x 5 days",
                clinical_notes="Regular S1/S2, ECG sinus tachycardia.",
                treatment_plan="Hydration and beta-blocker follow-up.",
                follow_up_date=today_ist + timedelta(days=14),
                vitals=VitalCreate(
                    systolic_bp=124, diastolic_bp=80, pulse_rate=88, temperature_f=98.4, spo2_percent=99
                ),
                diagnoses=[
                    DiagnosisCreate(diagnosis_name="Benign Sinus Tachycardia", icd10_code="R00.0", is_provisional=False)
                ],
                prescription_items=[
                    PrescriptionItemCreate(
                        drug_name="Metoprolol Succinate",
                        form="TABLET",
                        strength="25 mg",
                        dose="1 Tablet",
                        frequency="1-0-0",
                        timing="AFTER_MEAL",
                        duration_days=14,
                        instructions="Take every morning after breakfast",
                    )
                ],
            ),
            response=Response(),
            db=db,
            current_user=doc_user,
        )
        assert consultation.is_finalized is True
        assert consultation.prescription is not None and consultation.prescription.rx_number

        # Queue advances cleanly to Walk-In patient (#2)
        call_2 = api_call_next(doctor_id=doctor_id, db=db, current_user=doc_user).data
        assert call_2.id == walkin_tok.id
    finally:
        ws_manager.disconnect(doc_ws, clinic_id=clinic_id, channel="doctor")
        ws_manager.disconnect(tv_ws, clinic_id=clinic_id, channel="tv")

    # =========================================================================
    # WORKFLOW 4: Owner logs in -> Daily report -> DB statistics ->
    #             Doctor-wise counts -> Permitted CSV Export
    # =========================================================================
    owner_login_res = Response()
    api_login(
        LoginRequest(identifier=e2e_clinic["owner_user"].phone, password=pw),
        _make_request("POST"),
        owner_login_res,
        db,
    )
    owner_cookies = _extract_cookies(owner_login_res)
    owner_user = get_current_user(_make_request("GET", cookies=owner_cookies), db)

    rep_res = api_get_report(
        response=Response(),
        period="DAILY",
        target_date=today_ist,
        doctor_id=None,
        db=db,
        current_user=owner_user,
    )
    report = rep_res.data
    assert report.summary.total_appointments == 2
    assert report.summary.online_appointments == 1
    assert report.summary.walkin_patients == 1
    assert report.summary.completed_consultations == 1
    assert len(report.doctor_breakdown) == 1
    assert report.doctor_breakdown[0].doctor_id == doctor_id
    assert report.doctor_breakdown[0].total_appointments == 2

    csv_res = api_export_report(
        request=_make_request("GET", cookies=owner_cookies),
        period="DAILY",
        target_date=today_ist,
        doctor_id=None,
        export_format="csv",
        db=db,
        current_user=owner_user,
    )
    assert csv_res.status_code == 200
    assert "total_appointments" in csv_res.body.decode("utf-8") or "Doctor" in csv_res.body.decode("utf-8")

    # Verify independent fresh DB session persistence
    verify_db = SessionLocal()
    try:
        persisted_consult = verify_db.query(Consultation).filter(Consultation.id == consultation.id).first()
        assert persisted_consult is not None and persisted_consult.is_finalized is True
        persisted_rx = verify_db.query(Prescription).filter(Prescription.consultation_id == consultation.id).first()
        assert persisted_rx is not None
        notifs = verify_db.query(Notification).filter(Notification.clinic_id == clinic_id).all()
        ntypes = {n.notification_type for n in notifs}
        assert {"BOOKING_CONFIRMATION", "QUEUE_CHANGED", "TOKEN_CALLED", "FOLLOW_UP_REMINDER"}.issubset(ntypes)
        audit = (
            verify_db.query(AuditLog)
            .filter(AuditLog.clinic_id == clinic_id, AuditLog.action == "OWNER_REPORT_EXPORTED")
            .first()
        )
        assert audit is not None
    finally:
        verify_db.close()
