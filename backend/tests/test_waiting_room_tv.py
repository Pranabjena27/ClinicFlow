"""
Automated Test Suite for ClinicFlow Waiting Room TV Display
Strictly verifies:
- Multi-TV Owner configurations (SINGLE_DOCTOR, TWO_DOCTORS, MULTI_COLUMN)
- Visible doctors filtering per TV screen
- Clinic announcements configuration
- Restricted TV_DISPLAY account enforcement (allowed on TV endpoints, 403 Forbidden on all EMR/Patient/Rx endpoints)
- Zero PII / PHI leakage (no diagnosis, medical history, prescription, phone, address, or full name)
- Next three tokens cap and queue status display
- WebSocket initial snapshot and reconnection state recovery
"""

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pytest
from fastapi import HTTPException, Response, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.api.deps import check_patient_resource_access
from app.api.v1.endpoints.prescriptions import get_prescription as api_get_prescription
from app.api.v1.endpoints.queues import (
    get_doctor_queue as api_get_doctor_queue,
    queue_websocket_endpoint,
)
from app.websocket.manager import ws_manager
from app.api.v1.endpoints.tv_displays import (
    create_tv_display as api_create_tv_display,
    get_live_tv_snapshot as api_get_live_tv_snapshot,
    list_tv_displays as api_list_tv_displays,
)
from app.core.exceptions import ForbiddenException
from app.core.security import create_access_token
from app.database.session import SessionLocal
from app.models.auth import User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorSchedule, DoctorSpecialty, Specialty
from app.models.emr import Consultation, Diagnosis, Prescription, PrescriptionItem
from app.models.patient import Patient
from app.schemas.emr import ConsultationFinalize, DiagnosisCreate, PrescriptionItemCreate
from app.schemas.queue import WalkInTokenCreate
from app.schemas.tv_display import TVDisplayConfigCreate, TVLayoutMode
from app.services.consultation_service import ConsultationService
from app.services.queue_service import QueueService

CLINIC_TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def waiting_room_test_context(monkeypatch):
    """Sets up an isolated clinic with 3 doctors, TV_DISPLAY user, Owner, Receptionist, Patient, and EMR data."""
    db: Session = SessionLocal()
    unique = uuid.uuid4().hex[:6]

    today = date.today()
    mock_now_ist = datetime(today.year, today.month, today.day, 10, 0, 0, tzinfo=CLINIC_TZ)
    monkeypatch.setattr("app.services.appointment_service._get_current_ist_datetime", lambda: mock_now_ist)

    clinic = Clinic(
        id=str(uuid.uuid4()),
        name=f"Kalinga Test Medical Centre {unique}",
        registration_number=f"REG-TV-{unique}",
        address="Plot 42, Saheed Nagar, Bhubaneswar",
        phone=f"+916742{unique}",
        email=f"clinic-{unique}@clinicflow.org",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    owner_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"owner-{unique}@clinicflow.org",
        phone=f"+919800{unique}",
        hashed_password="argon2id$mock",
        full_name="Owner Ray",
        role="OWNER",
        is_active=True,
    )
    tv_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"tv-{unique}@clinicflow.org",
        phone=f"+919899{unique}",
        hashed_password="argon2id$mock",
        full_name="Waiting Room TV Lobby",
        role="TV_DISPLAY",
        is_active=True,
    )
    rec_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"rec-{unique}@clinicflow.org",
        phone=f"+919888{unique}",
        hashed_password="argon2id$mock",
        full_name="Receptionist",
        role="RECEPTIONIST",
        is_active=True,
    )
    db.add_all([owner_user, tv_user, rec_user])
    db.flush()

    spec_cardio = Specialty(clinic_id=clinic.id, name=f"Cardiology", code=f"C{unique[:3].upper()}")
    spec_ortho = Specialty(clinic_id=clinic.id, name=f"Orthopedics", code=f"O{unique[:3].upper()}")
    db.add_all([spec_cardio, spec_ortho])
    db.flush()

    doctors = []
    doc_users = []
    for idx, (doc_name, room, spec) in enumerate(
        [
            ("Dr. Rajesh Mohapatra", "101", spec_cardio),
            ("Dr. Alok Nayak", "102", spec_ortho),
            ("Dr. Meera Satpathy", "103", spec_cardio),
        ],
        start=1,
    ):
        u = User(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            email=f"doc{idx}-{unique}@clinicflow.org",
            phone=f"+91981{idx}{unique}",
            hashed_password="argon2id$mock",
            full_name=doc_name,
            role="DOCTOR",
            is_active=True,
        )
        db.add(u)
        db.flush()
        doc = Doctor(
            clinic_id=clinic.id,
            user_id=u.id,
            medical_reg_no=f"MCI-TV-{idx}-{unique}",
            qualification="MBBS, MD",
            room_number=room,
            consultation_fee=500.0,
            avg_consult_minutes=15,
            status="AVAILABLE",
            is_active=True,
        )
        db.add(doc)
        db.flush()
        db.add(DoctorSpecialty(doctor_id=doc.id, specialty_id=spec.id, is_primary=True))
        doctors.append(doc)
        doc_users.append(u)

    # Create synthetic patient with sensitive PHI that MUST NEVER appear on TV
    sensitive_phone = "+919988776655"
    sensitive_address = "House 99, Secret Lane, Cuttack"
    patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=f"CF-TV-{unique[:5].upper()}",
        full_name="Satyapriya Panda",
        gender="FEMALE",
        age_years=38,
        phone=sensitive_phone,
        email=f"satya-{unique}@clinicflow.org",
        address=sensitive_address,
        blood_group="AB+",
        known_allergies="Penicillin, Sulfa",
        status="ACTIVE",
    )
    db.add(patient)
    db.commit()

    yield {
        "db": db,
        "clinic": clinic,
        "owner": owner_user,
        "tv_user": tv_user,
        "receptionist": rec_user,
        "doctors": doctors,
        "doc_users": doc_users,
        "patient": patient,
        "sensitive_phone": sensitive_phone,
        "sensitive_address": sensitive_address,
    }

    db.close()


def test_owner_configures_single_two_and_multi_doctor_tv_layouts_and_announcements(waiting_room_test_context):
    """
    Verifies Owner can configure multiple TV displays:
    - Single doctor TV (SINGLE_DOCTOR) showing only Doctor 1
    - Two doctors TV (TWO_DOCTORS) showing Doctor 1 & Doctor 2
    - Multi-column TV (MULTI_COLUMN) with clinic announcement banner
    """
    ctx = waiting_room_test_context
    db: Session = ctx["db"]
    owner = ctx["owner"]
    tv_user = ctx["tv_user"]
    docs = ctx["doctors"]

    # 1. Single Doctor TV Config
    single_res = api_create_tv_display(
        payload=TVDisplayConfigCreate(
            screen_code="CARDIO-SINGLE",
            display_name="Cardiology Wing TV",
            layout_mode=TVLayoutMode.SINGLE_DOCTOR,
            visible_doctor_ids=[docs[0].id],
            announcement_enabled=False,
            show_masked_patient_name=True,
        ),
        db=db,
        current_user=owner,
    )
    assert single_res.success is True
    assert single_res.data.layout_mode == TVLayoutMode.SINGLE_DOCTOR

    # Live snapshot for CARDIO-SINGLE shows ONLY Doctor 1
    snap_single = api_get_live_tv_snapshot(
        response=Response(), screen_code="CARDIO-SINGLE", clinic_id=None, target_date=None, db=db, current_user=tv_user
    )
    assert snap_single.data.layout_mode == "SINGLE_DOCTOR"
    assert len(snap_single.data.queues) == 1
    assert snap_single.data.queues[0].doctor_id == docs[0].id

    # 2. Two Doctors TV Config
    api_create_tv_display(
        payload=TVDisplayConfigCreate(
            screen_code="WING-TWO",
            display_name="First Floor Split TV",
            layout_mode=TVLayoutMode.TWO_DOCTORS,
            visible_doctor_ids=[docs[0].id, docs[1].id],
            announcement_text="Please maintain silence near consultation rooms.",
            announcement_enabled=True,
            show_masked_patient_name=False,
        ),
        db=db,
        current_user=owner,
    )
    snap_two = api_get_live_tv_snapshot(
        response=Response(), screen_code="WING-TWO", clinic_id=None, target_date=None, db=db, current_user=tv_user
    )
    assert snap_two.data.layout_mode == "TWO_DOCTORS"
    assert len(snap_two.data.queues) == 2
    assert [q.doctor_id for q in snap_two.data.queues] == [docs[0].id, docs[1].id]
    assert snap_two.data.announcement_enabled is True
    assert "maintain silence" in snap_two.data.announcement_text

    # 3. Non-owner (TV_DISPLAY) cannot create or modify TV configs -> 403 Forbidden
    with pytest.raises(ForbiddenException):
        api_create_tv_display(
            payload=TVDisplayConfigCreate(
                screen_code="HACK-TV",
                display_name="Unauthorized TV",
                layout_mode=TVLayoutMode.MULTI_COLUMN,
                visible_doctor_ids=[],
                announcement_enabled=False,
                show_masked_patient_name=False,
            ),
            db=db,
            current_user=tv_user,
        )


def test_tv_display_privacy_and_restricted_account_isolation(waiting_room_test_context):
    """
    Privacy & Security Verification:
    - Creates sensitive consultation, diagnosis ("Acute Myocardial Infarction"), and prescription ("Clopidogrel")
      for the patient alongside phone number and street address.
    - Verifies TV snapshot contains ZERO diagnosis, medical history, prescription, phone, address, or full name.
    - Verifies restricted TV_DISPLAY account receives 403 Forbidden on Patient MPI, EMR History, Prescriptions, and Doctor Queue.
    """
    ctx = waiting_room_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctors"][0]
    doc_user_1 = ctx["doc_users"][0]
    patient = ctx["patient"]
    tv_user = ctx["tv_user"]
    owner = ctx["owner"]

    # Record sensitive clinical EMR + Rx for this patient
    tok = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Severe chest pain"),
        current_user=ctx["receptionist"],
    )
    finalized = ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=ConsultationFinalize(
            patient_id=patient.id,
            token_id=tok.id,
            doctor_id=doc1.id,
            chief_complaint="Severe retrosternal chest pain",
            clinical_notes="Sensitive physical exam findings",
            past_medical_history="Previous PCI 2022",
            treatment_plan="Urgent cardiology monitoring",
            diagnoses=[
                DiagnosisCreate(diagnosis_name="Acute Myocardial Infarction", icd10_code="I21.9", is_provisional=False)
            ],
            prescription_items=[
                PrescriptionItemCreate(
                    drug_name="Clopidogrel",
                    form="TABLET",
                    strength="75 mg",
                    dose="1 Tablet",
                    frequency="1-0-0",
                    timing="AFTER_MEAL",
                    duration_days=30,
                )
            ],
        ),
        current_user=doc_user_1,
    )

    # Issue 4 more waiting tokens so TV displays next 3 tokens
    for _ in range(4):
        QueueService.issue_walkin_token(
            db=db,
            clinic_id=clinic.id,
            payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id),
            current_user=ctx["receptionist"],
        )
    QueueService.call_next_patient(db=db, clinic_id=clinic.id, doctor_id=doc1.id, current_user=doc_user_1)

    # Create token-only TV screen (show_masked_patient_name=False)
    api_create_tv_display(
        payload=TVDisplayConfigCreate(
            screen_code="STRICT-LOBBY",
            display_name="Strict Zero-Name Lobby TV",
            layout_mode=TVLayoutMode.MULTI_COLUMN,
            visible_doctor_ids=[],
            announcement_enabled=False,
            show_masked_patient_name=False,
        ),
        db=db,
        current_user=owner,
    )

    # 1. Fetch TV display snapshot as TV_DISPLAY account
    tv_snap_res = api_get_live_tv_snapshot(
        response=Response(), screen_code="STRICT-LOBBY", clinic_id=None, target_date=None, db=db, current_user=tv_user
    )
    snap_json = json.dumps(tv_snap_res.model_dump(mode="json"))

    # Assert ZERO leakage of PHI / PII
    assert patient.full_name not in snap_json
    assert ctx["sensitive_phone"] not in snap_json
    assert ctx["sensitive_address"] not in snap_json
    assert "Secret Lane" not in snap_json
    assert "Acute Myocardial Infarction" not in snap_json
    assert "Clopidogrel" not in snap_json
    assert "Previous PCI 2022" not in snap_json
    assert "Severe retrosternal" not in snap_json

    # Verify Next Three Tokens limit
    doc_q = next(q for q in tv_snap_res.data.queues if q.doctor_id == doc1.id)
    assert doc_q.current_serving is not None
    assert doc_q.current_serving.patient_name_masked is None  # Strict token-only mode!
    assert len(doc_q.next_tokens) == 3
    assert doc_q.waiting_count == 3

    # 2. Verify TV_DISPLAY account is strictly blocked (403) from all medical/patient endpoints
    with pytest.raises(ForbiddenException):
        check_patient_resource_access(patient.id, tv_user, db)

    with pytest.raises(ForbiddenException):
        ConsultationService.get_patient_medical_history(db=db, clinic_id=clinic.id, patient_id=patient.id, current_user=tv_user)

    with pytest.raises(ForbiddenException):
        ConsultationService.get_consultation_detail(db=db, clinic_id=clinic.id, consultation_id=finalized.id, current_user=tv_user)

    with pytest.raises(HTTPException) as exc_rx:
        api_get_prescription(rx_number=finalized.prescription.rx_number, response=Response(), db=db, current_user=tv_user)
    assert exc_rx.value.status_code == 403

    with pytest.raises(HTTPException) as exc_dq:
        api_get_doctor_queue(doctor_id=doc1.id, date=None, db=db, current_user=tv_user)
    assert exc_dq.value.status_code == 403


def _run_coro(coro):
    """Drive pure async endpoint coroutines cleanly without spawning OS loopback socketpairs."""
    while True:
        try:
            coro.send(None)
        except StopIteration as exc:
            return exc.value


class _SyntheticTVWebSocket:
    """Async WebSocket test double driving queue_websocket_endpoint end-to-end."""

    def __init__(self, incoming_texts: list[str] | None = None, access_token: str | None = None):
        self.accepted = False
        self.closed_code: int | None = None
        self.sent_frames: list[dict] = []
        self._incoming = list(incoming_texts or [])
        self.cookies = {"access_token": access_token} if access_token else {}
        self.headers = {}

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code

    async def send_json(self, data: dict) -> None:
        self.sent_frames.append(data)

    async def receive_text(self) -> str:
        if self._incoming:
            return self._incoming.pop(0)
        raise WebSocketDisconnect(code=1000)


def test_websocket_tv_initial_snapshot_and_reconnect_recovery(waiting_room_test_context):
    """
    Verifies WebSocket TV channel:
    1. Immediately transmits authoritative QUEUE_SNAPSHOT on connect.
    2. Handles PONG heartbeat and disconnects cleanly (cleaning up ws_manager).
    3. After disconnect -> queue update -> reconnect, receives updated serving token snapshot.
    """
    ctx = waiting_room_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctors"][0]
    patient = ctx["patient"]
    tv_tok = create_access_token({"sub": ctx["tv_user"].id, "role": "TV_DISPLAY", "clinic_id": clinic.id})

    QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id),
        current_user=ctx["receptionist"],
    )

    # First connection before calling patient (with PONG heartbeat then clean disconnect)
    ws1 = _SyntheticTVWebSocket(incoming_texts=["PONG"], access_token=tv_tok)
    _run_coro(queue_websocket_endpoint(websocket=ws1, clinic_id=clinic.id, channel="tv"))
    assert ws1.accepted is True
    assert ws1 not in ws_manager.active_connections.get(clinic.id, {}).get("tv", [])
    assert len(ws1.sent_frames) == 1
    frame1 = ws1.sent_frames[0]
    assert frame1["event"] == "QUEUE_SNAPSHOT"
    assert frame1["clinic_id"] == clinic.id
    doc_entry = next(q for q in frame1["data"]["queues"] if q["doctor_id"] == doc1.id)
    assert doc_entry["current_serving"] is None
    assert doc_entry["waiting_count"] >= 1

    # Advance queue while TV was disconnected
    called_tok = QueueService.call_next_patient(
        db=db, clinic_id=clinic.id, doctor_id=doc1.id, current_user=ctx["doc_users"][0]
    )

    # Reconnect and verify updated authoritative state
    ws2 = _SyntheticTVWebSocket(access_token=tv_tok)
    _run_coro(queue_websocket_endpoint(websocket=ws2, clinic_id=clinic.id, channel="tv"))
    assert ws2.accepted is True
    assert ws2 not in ws_manager.active_connections.get(clinic.id, {}).get("tv", [])
    assert len(ws2.sent_frames) == 1
    frame2 = ws2.sent_frames[0]
    assert frame2["event"] == "QUEUE_SNAPSHOT"
    doc_entry2 = next(q for q in frame2["data"]["queues"] if q["doctor_id"] == doc1.id)
    assert doc_entry2["current_serving"]["display_token"] == called_tok.display_token
    assert doc_entry2["current_serving"]["status"] == "CALLED"
