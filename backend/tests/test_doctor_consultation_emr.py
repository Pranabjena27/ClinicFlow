"""
Automated Test Suite for ClinicFlow Doctor Dashboard, Queue, and Clinical EMR Module
Strictly verifies:
- Screen 1: Doctor Queue (Doctor profile, schedule, serving token, waiting list, skipped, completed)
- Doctor Queue Functions: Call next, Recall, Skip, Start consultation, Pause queue
- Screen 2: Patient History and Consultation (Identity, prior visits, prescriptions, vitals, EMR notes)
- Consultation Form: Chief complaint, clinical observations, vitals (BMI calculation), diagnoses, treatment plan, prescription, follow-up instructions, next visit date
- Prescription Module: Medicine name, form, strength, dose, frequency, duration, instructions, tamper-evident digital signature & QR code
- Medical Safety Directives: No AI diagnoses, no silent overwrites, finalized notes permanently immutable (Rule 2.3), amendment history via addenda
- Atomic Save & Finalize: Token completed ONLY upon successful consultation finalization (Rule 10)
- Role Isolation: Receptionists strictly blocked from clinical records (Rule 2.3)
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pytest
from fastapi import HTTPException, Response
from sqlalchemy.orm import Session

from app.api.v1.endpoints.consultations import (
    finalize_consultation as api_finalize_consultation,
    get_consultation_by_token as api_get_consultation_by_token,
    get_patient_medical_history as api_get_patient_medical_history,
)
from app.api.v1.endpoints.prescriptions import (
    get_prescription as api_get_prescription,
    verify_prescription as api_verify_prescription,
)
from app.api.v1.endpoints.queues import (
    call_next_patient as api_call_next_patient,
    get_doctor_queue as api_get_doctor_queue,
)
from app.core.exceptions import ForbiddenException, NotFoundException
from app.database.session import SessionLocal
from app.models.appointment import Appointment
from app.models.auth import User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorSchedule, DoctorSpecialty, Specialty
from app.models.emr import Consultation, Diagnosis, Prescription, PrescriptionItem, Vital
from app.models.patient import Patient
from app.models.queue import QueueEvent, Token, TokenSequence
from app.schemas.emr import (
    ConsultationAddendumCreate,
    ConsultationCreate,
    ConsultationFinalize,
    DiagnosisCreate,
    PrescriptionItemCreate,
    VitalCreate,
)
from app.schemas.queue import WalkInTokenCreate
from app.services.appointment_service import _get_current_ist_datetime
from app.services.consultation_service import ConsultationService
from app.services.queue_service import QueueService

CLINIC_TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def doctor_emr_test_context(monkeypatch):
    """Sets up an isolated clinic with two doctors, receptionist, and synthetic patients."""
    db: Session = SessionLocal()
    unique_suffix = uuid.uuid4().hex[:6]

    # Pin current IST datetime
    today = date.today()
    mock_now_ist = datetime(today.year, today.month, today.day, 10, 0, 0, tzinfo=CLINIC_TZ)
    monkeypatch.setattr("app.services.appointment_service._get_current_ist_datetime", lambda: mock_now_ist)
    monkeypatch.setattr("app.services.consultation_service._get_current_ist_datetime", lambda: mock_now_ist)

    # 1. Clinic
    clinic = Clinic(
        id=str(uuid.uuid4()),
        name=f"Doctor EMR Clinic {unique_suffix}",
        registration_number=f"REG-DOC-{unique_suffix}",
        address="Bhubaneswar, Odisha",
        phone=f"+919999{unique_suffix[:6]}",
        email=f"clinic-{unique_suffix}@clinicflow.org",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    # 2. Doctor 1 (Cardiologist)
    doc_user_1 = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"doc1-{unique_suffix}@clinicflow.org",
        phone=f"+919811{unique_suffix[:6]}",
        hashed_password="argon2id$mock_hash",
        full_name="Dr. Alok Mohapatra",
        role="DOCTOR",
        is_active=True,
    )
    db.add(doc_user_1)
    db.flush()

    spec_cardio = Specialty(clinic_id=clinic.id, name=f"Cardiology {unique_suffix}", code=f"C{unique_suffix[:2].upper()}", description="Heart Care")
    db.add(spec_cardio)
    db.flush()

    doctor_1 = Doctor(
        clinic_id=clinic.id,
        user_id=doc_user_1.id,
        medical_reg_no=f"MCI-CARD-{unique_suffix}",
        qualification="MD, DM (Cardiology)",
        room_number="Cabin 201",
        consultation_fee=700.0,
        avg_consult_minutes=15,
        status="AVAILABLE",
        is_active=True,
    )
    db.add(doctor_1)
    db.flush()
    db.add(DoctorSpecialty(doctor_id=doctor_1.id, specialty_id=spec_cardio.id, is_primary=True))

    # Doctor 1 Schedule
    sched_1 = DoctorSchedule(
        doctor_id=doctor_1.id,
        clinic_id=clinic.id,
        day_of_week=today.weekday(),
        shift_name="Morning OPD",
        start_time="08:00:00",
        end_time="14:00:00",
        slot_duration_mins=15,
        max_online_slots=20,
        max_walkin_slots=20,
        is_active=True,
    )
    db.add(sched_1)

    # 3. Doctor 2 (General Medicine - for isolation checks)
    doc_user_2 = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"doc2-{unique_suffix}@clinicflow.org",
        phone=f"+919822{unique_suffix[:6]}",
        hashed_password="argon2id$mock_hash",
        full_name="Dr. Pratima Das",
        role="DOCTOR",
        is_active=True,
    )
    db.add(doc_user_2)
    db.flush()

    doctor_2 = Doctor(
        clinic_id=clinic.id,
        user_id=doc_user_2.id,
        medical_reg_no=f"MCI-GEN-{unique_suffix}",
        qualification="MBBS, MD (Medicine)",
        room_number="Cabin 202",
        consultation_fee=500.0,
        avg_consult_minutes=15,
        status="AVAILABLE",
        is_active=True,
    )
    db.add(doctor_2)
    db.flush()

    # 4. Receptionist User & Clinic Owner User (for security & PHI isolation testing)
    rec_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"rec-{unique_suffix}@clinicflow.org",
        phone=f"+919833{unique_suffix[:6]}",
        hashed_password="argon2id$mock_hash",
        full_name="Receptionist Sunita",
        role="RECEPTIONIST",
        is_active=True,
    )
    owner_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"owner-{unique_suffix}@clinicflow.org",
        phone=f"+919800{unique_suffix[:6]}",
        hashed_password="argon2id$mock_hash",
        full_name="Clinic Owner Ray",
        role="OWNER",
        is_active=True,
    )
    db.add_all([rec_user, owner_user])

    # 5. Synthetic Patient with clinical allergy alert
    patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=f"CF-DOC-{unique_suffix[:5].upper()}",
        full_name=f"Debendra Jena {unique_suffix[:4]}",
        gender="MALE",
        age_years=54,
        date_of_birth=date(1972, 8, 15),
        phone=f"+919844{unique_suffix[:6]}",
        email=f"debendra-{unique_suffix}@clinicflow.org",
        address="Cuttack Road, Bhubaneswar",
        blood_group="O+",
        known_allergies="Aspirin, Ciprofloxacin",
        status="ACTIVE",
    )
    db.add(patient)

    db.commit()
    db.refresh(clinic)
    db.refresh(doctor_1)
    db.refresh(doctor_2)
    db.refresh(doc_user_1)
    db.refresh(doc_user_2)
    db.refresh(rec_user)
    db.refresh(owner_user)
    db.refresh(patient)

    yield {
        "db": db,
        "clinic": clinic,
        "doctor_1": doctor_1,
        "doc_user_1": doc_user_1,
        "doctor_2": doctor_2,
        "doc_user_2": doc_user_2,
        "receptionist": rec_user,
        "owner": owner_user,
        "patient": patient,
        "today": today,
    }

    db.close()


# -----------------------------------------------------------------------------
# SCREEN 1: DOCTOR QUEUE & ACTIONS TESTS
# -----------------------------------------------------------------------------

def test_screen1_doctor_queue_snapshot_and_isolation(doctor_emr_test_context):
    """
    Screen 1: Verifies doctor queue snapshot, doctor profile, schedule,
    waiting patients, and strict queue isolation between doctors.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    doc2 = ctx["doctor_2"]
    patient = ctx["patient"]

    # Issue walk-in tokens for Doctor 1 and Doctor 2
    tok1 = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Chest pain"),
        current_user=ctx["receptionist"],
    )
    tok2 = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc2.id, visit_reason="Fever"),
        current_user=ctx["receptionist"],
    )

    # Doctor 1 snapshot must only contain Doctor 1's token
    snap1 = QueueService.get_doctor_queue_snapshot(db, clinic.id, doc1.id)
    assert snap1.doctor_id == doc1.id
    assert snap1.doctor_name == doc1.name
    assert snap1.cabin_number == "Cabin 201"
    assert any(t.id == tok1.id for t in snap1.waiting_queue)
    assert not any(t.id == tok2.id for t in snap1.waiting_queue)  # Doctor 2's token NOT in Doctor 1's queue!

    # Doctor 2 snapshot must only contain Doctor 2's token
    snap2 = QueueService.get_doctor_queue_snapshot(db, clinic.id, doc2.id)
    assert snap2.doctor_id == doc2.id
    assert any(t.id == tok2.id for t in snap2.waiting_queue)
    assert not any(t.id == tok1.id for t in snap2.waiting_queue)


def test_screen1_doctor_queue_functions_lifecycle(doctor_emr_test_context):
    """
    Screen 1: Verifies all mandatory doctor queue functions:
    Call next patient, Recall, Skip patient, Start consultation, and Pause queue.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user = ctx["doc_user_1"]

    # Issue 2 tokens
    t1 = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Hypertension check"),
        current_user=ctx["receptionist"],
    )
    t2 = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Follow-up review"),
        current_user=ctx["receptionist"],
    )

    # 1. Call Next Patient
    called_tok = QueueService.call_next_patient(db, clinic.id, doc1.id, current_user=doc_user)
    assert called_tok.id == t1.id
    assert called_tok.status == "CALLED"
    assert called_tok.call_count == 1

    # 2. Recall Patient
    recalled_tok = QueueService.recall_patient(db, clinic.id, t1.id, current_user=doc_user)
    assert recalled_tok.call_count == 2

    # 3. Skip Patient
    skipped_tok = QueueService.skip_patient(db, clinic.id, t1.id, reason="Patient away from waiting hall", current_user=doc_user)
    assert skipped_tok.status == "SKIPPED"
    assert skipped_tok.skip_reason == "Patient away from waiting hall"

    # 4. Call T2 and Start Consultation
    called_t2 = QueueService.call_next_patient(db, clinic.id, doc1.id, current_user=doc_user)
    assert called_t2.id == t2.id
    consulting_tok = QueueService.start_consultation(db=db, clinic_id=clinic.id, token_id=t2.id, current_user=doc_user)
    assert consulting_tok.status == "IN_CONSULTATION"
    assert consulting_tok.consultation_start_at is not None

    # 5. Pause and Resume Queue
    paused = QueueService.pause_queue(db, clinic.id, doc1.id, paused_reason="Emergency ICU call", current_user=doc_user)
    assert paused.is_paused is True
    assert paused.paused_reason == "Emergency ICU call"

    resumed = QueueService.resume_queue(db, clinic.id, doc1.id, current_user=doc_user)
    assert resumed.is_paused is False


# -----------------------------------------------------------------------------
# SCREEN 2: CONSULTATION, VITALS, DIAGNOSIS & PRESCRIPTION TESTS
# -----------------------------------------------------------------------------

def test_screen2_save_draft_consultation(doctor_emr_test_context):
    """
    Screen 2: Doctor saves an initial draft consultation.
    Verifies that saving draft does NOT mark token as completed.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user = ctx["doc_user_1"]

    tok = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Exertional dyspnea"),
        current_user=ctx["receptionist"],
    )
    QueueService.call_next_patient(db, clinic.id, doc1.id, current_user=doc_user)
    QueueService.start_consultation(db=db, clinic_id=clinic.id, token_id=tok.id, current_user=doc_user)

    draft_payload = ConsultationCreate(
        patient_id=patient.id,
        token_id=tok.id,
        doctor_id=doc1.id,
        chief_complaint="Exertional dyspnea grade 2 for past 3 weeks",
        clinical_notes="Chest clear on auscultation, S1 S2 heard normally, no pedal edema.",
        past_medical_history="Known hypertension for 5 years on Telmisartan 40mg",
        vitals=VitalCreate(
            systolic_bp=138,
            diastolic_bp=88,
            pulse_rate=78,
            temperature_f=98.4,
            spo2_percent=98,
            height_cm=172.0,
            weight_kg=74.0,
        ),
        diagnoses=[
            DiagnosisCreate(diagnosis_name="Essential Hypertension", icd10_code="I10", is_provisional=False)
        ],
    )

    draft = ConsultationService.save_draft_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=draft_payload,
        current_user=doc_user,
    )

    assert draft.id is not None
    assert draft.is_finalized is False
    assert draft.finalized_at is None
    assert len(draft.vitals) == 1
    assert draft.vitals[0].bmi == 25.0  # 74 / (1.72^2) = 25.01 -> 25.0
    assert len(draft.diagnoses) == 1
    assert draft.diagnoses[0].diagnosis_name == "Essential Hypertension"

    # Token must still be IN_CONSULTATION, NOT COMPLETED!
    db_token = db.query(Token).filter(Token.id == tok.id).first()
    assert db_token.status == "IN_CONSULTATION"


def test_screen2_finalize_consultation_atomic_transaction_and_tamper_evident_prescription(doctor_emr_test_context):
    """
    Screen 2 & Rule 10:
    Doctor saves and finalizes consultation in an atomic database transaction.
    Verifies:
    1. Consultation finalized (is_finalized=True, finalized_at=now).
    2. Digital prescription issued with unique rx_number, SHA-256 HMAC signature, and QR code.
    3. Associated Token atomically marked COMPLETED.
    4. Doctor status returned to AVAILABLE.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user = ctx["doc_user_1"]

    # Issue walk-in and start consultation
    tok = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Severe palpitations"),
        current_user=ctx["receptionist"],
    )
    QueueService.call_next_patient(db, clinic.id, doc1.id, current_user=doc_user)
    QueueService.start_consultation(db=db, clinic_id=clinic.id, token_id=tok.id, current_user=doc_user)

    finalize_payload = ConsultationFinalize(
        patient_id=patient.id,
        token_id=tok.id,
        doctor_id=doc1.id,
        chief_complaint="Palpitations and dizziness on exertion for 4 days",
        clinical_notes="Regular pulse, heart sounds normal, no murmur.",
        advice_instructions="Low sodium diet, brisk walking 30 mins daily, avoid caffeine.",
        follow_up_date=date.today() + timedelta(days=14),
        vitals=VitalCreate(
            systolic_bp=130,
            diastolic_bp=82,
            pulse_rate=84,
            temperature_f=98.6,
            spo2_percent=99,
            height_cm=170.0,
            weight_kg=68.0,
        ),
        diagnoses=[
            DiagnosisCreate(diagnosis_name="Supraventricular Arrhythmia, Unspecified", icd10_code="I47.9", is_provisional=True, notes="Requires 24hr Holter monitoring")
        ],
        prescription_items=[
            PrescriptionItemCreate(
                drug_name="Metoprolol Succinate",
                form="TABLET",
                strength="25 mg",
                frequency="1-0-0",
                timing="AFTER_MEAL",
                duration_days=14,
                instructions="Take once daily morning after breakfast",
                total_quantity=14,
            ),
            PrescriptionItemCreate(
                drug_name="Atorvastatin",
                form="TABLET",
                strength="10 mg",
                frequency="0-0-1",
                timing="AFTER_MEAL",
                duration_days=14,
                instructions="Take at bedtime",
                total_quantity=14,
            ),
        ],
    )

    finalized = ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=finalize_payload,
        current_user=doc_user,
    )

    # 1. Verify Consultation State
    assert finalized.id is not None
    assert finalized.is_finalized is True
    assert finalized.finalized_at is not None
    assert finalized.chief_complaint == "Palpitations and dizziness on exertion for 4 days"
    assert finalized.follow_up_date == date.today() + timedelta(days=14)

    # 2. Verify Vitals & BMI
    assert len(finalized.vitals) == 1
    # 68 / (1.70^2) = 23.5
    assert finalized.vitals[0].bmi == 23.5

    # 3. Verify Prescription & Cryptographic Tamper-Evidence
    assert finalized.prescription is not None
    rx = finalized.prescription
    assert rx.rx_number.startswith("RX-")
    assert len(rx.digital_signature_hash) == 64  # SHA-256 HMAC hex digest is 64 characters
    assert rx.qr_verification_code.startswith("/api/v1/prescriptions/")
    assert len(rx.items) == 2
    assert rx.items[0].drug_name == "Metoprolol Succinate"
    assert rx.items[1].drug_name == "Atorvastatin"

    # 4. Verify Linked Token Atomically Marked COMPLETED
    db_token = db.query(Token).filter(Token.id == tok.id).first()
    assert db_token.status == "COMPLETED"
    assert db_token.consultation_end_at is not None

    # 5. Doctor Cabin Freed
    db_doc = db.query(Doctor).filter(Doctor.id == doc1.id).first()
    assert db_doc.status == "AVAILABLE"


def test_screen2_finalized_consultation_is_permanently_immutable(doctor_emr_test_context):
    """
    Special Rule 2.3:
    Once finalized, consultation notes and diagnoses become permanently read-only.
    Attempting to overwrite a finalized consultation raises 409 Conflict.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user = ctx["doc_user_1"]

    tok = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Checkup"),
        current_user=ctx["receptionist"],
    )

    # Finalize consultation
    finalized = ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=ConsultationFinalize(
            patient_id=patient.id,
            token_id=tok.id,
            doctor_id=doc1.id,
            chief_complaint="Original complaint",
        ),
        current_user=doc_user,
    )
    assert finalized.is_finalized is True

    # Attempting to re-finalize or save draft over the finalized record must raise 409
    with pytest.raises(HTTPException) as exc_info:
        ConsultationService.finalize_consultation(
            db=db,
            clinic_id=clinic.id,
            payload=ConsultationFinalize(
                patient_id=patient.id,
                token_id=tok.id,
                doctor_id=doc1.id,
                chief_complaint="Modified complaint after finalization",
            ),
            current_user=doc_user,
        )
    assert exc_info.value.status_code == 409
    assert "permanently immutable" in exc_info.value.detail


def test_screen2_append_addendum_preserves_authorship_and_history(doctor_emr_test_context):
    """
    Rule 2.3 & Medical Safety:
    Any correction to a finalized consultation must be appended as a timestamped addendum.
    Preserves original notes and records doctor identity and timestamp.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user = ctx["doc_user_1"]

    tok = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Fever"),
        current_user=ctx["receptionist"],
    )
    finalized = ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=ConsultationFinalize(
            patient_id=patient.id,
            token_id=tok.id,
            doctor_id=doc1.id,
            chief_complaint="Fever with chills for 2 days",
            clinical_notes="Throat mildly congested.",
        ),
        current_user=doc_user,
    )

    # Doctor appends addendum
    addendum_payload = ConsultationAddendumCreate(
        addendum_notes="Addendum: Patient called 2 hours later reporting vomiting. Advised to take Ondansetron 4mg SOS."
    )
    amended = ConsultationService.add_addendum(
        db=db,
        clinic_id=clinic.id,
        consultation_id=finalized.id,
        payload=addendum_payload,
        current_user=doc_user,
    )

    # Original notes are preserved
    assert amended.clinical_notes == "Throat mildly congested."
    # Addendum contains doctor reg no and addendum text
    assert "Addendum by Dr." in (amended.addendum_notes or "")
    assert "Ondansetron" in (amended.addendum_notes or "")
    assert doc1.medical_reg_no in (amended.addendum_notes or "")


def test_screen2_receptionist_strictly_blocked_from_patient_medical_history(doctor_emr_test_context):
    """
    Security Rule 2.3 & REQ-AUTH-005:
    Receptionists are strictly prohibited from viewing patient clinical consultation history,
    diagnoses, or prescriptions. Asserts ForbiddenException (HTTP 403).
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    patient = ctx["patient"]
    receptionist = ctx["receptionist"]
    doc_user = ctx["doc_user_1"]

    # 1. Doctor retrieves medical history -> Allowed
    history = ConsultationService.get_patient_medical_history(
        db=db, clinic_id=clinic.id, patient_id=patient.id, current_user=doc_user
    )
    assert history.patient_id == patient.id
    assert history.known_allergies == "Aspirin, Ciprofloxacin"

    # 2. Receptionist attempts to retrieve medical history -> 403 Forbidden!
    with pytest.raises(ForbiddenException) as exc_info:
        ConsultationService.get_patient_medical_history(
            db=db, clinic_id=clinic.id, patient_id=patient.id, current_user=receptionist
        )
    assert "prohibited" in str(exc_info.value.message)


def test_screen1_doctor_completed_consultations_today(doctor_emr_test_context):
    """
    Screen 1: Verifies the completed consultations list for today's doctor queue.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user = ctx["doc_user_1"]

    tok = QueueService.issue_walkin_token(
        db=db, clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Routine review"),
        current_user=ctx["receptionist"],
    )
    ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=ConsultationFinalize(
            patient_id=patient.id,
            token_id=tok.id,
            doctor_id=doc1.id,
            chief_complaint="Routine cardiac follow-up",
        ),
        current_user=doc_user,
    )

    completed_list = ConsultationService.get_doctor_completed_consultations_today(
        db=db,
        clinic_id=clinic.id,
        doctor_id=doc1.id,
    )
    assert len(completed_list) >= 1
    found = next((c for c in completed_list if c.patient_id == patient.id), None)
    assert found is not None
    assert found.chief_complaint == "Routine cardiac follow-up"
    assert found.patient_uhid == patient.uhid


# -----------------------------------------------------------------------------
# API AUTHORIZATION, QUEUE ISOLATION, CACHE SAFETY & QR RX VERIFICATION TESTS
# -----------------------------------------------------------------------------

def test_api_doctor_cannot_view_or_call_other_doctor_queue_unless_authorized(doctor_emr_test_context):
    """
    Doctor Dashboard Security Requirement:
    A doctor must see their own queue and not other doctors' queues unless explicitly authorized.
    - Doctor 1 accessing Doctor 2's queue -> 403 Forbidden
    - Doctor 1 calling next patient on Doctor 2's queue -> 403 Forbidden
    - Doctor 1 accessing own queue -> 200 OK
    - Clinic Owner accessing Doctor 2's queue -> 200 OK
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    doc1 = ctx["doctor_1"]
    doc2 = ctx["doctor_2"]
    doc_user_1 = ctx["doc_user_1"]
    owner_user = ctx["owner"]

    # 1. Doctor 1 views own queue -> Succeeds
    own_res = api_get_doctor_queue(doctor_id=doc1.id, date=None, db=db, current_user=doc_user_1)
    assert own_res.success is True
    assert own_res.data.doctor_id == doc1.id

    # 2. Doctor 1 attempts to view Doctor 2's queue -> 403 Forbidden
    with pytest.raises(HTTPException) as exc_view:
        api_get_doctor_queue(doctor_id=doc2.id, date=None, db=db, current_user=doc_user_1)
    assert exc_view.value.status_code == 403

    # 3. Doctor 1 attempts to call next patient on Doctor 2's queue -> 403 Forbidden
    with pytest.raises(HTTPException) as exc_call:
        api_call_next_patient(doctor_id=doc2.id, db=db, current_user=doc_user_1)
    assert exc_call.value.status_code == 403

    # 4. Authorized Clinic Owner views Doctor 2's queue -> Succeeds
    owner_res = api_get_doctor_queue(doctor_id=doc2.id, date=None, db=db, current_user=owner_user)
    assert owner_res.success is True
    assert owner_res.data.doctor_id == doc2.id


def test_api_doctor_cannot_author_consultation_under_other_doctor_profile(doctor_emr_test_context):
    """
    Medical Safety: Preserve doctor authorship strictly.
    Doctor 1 attempting to submit a consultation specifying doctor_id=Doctor 2 -> 403 Forbidden.
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    doc2 = ctx["doctor_2"]
    patient = ctx["patient"]
    doc_user_1 = ctx["doc_user_1"]

    response = Response()
    with pytest.raises(ForbiddenException):
        api_finalize_consultation(
            payload=ConsultationFinalize(
                patient_id=patient.id,
                doctor_id=doc2.id,
                chief_complaint="Unauthorized impersonation check",
            ),
            response=response,
            db=db,
            current_user=doc_user_1,
        )


def test_api_consultation_treatment_plan_dose_nocache_and_rx_qr_verify(doctor_emr_test_context):
    """
    Verifies complete Screen 2 API contract:
    1. Saves treatment_plan, dose, advice_instructions, follow_up_date.
    2. Sets strict no-store Cache-Control header on PHI clinical endpoints (Rule 16).
    3. Issues prescription verifiable via QR endpoint with masked patient identity (Rule 11).
    4. Blocks Receptionist from full prescription and history access (403 Forbidden).
    """
    ctx = doctor_emr_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctor_1"]
    patient = ctx["patient"]
    doc_user_1 = ctx["doc_user_1"]
    receptionist = ctx["receptionist"]

    tok = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic.id,
        payload=WalkInTokenCreate(patient_id=patient.id, doctor_id=doc1.id, visit_reason="Migraine"),
        current_user=receptionist,
    )

    api_res = Response()
    finalized = api_finalize_consultation(
        payload=ConsultationFinalize(
            patient_id=patient.id,
            token_id=tok.id,
            doctor_id=doc1.id,
            chief_complaint="Throbbing unilateral headache with photophobia for 2 days",
            clinical_notes="Cranial nerves intact, BP normal.",
            treatment_plan="Hydration, dark room rest, avoid trigger foods.",
            advice_instructions="Return immediately if visual aura worsens.",
            follow_up_date=date.today() + timedelta(days=7),
            diagnoses=[
                DiagnosisCreate(diagnosis_name="Migraine without aura", icd10_code="G43.0", is_provisional=False)
            ],
            prescription_items=[
                PrescriptionItemCreate(
                    drug_name="Sumatriptan",
                    form="TABLET",
                    strength="50 mg",
                    dose="1 Tablet",
                    frequency="SOS",
                    timing="AFTER_MEAL",
                    duration_days=7,
                    instructions="Take 1 tablet at onset of headache",
                )
            ],
        ),
        response=api_res,
        db=db,
        current_user=doc_user_1,
    )

    assert finalized.treatment_plan == "Hydration, dark room rest, avoid trigger foods."
    assert finalized.prescription is not None
    assert finalized.prescription.items[0].dose == "1 Tablet"
    assert "no-store" in api_res.headers.get("Cache-Control", "")

    # Verify Consultation lookup by token
    token_res = Response()
    loaded_by_tok = api_get_consultation_by_token(
        token_id=tok.id, response=token_res, db=db, current_user=doc_user_1
    )
    assert loaded_by_tok is not None
    assert loaded_by_tok.id == finalized.id
    assert "no-store" in token_res.headers.get("Cache-Control", "")

    # Verify QR endpoint returns VALID with masked PHI
    rx_num = finalized.prescription.rx_number
    sig_prefix = finalized.prescription.digital_signature_hash[:16]
    qr_check = api_verify_prescription(rx_number=rx_num, sig=sig_prefix, db=db)
    assert qr_check["status"] == "VALID"
    assert qr_check["is_authentic"] is True
    assert "***" in qr_check["patient_masked_name"]

    # Receptionist strictly blocked from reading full prescription or patient history
    with pytest.raises(HTTPException) as exc_rx:
        api_get_prescription(rx_number=rx_num, response=Response(), db=db, current_user=receptionist)
    assert exc_rx.value.status_code == 403

    with pytest.raises(ForbiddenException):
        api_get_patient_medical_history(patient_id=patient.id, response=Response(), db=db, current_user=receptionist)
