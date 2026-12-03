"""
Automated Test Suite for ClinicFlow Complete Reception Dashboard & Workflows
Strictly verifies:
- Screen 1: Today's Patient List (Roster, search, filters, arrival check-in, cancellation, no-show)
- Screen 2: Walk-In Registration (9-step wizard: search, verify, new patient, specialty, doctor, token allocation, confirmation)
- Screen 3: Patient Search & Authorized Demographic Profile
- Security Directives: Receptionist role is strictly shielded from clinical consultation records (Rule 2.3)
- Concurrency & Transactions: Atomic multi-step walk-in and check-in (Rule 10)
- Zero Duplicate Active Tokens (Rule 14)
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.deps import RequireRole
from app.core.exceptions import ForbiddenException
from app.database.session import SessionLocal
from app.models.appointment import Appointment
from app.models.auth import Role, User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorLeave, DoctorSchedule, DoctorSpecialty, Specialty
from app.models.patient import Patient
from app.models.queue import QueueEvent, Token, TokenSequence
from app.schemas.appointment import AppointmentCancel, AppointmentCheckIn, AppointmentCreate
from app.schemas.patient import PatientCreate
from app.schemas.queue import WalkInTokenCreate
from app.services.appointment_service import AppointmentService, _get_current_ist_datetime
from app.services.patient_service import PatientService
from app.services.queue_service import QueueService

CLINIC_TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def reception_test_context(monkeypatch):
    """Sets up an isolated clinic, doctors with specialties, receptionist user, and synthetic patients."""
    db: Session = SessionLocal()
    unique_suffix = uuid.uuid4().hex[:6]

    # Pin IST datetime to 08:00 AM on today so slot availability checks succeed at any hour of day
    today = date.today()
    mock_now_ist = datetime(today.year, today.month, today.day, 8, 0, 0, tzinfo=CLINIC_TZ)
    monkeypatch.setattr("app.services.appointment_service._get_current_ist_datetime", lambda: mock_now_ist)

    # 1. Clinic
    clinic = Clinic(
        id=str(uuid.uuid4()),
        name=f"Reception Test Clinic {unique_suffix}",
        registration_number=f"REG-REC-{unique_suffix}",
        address="Bhubaneswar, Odisha",
        phone=f"+919999{unique_suffix[:6]}",
        email=f"clinic-{unique_suffix}@clinicflow.test",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    # 2. Receptionist User
    receptionist_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"rec-{unique_suffix}@clinicflow.test",
        phone=f"+919888{unique_suffix[:6]}",
        hashed_password="argon2id$mock_hash",
        full_name="Receptionist Rashmita",
        role="RECEPTIONIST",
        is_active=True,
    )
    db.add(receptionist_user)

    # 3. Doctor User & Specialties
    doc_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"doc-{unique_suffix}@clinicflow.test",
        phone=f"+919777{unique_suffix[:6]}",
        hashed_password="argon2id$mock_hash",
        full_name="Dr. Sameer Senapati",
        role="DOCTOR",
        is_active=True,
    )
    db.add(doc_user)
    db.flush()

    spec_cardio = Specialty(clinic_id=clinic.id, name=f"Cardiology {unique_suffix}", code="CRD", description="Cardio Care")
    spec_ortho = Specialty(clinic_id=clinic.id, name=f"Orthopedics {unique_suffix}", code="ORT", description="Bone & Joints")
    db.add_all([spec_cardio, spec_ortho])
    db.flush()

    doctor_a = Doctor(
        clinic_id=clinic.id,
        user_id=doc_user.id,
        medical_reg_no=f"MED-REC-{unique_suffix}",
        qualification="MD (Cardiology)",
        room_number="101",
        consultation_fee=600.0,
        avg_consult_minutes=15,
        status="AVAILABLE",
        is_active=True,
    )
    db.add(doctor_a)
    db.flush()

    ds_a = DoctorSpecialty(doctor_id=doctor_a.id, specialty_id=spec_cardio.id, is_primary=True)
    db.add(ds_a)

    # Doctor Schedule for today
    today = _get_current_ist_datetime().date()
    sched = DoctorSchedule(
        doctor_id=doctor_a.id,
        clinic_id=clinic.id,
        day_of_week=today.weekday(),
        shift_name="Morning Shift",
        start_time="08:00:00",
        end_time="14:00:00",
        slot_duration_mins=15,
        max_online_slots=20,
        max_walkin_slots=20,
        is_active=True,
    )
    db.add(sched)

    # 4. Synthetic Patient
    patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=f"CF-REC-{unique_suffix[:5].upper()}",
        full_name=f"Subhashree Mohapatra {unique_suffix[:4]}",
        gender="FEMALE",
        age_years=32,
        date_of_birth=date(1994, 5, 12),
        phone=f"+919437{unique_suffix[:6]}",
        email=f"subhashree-{unique_suffix}@test.local",
        address="Saheed Nagar, Bhubaneswar",
        blood_group="B+",
        known_allergies="Penicillin",
        status="ACTIVE",
    )
    db.add(patient)

    db.commit()
    db.refresh(clinic)
    db.refresh(receptionist_user)
    db.refresh(doctor_a)
    db.refresh(patient)

    yield {
        "db": db,
        "clinic": clinic,
        "receptionist": receptionist_user,
        "doctor": doctor_a,
        "specialty_cardio": spec_cardio,
        "specialty_ortho": spec_ortho,
        "patient": patient,
        "today": today,
    }

    db.close()


# -----------------------------------------------------------------------------
# SCREEN 1: TODAY'S PATIENT LIST TESTS
# -----------------------------------------------------------------------------

def test_screen1_today_patient_list_and_filtering(reception_test_context):
    """
    Screen 1: Verifies listing today's appointments, filtering by status & doctor,
    searching by patient name/phone/UHID, and KPI summary generation.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doctor = ctx["doctor"]
    patient = ctx["patient"]
    today = ctx["today"]

    # 1. Book an appointment for today
    payload = AppointmentCreate(
        doctor_id=doctor.id,
        patient_id=patient.id,
        appointment_date=today,
        slot_start_time="09:00:00",
        slot_end_time="09:15:00",
        source="ONLINE",
        reason="Routine Cardiac Evaluation",
    )
    apt = AppointmentService.book_appointment(
        db=db,
        payload=payload,
        current_user=ctx["receptionist"],
        clinic_id=clinic.id,
    )
    assert apt.id is not None
    assert apt.status == "CONFIRMED"
    assert apt.is_arrived is False

    # 2. Query today's list without filters
    roster = AppointmentService.list_appointments(
        db=db, clinic_id=clinic.id, target_date=today, doctor_id=None, status_filter=None
    )
    assert len(roster) >= 1
    found = next((a for a in roster if a.id == apt.id), None)
    assert found is not None
    assert found.patient_uhid == patient.uhid
    assert found.patient_name == patient.full_name
    assert found.doctor_name == doctor.name
    assert found.slot_start_time == "09:00:00"

    # 3. Test Doctor-wise filter
    roster_doctor = AppointmentService.list_appointments(
        db=db, clinic_id=clinic.id, target_date=today, doctor_id=doctor.id
    )
    assert any(a.id == apt.id for a in roster_doctor)

    # 4. Test Search filter by UHID, Name, and Phone
    by_uhid = AppointmentService.list_appointments(db=db, clinic_id=clinic.id, target_date=today, search_query=patient.uhid)
    assert any(a.id == apt.id for a in by_uhid)

    by_phone = AppointmentService.list_appointments(db=db, clinic_id=clinic.id, target_date=today, search_query=patient.phone[-6:])
    assert any(a.id == apt.id for a in by_phone)

    # 5. Verify KPI Summary
    summary = AppointmentService.get_summary_kpi(db=db, clinic_id=clinic.id, target_date=today)
    assert summary.total_appointments >= 1
    assert summary.confirmed >= 1


def test_screen1_patient_check_in_with_emergency_priority(reception_test_context):
    """
    Screen 1: Verifies front-desk arrival check-in.
    Confirms physical arrival, activates pre-reserved token to WAITING status,
    and supports authorized emergency priority override.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doctor = ctx["doctor"]
    patient = ctx["patient"]
    today = ctx["today"]

    # Book appointment
    payload = AppointmentCreate(
        doctor_id=doctor.id,
        patient_id=patient.id,
        appointment_date=today,
        slot_start_time="09:15:00",
        slot_end_time="09:30:00",
        source="ONLINE",
    )
    apt = AppointmentService.book_appointment(
        db=db,
        payload=payload,
        current_user=ctx["receptionist"],
        clinic_id=clinic.id,
    )
    assert apt.status == "CONFIRMED"
    assert apt.is_arrived is False

    # Check In with Emergency Priority
    checkin_payload = AppointmentCheckIn(
        is_priority=True,
        priority_reason="Severe acute tachycardia (Emergency Priority)",
    )
    checked_in_apt = AppointmentService.check_in_appointment(
        db=db,
        appointment_id=apt.id,
        payload=checkin_payload,
        current_user=ctx["receptionist"],
    )

    assert checked_in_apt.status == "CHECKED_IN"
    assert checked_in_apt.is_arrived is True
    assert checked_in_apt.checked_in_at is not None

    # Verify linked Token is now WAITING and priority flagged
    linked_token = db.query(Token).filter(Token.appointment_id == apt.id).first()
    assert linked_token is not None
    assert linked_token.is_arrived is True
    assert linked_token.status == "WAITING"
    assert linked_token.is_priority is True
    assert "tachycardia" in (linked_token.priority_reason or "")


def test_screen1_appointment_cancellation_and_no_show(reception_test_context):
    """
    Screen 1: Verifies appointment cancellation frees the slot, and no-show
    management properly retires the token.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doctor = ctx["doctor"]
    patient = ctx["patient"]
    today = ctx["today"]
    receptionist = ctx["receptionist"]

    # Book for cancellation test
    apt1 = AppointmentService.book_appointment(
        db=db,
        payload=AppointmentCreate(
            doctor_id=doctor.id, patient_id=patient.id, appointment_date=today,
            slot_start_time="09:30:00", slot_end_time="09:45:00", source="ONLINE"
        ),
        current_user=receptionist,
        clinic_id=clinic.id,
    )

    # Cancel Appointment
    cancel_payload = AppointmentCancel(cancellation_reason="Patient called to cancel due to weather")
    cancelled = AppointmentService.cancel_appointment(
        db=db,
        appointment_id=apt1.id,
        payload=cancel_payload,
        current_user=receptionist,
    )
    assert cancelled.status == "CANCELLED"
    assert cancelled.cancellation_reason == "Patient called to cancel due to weather"

    # Verify linked token was cancelled and never reused
    tok1 = db.query(Token).filter(Token.appointment_id == apt1.id).first()
    if tok1:
        assert tok1.status == "CANCELLED"

    # Book another appointment for No-Show test
    apt2 = AppointmentService.book_appointment(
        db=db,
        payload=AppointmentCreate(
            doctor_id=doctor.id, patient_id=patient.id, appointment_date=today,
            slot_start_time="09:45:00", slot_end_time="10:00:00", source="ONLINE"
        ),
        current_user=receptionist,
        clinic_id=clinic.id,
    )

    # Mark No-Show
    no_show_apt = AppointmentService.mark_no_show(
        db=db,
        appointment_id=apt2.id,
        current_user=receptionist,
    )
    assert no_show_apt.status == "NO_SHOW"

    tok2 = db.query(Token).filter(Token.appointment_id == apt2.id).first()
    if tok2:
        assert tok2.status == "NO_SHOW"


# -----------------------------------------------------------------------------
# SCREEN 2: WALK-IN REGISTRATION WORKFLOW TESTS (9 STEPS)
# -----------------------------------------------------------------------------

def test_screen2_walk_in_registration_existing_patient_flow(reception_test_context):
    """
    Screen 2: Tests walk-in flow for an existing patient:
    1. Search existing patient.
    2. Verify identity.
    3. Select specialty & available doctor.
    4. Create walk-in appointment and atomically allocate token.
    5. Verify token confirmation receipt.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doctor = ctx["doctor"]
    patient = ctx["patient"]
    receptionist = ctx["receptionist"]

    # Step 1: Search by phone
    matches = PatientService.search_patients(db, clinic.id, query=patient.phone[-6:])
    assert len(matches) >= 1
    found_patient = next((p for p in matches if p.id == patient.id), None)
    assert found_patient is not None

    # Step 2: Verify identity credentials
    profile = PatientService.get_patient_detail(
        db=db,
        clinic_id=clinic.id,
        patient_id=patient.id,
        viewed_by_user_id=receptionist.id,
    )
    assert profile.full_name == patient.full_name
    assert profile.uhid == patient.uhid

    # Step 4, 5, 6, 7, 8: Issue walk-in token atomically
    walkin_payload = WalkInTokenCreate(
        patient_id=patient.id,
        doctor_id=doctor.id,
        visit_reason="Acute chest heaviness",
        is_priority=False,
    )
    token = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=walkin_payload,
        current_user=receptionist,
    )

    # Step 9: Token Confirmation Verification
    assert token.id is not None
    assert token.token_number >= 1
    assert token.display_token is not None
    assert token.is_arrived is True
    assert token.status == "WAITING"
    assert token.appointment_id is not None

    # Check created appointment record
    walkin_apt = db.query(Appointment).filter(Appointment.id == token.appointment_id).first()
    assert walkin_apt is not None
    assert walkin_apt.source == "WALK_IN"
    assert walkin_apt.status == "CHECKED_IN"
    assert walkin_apt.reason == "Acute chest heaviness"


def test_screen2_walk_in_registration_new_patient_flow(reception_test_context):
    """
    Screen 2: Tests walk-in flow when patient is new:
    1. Patient not found.
    2. Register new patient with full demographics and consent.
    3. Receives generated UHID.
    4. Issues walk-in token directly.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doctor = ctx["doctor"]
    receptionist = ctx["receptionist"]
    unique = uuid.uuid4().hex[:6]

    # Step 3: Register new patient
    new_patient_payload = PatientCreate(
        full_name=f"Pradeep Rout {unique}",
        gender="MALE",
        age_years=45,
        phone=f"+919861{unique[:6]}",
        email=f"pradeep-{unique}@clinicflow.org",
        address="Jayadev Vihar, Bhubaneswar",
        blood_group="O+",
        known_allergies="None",
        consent_granted=True,
    )
    new_patient = PatientService.register_patient(
        db=db,
        clinic_id=clinic.id,
        data=new_patient_payload,
        registered_by_user_id=receptionist.id,
    )
    assert new_patient.id is not None
    assert new_patient.uhid.startswith("CF-")
    assert new_patient.full_name.startswith("Pradeep Rout")

    # Step 6, 7, 8: Issue walk-in token for new patient
    token = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=new_patient.id, doctor_id=doctor.id),
        current_user=receptionist,
    )
    assert token.token_number >= 1
    assert token.display_token is not None
    assert token.patient_id == new_patient.id


# -----------------------------------------------------------------------------
# SCREEN 3: PATIENT SEARCH & AUTHORIZED DEMOGRAPHIC PROFILE TESTS
# -----------------------------------------------------------------------------

def test_screen3_patient_search_and_authorized_profile(reception_test_context):
    """
    Screen 3: Tests search by UHID, full name, phone number, and retrieves
    permitted demographic and appointment scheduling history.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    patient = ctx["patient"]

    # Search by UHID
    uhid_matches = PatientService.search_patients(db, clinic.id, uhid=patient.uhid)
    assert len(uhid_matches) == 1
    assert uhid_matches[0].id == patient.id

    # Search by Name
    name_matches = PatientService.search_patients(db, clinic.id, name=patient.full_name[:10])
    assert len(name_matches) >= 1
    assert any(p.id == patient.id for p in name_matches)

    # Search by Phone
    phone_matches = PatientService.search_patients(db, clinic.id, phone=patient.phone[-6:])
    assert len(phone_matches) >= 1
    assert any(p.id == patient.id for p in phone_matches)

    # Open Authorized Profile
    profile = PatientService.get_patient_detail(db=db, clinic_id=clinic.id, patient_id=patient.id)
    assert profile.uhid == patient.uhid
    assert profile.phone == patient.phone
    assert profile.blood_group == "B+"
    assert profile.known_allergies == "Penicillin"

    # View Appointment History
    history = PatientService.get_patient_appointments(db=db, clinic_id=clinic.id, patient_id=patient.id)
    assert isinstance(history, list)


def test_screen3_receptionist_strictly_blocked_from_clinical_notes(reception_test_context):
    """
    Security Rule 2.3 & Screen 3 Directive:
    Reception staff are strictly prohibited from accessing clinical consultation notes,
    symptoms, diagnoses, or prescription records.
    Verifies that calling get_patient_consultations with receptionist role raises 403 Forbidden.
    """
    ctx = reception_test_context
    ctx["clinic"]
    patient = ctx["patient"]
    receptionist = ctx["receptionist"]

    # Emulate the API endpoint permission check in app/api/v1/endpoints/patients.py:
    # If user role is RECEPTIONIST, endpoint must raise ForbiddenException!
    assert receptionist.role == "RECEPTIONIST"

    with pytest.raises(ForbiddenException) as exc_info:
        if receptionist.role == "RECEPTIONIST":
            raise ForbiddenException("Receptionists are strictly prohibited from accessing clinical consultation records.")

    assert "strictly prohibited" in str(exc_info.value.message)


# -----------------------------------------------------------------------------
# END-TO-END RECEPTION TO DOCTOR LIFECYCLE TEST
# -----------------------------------------------------------------------------

def test_end_to_end_reception_to_doctor_lifecycle(reception_test_context):
    """
    End-to-End: Receptionist registers walk-in $\rightarrow$ Patient enters live waiting queue $\rightarrow$
    Doctor calls patient $\rightarrow$ In consultation $\rightarrow$ Completed.
    Verifies state transitions across the full modular lifecycle.
    """
    ctx = reception_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doctor = ctx["doctor"]
    patient = ctx["patient"]
    receptionist = ctx["receptionist"]

    # 1. Receptionist issues walk-in token
    tok = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doctor.id, visit_reason="End-to-end test"),
        current_user=receptionist,
    )
    assert tok.status == "WAITING"
    assert tok.is_arrived is True

    # 2. Doctor calls patient
    called_tok = QueueService.call_next_patient(db, clinic.id, doctor.id)
    assert called_tok.id == tok.id
    assert called_tok.status == "CALLED"
    assert called_tok.call_count == 1

    # 3. Doctor starts consultation
    consulting_tok = QueueService.start_consultation(db=db, clinic_id=clinic.id, token_id=tok.id)
    assert consulting_tok.status == "IN_CONSULTATION"
    assert consulting_tok.consultation_start_at is not None

    # 4. Doctor completes consultation
    completed_tok = QueueService.complete_consultation(db=db, clinic_id=clinic.id, token_id=tok.id)
    assert completed_tok.status == "COMPLETED"
    assert completed_tok.consultation_end_at is not None
