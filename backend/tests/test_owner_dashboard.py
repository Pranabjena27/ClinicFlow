"""
Automated Test Suite for ClinicFlow Owner Dashboard
Verifies:
- Daily, Weekly, and Monthly operational reports calculated strictly from persisted DB records
- Exact distinction between Booked, Checked-in, Completed, Pending, Cancelled, and No-show patients
- Doctor-wise filtering, doctor-wise counts, average waiting time, and average consultation duration
- Permitted CSV/JSON report export + audit logging
- Zero patient PII / PHI / medical diagnosis leakage in management reports
- Role-based access control (403 Forbidden for Receptionist, Doctor, Patient, TV_DISPLAY)
- Screen 2 Settings management: Clinic profile, clinic timings, queue policies, appointment limits,
  language defaults, waiting room settings, notification preferences, and receptionist accounts
"""

import uuid
from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi import Response
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, ConflictException, ForbiddenException
from app.database.session import SessionLocal
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.auth import User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorSpecialty, Specialty
from app.models.emr import Consultation, Diagnosis, Prescription, PrescriptionItem
from app.models.patient import Patient
from app.models.queue import Token, TokenSequence
from app.schemas.emr import ConsultationFinalize, DiagnosisCreate, PrescriptionItemCreate
from app.schemas.owner import (
    ClinicProfileUpdate,
    ClinicSettingsUpdate,
    StaffAccountCreate,
    StaffAccountUpdate,
)
from app.services.consultation_service import ConsultationService
from app.services.owner_service import OwnerService
from app.api.v1.endpoints.owner import (
    export_operational_report as api_export_operational_report,
    get_operational_report as api_get_operational_report,
)
from app.api.deps import RequireRole


@pytest.fixture
def owner_test_context():
    """Creates an isolated clinic with Owner, 2 Doctors, Receptionist, Patient, and TV user."""
    db: Session = SessionLocal()
    unique = uuid.uuid4().hex[:6]

    clinic = Clinic(
        id=str(uuid.uuid4()),
        name=f"Odisha Care Multispecialty {unique}",
        registration_number=f"REG-OWN-{unique}",
        address="Plot 10, Jayadev Vihar, Bhubaneswar",
        phone=f"+916745{unique}",
        email=f"clinic-{unique}@clinicflow.org",
        opening_time="08:30",
        closing_time="20:30",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    owner_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"owner-{unique}@clinicflow.org",
        phone=f"+919700{unique}",
        hashed_password="argon2id$mock",
        full_name="Clinic Owner Patra",
        role="OWNER",
        is_active=True,
    )
    rec_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"rec-{unique}@clinicflow.org",
        phone=f"+919701{unique}",
        hashed_password="argon2id$mock",
        full_name="Receptionist Rita",
        role="RECEPTIONIST",
        is_active=True,
    )
    tv_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"tv-{unique}@clinicflow.org",
        phone=f"+919702{unique}",
        hashed_password="argon2id$mock",
        full_name="Lobby TV",
        role="TV_DISPLAY",
        is_active=True,
    )
    patient_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"pat-{unique}@clinicflow.org",
        phone=f"+919703{unique}",
        hashed_password="argon2id$mock",
        full_name="Patient User",
        role="PATIENT",
        is_active=True,
    )
    db.add_all([owner_user, rec_user, tv_user, patient_user])
    db.flush()

    spec_cardio = Specialty(clinic_id=clinic.id, name="Cardiology", code=f"CRD{unique[:3].upper()}")
    spec_ortho = Specialty(clinic_id=clinic.id, name="Orthopedics", code=f"ORT{unique[:3].upper()}")
    db.add_all([spec_cardio, spec_ortho])
    db.flush()

    doctors = []
    doc_users = []
    for idx, (doc_name, room, spec) in enumerate(
        [
            ("Dr. Rajesh Mohanty", "101", spec_cardio),
            ("Dr. Alok Tripathy", "102", spec_ortho),
        ],
        start=1,
    ):
        du = User(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            email=f"doc{idx}-{unique}@clinicflow.org",
            phone=f"+91971{idx}{unique}",
            hashed_password="argon2id$mock",
            full_name=doc_name,
            role="DOCTOR",
            is_active=True,
        )
        db.add(du)
        db.flush()
        doc = Doctor(
            clinic_id=clinic.id,
            user_id=du.id,
            medical_reg_no=f"MCI-OWN-{idx}-{unique}",
            qualification="MBBS, MD",
            room_number=room,
            consultation_fee=600.0,
            avg_consult_minutes=15,
            status="AVAILABLE",
            is_active=True,
        )
        db.add(doc)
        db.flush()
        db.add(DoctorSpecialty(doctor_id=doc.id, specialty_id=spec.id, is_primary=True))
        doctors.append(doc)
        doc_users.append(du)

    sensitive_phone = f"+919911{unique}"
    patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=f"CF-OWN-{unique[:5].upper()}",
        full_name="Confidential Patient Biswal",
        gender="MALE",
        age_years=45,
        phone=sensitive_phone,
        email=f"biswal-{unique}@clinicflow.org",
        address="Secret Address Lane 42",
        status="ACTIVE",
    )
    db.add(patient)
    db.commit()

    yield {
        "db": db,
        "clinic": clinic,
        "owner": owner_user,
        "receptionist": rec_user,
        "tv_user": tv_user,
        "patient_user": patient_user,
        "doctors": doctors,
        "doc_users": doc_users,
        "patient": patient,
        "sensitive_phone": sensitive_phone,
    }

    db.close()


def _seed_visit(
    db: Session,
    clinic_id: str,
    doctor_id: str,
    patient_id: str,
    seq: TokenSequence,
    token_num: int,
    visit_date: date,
    source: str,
    appt_status: str,
    token_status: str,
    checked_in_at: datetime | None = None,
    called_at: datetime | None = None,
    consult_start: datetime | None = None,
    consult_end: datetime | None = None,
) -> None:
    slot_h = 9 + (token_num // 4)
    slot_m = (token_num % 4) * 15
    appt = Appointment(
        id=str(uuid.uuid4()),
        clinic_id=clinic_id,
        doctor_id=doctor_id,
        patient_id=patient_id,
        appointment_date=visit_date,
        slot_start_time=f"{slot_h:02d}:{slot_m:02d}:00",
        slot_end_time=f"{slot_h:02d}:{(slot_m + 14):02d}:00",
        source=source,
        status=appt_status,
        checked_in_at=checked_in_at,
    )
    db.add(appt)
    db.flush()

    tok = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=seq.id,
        clinic_id=clinic_id,
        doctor_id=doctor_id,
        patient_id=patient_id,
        appointment_id=appt.id,
        token_number=token_num,
        display_token=f"T-{token_num:03d}",
        source=source,
        is_arrived=checked_in_at is not None,
        status=token_status,
        checked_in_at=checked_in_at,
        called_at=called_at,
        consultation_start_at=consult_start,
        consultation_end_at=consult_end,
    )
    db.add(tok)


def test_daily_weekly_monthly_reports_against_known_synthetic_records(owner_test_context):
    """
    Verifies exact arithmetic across Daily, Weekly, and Monthly windows and Doctor filters:
    - Fixed dates in November 2026:
      * target_day = 2026-11-18 (Wednesday)
      * same_week_day = 2026-11-16 (Monday, same ISO week + November)
      * earlier_month_day = 2026-11-04 (same month November, outside Nov 16-22 week)
    """
    ctx = owner_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1, doc2 = ctx["doctors"]
    patient = ctx["patient"]

    target_day = date(2026, 11, 18)
    same_week_day = date(2026, 11, 16)
    earlier_month_day = date(2026, 11, 4)

    seq_d1_target = TokenSequence(clinic_id=clinic.id, doctor_id=doc1.id, sequence_date=target_day, last_assigned_token=5)
    seq_d2_target = TokenSequence(clinic_id=clinic.id, doctor_id=doc2.id, sequence_date=target_day, last_assigned_token=2)
    seq_d1_week = TokenSequence(clinic_id=clinic.id, doctor_id=doc1.id, sequence_date=same_week_day, last_assigned_token=2)
    seq_d2_month = TokenSequence(clinic_id=clinic.id, doctor_id=doc2.id, sequence_date=earlier_month_day, last_assigned_token=1)
    db.add_all([seq_d1_target, seq_d2_target, seq_d1_week, seq_d2_month])
    db.flush()

    base_t = datetime(2026, 11, 18, 4, 0, 0, tzinfo=timezone.utc)

    # Doc 1 on target_day (5 records):
    # 1. ONLINE + CONFIRMED (booked, not arrived)
    _seed_visit(db, clinic.id, doc1.id, patient.id, seq_d1_target, 1, target_day, "ONLINE", "CONFIRMED", "RESERVED")
    # 2. ONLINE + COMPLETED (wait = 10 min, consult = 15 min)
    _seed_visit(
        db, clinic.id, doc1.id, patient.id, seq_d1_target, 2, target_day, "ONLINE", "COMPLETED", "COMPLETED",
        checked_in_at=base_t,
        called_at=base_t + timedelta(minutes=10),
        consult_start=base_t + timedelta(minutes=12),
        consult_end=base_t + timedelta(minutes=27),
    )
    # 3. WALK_IN + CHECKED_IN (waiting)
    _seed_visit(
        db, clinic.id, doc1.id, patient.id, seq_d1_target, 3, target_day, "WALK_IN", "CHECKED_IN", "WAITING",
        checked_in_at=base_t + timedelta(minutes=5),
    )
    # 4. WALK_IN + CANCELLED
    _seed_visit(db, clinic.id, doc1.id, patient.id, seq_d1_target, 4, target_day, "WALK_IN", "CANCELLED", "CANCELLED")
    # 5. ONLINE + NO_SHOW
    _seed_visit(db, clinic.id, doc1.id, patient.id, seq_d1_target, 5, target_day, "ONLINE", "NO_SHOW", "NO_SHOW")

    # Doc 2 on target_day (2 records):
    # 1. ONLINE + COMPLETED (wait = 20 min, consult = 30 min)
    _seed_visit(
        db, clinic.id, doc2.id, patient.id, seq_d2_target, 1, target_day, "ONLINE", "COMPLETED", "COMPLETED",
        checked_in_at=base_t,
        called_at=base_t + timedelta(minutes=20),
        consult_start=base_t + timedelta(minutes=20),
        consult_end=base_t + timedelta(minutes=50),
    )
    # 2. WALK_IN + COMPLETED (wait = 0 min, consult = 15 min)
    _seed_visit(
        db, clinic.id, doc2.id, patient.id, seq_d2_target, 2, target_day, "WALK_IN", "COMPLETED", "COMPLETED",
        checked_in_at=base_t,
        called_at=base_t,
        consult_start=base_t,
        consult_end=base_t + timedelta(minutes=15),
    )

    # Same week Monday (2026-11-16): 2 ONLINE COMPLETED for Doc 1 (wait 5m, 15m; consult 10m, 20m)
    _seed_visit(
        db, clinic.id, doc1.id, patient.id, seq_d1_week, 1, same_week_day, "ONLINE", "COMPLETED", "COMPLETED",
        checked_in_at=base_t - timedelta(days=2),
        called_at=base_t - timedelta(days=2) + timedelta(minutes=5),
        consult_start=base_t - timedelta(days=2) + timedelta(minutes=5),
        consult_end=base_t - timedelta(days=2) + timedelta(minutes=15),
    )
    _seed_visit(
        db, clinic.id, doc1.id, patient.id, seq_d1_week, 2, same_week_day, "WALK_IN", "CANCELLED", "CANCELLED",
    )

    # Earlier in November (2026-11-04): 1 WALK_IN COMPLETED for Doc 2
    _seed_visit(
        db, clinic.id, doc2.id, patient.id, seq_d2_month, 1, earlier_month_day, "WALK_IN", "COMPLETED", "COMPLETED",
        checked_in_at=base_t - timedelta(days=14),
        called_at=base_t - timedelta(days=14) + timedelta(minutes=12),
        consult_start=base_t - timedelta(days=14) + timedelta(minutes=12),
        consult_end=base_t - timedelta(days=14) + timedelta(minutes=24),
    )
    db.commit()

    # 1. Verify DAILY report across whole clinic
    daily = OwnerService.generate_operational_report(
        db=db, clinic_id=clinic.id, period="DAILY", target_date=target_day
    )
    assert daily.start_date == target_day
    assert daily.end_date == target_day
    assert daily.summary.total_appointments == 7
    assert daily.summary.online_appointments == 4
    assert daily.summary.walkin_patients == 3
    assert daily.summary.booked_count == 1
    assert daily.summary.total_checked_in == 4       # 1 CHECKED_IN + 3 COMPLETED
    assert daily.summary.active_checked_in == 1
    assert daily.summary.completed_consultations == 3
    assert daily.summary.pending_patients == 2       # 1 CONFIRMED + 1 CHECKED_IN
    assert daily.summary.cancelled_appointments == 1
    assert daily.summary.no_show_patients == 1
    # Average wait: (10 + 20 + 0) / 3 = 10.0 min
    assert daily.avg_waiting_minutes == 10.0
    assert daily.wait_sample_count == 3
    # Average consultation duration: (15 + 30 + 15) / 3 = 20.0 min
    assert daily.avg_consultation_minutes == 20.0
    assert daily.consultation_sample_count == 3
    assert len(daily.doctor_breakdown) == 2

    # Verify Doctor-wise rows in Daily report
    row_d1 = next(r for r in daily.doctor_breakdown if r.doctor_id == doc1.id)
    assert row_d1.total_appointments == 5
    assert row_d1.online_appointments == 3
    assert row_d1.walkin_patients == 2
    assert row_d1.completed_consultations == 1
    assert row_d1.avg_waiting_minutes == 10.0
    assert row_d1.avg_consultation_minutes == 15.0

    row_d2 = next(r for r in daily.doctor_breakdown if r.doctor_id == doc2.id)
    assert row_d2.total_appointments == 2
    assert row_d2.completed_consultations == 2
    assert row_d2.avg_waiting_minutes == 10.0      # (20 + 0)/2
    assert row_d2.avg_consultation_minutes == 22.5  # (30 + 15)/2

    # 2. Verify Doctor Filter on DAILY report
    daily_doc1 = OwnerService.generate_operational_report(
        db=db, clinic_id=clinic.id, period="DAILY", target_date=target_day, doctor_id=doc1.id
    )
    assert daily_doc1.summary.total_appointments == 5
    assert daily_doc1.avg_waiting_minutes == 10.0
    assert daily_doc1.avg_consultation_minutes == 15.0
    assert len(daily_doc1.doctor_breakdown) == 1

    # 3. Verify WEEKLY report (Nov 16 -> Nov 22: 7 + 2 = 9 total, excludes Nov 4)
    weekly = OwnerService.generate_operational_report(
        db=db, clinic_id=clinic.id, period="WEEKLY", target_date=target_day
    )
    assert weekly.start_date == date(2026, 11, 16)
    assert weekly.end_date == date(2026, 11, 22)
    assert weekly.summary.total_appointments == 9
    assert weekly.summary.online_appointments == 5
    assert weekly.summary.walkin_patients == 4
    assert weekly.summary.completed_consultations == 4
    assert weekly.summary.cancelled_appointments == 2
    assert len(weekly.daily_breakdown) == 7

    # 4. Verify MONTHLY report (Nov 1 -> Nov 30: includes Nov 4 -> 10 total)
    monthly = OwnerService.generate_operational_report(
        db=db, clinic_id=clinic.id, period="MONTHLY", target_date=target_day
    )
    assert monthly.start_date == date(2026, 11, 1)
    assert monthly.end_date == date(2026, 11, 30)
    assert monthly.summary.total_appointments == 10
    assert monthly.summary.completed_consultations == 5
    assert len(monthly.daily_breakdown) == 30


def test_report_privacy_and_rbac_enforcement(owner_test_context):
    """
    Verifies:
    - Management reports & CSV exports never expose patient identities, phones, diagnoses, or prescriptions.
    - Non-owner roles (RECEPTIONIST, DOCTOR, PATIENT, TV_DISPLAY) receive 403 Forbidden.
    - CSV Export records an immutable audit_logs entry.
    """
    ctx = owner_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    doc1 = ctx["doctors"][0]
    doc_user_1 = ctx["doc_users"][0]
    patient = ctx["patient"]
    owner = ctx["owner"]

    seq = TokenSequence(clinic_id=clinic.id, doctor_id=doc1.id, sequence_date=date(2026, 11, 20), last_assigned_token=1)
    db.add(seq)
    db.flush()
    appt = Appointment(
        clinic_id=clinic.id,
        doctor_id=doc1.id,
        patient_id=patient.id,
        appointment_date=date(2026, 11, 20),
        slot_start_time="10:00:00",
        slot_end_time="10:15:00",
        source="WALK_IN",
        status="CHECKED_IN",
        checked_in_at=datetime.now(timezone.utc),
    )
    db.add(appt)
    db.flush()
    tok = Token(
        token_sequence_id=seq.id,
        clinic_id=clinic.id,
        doctor_id=doc1.id,
        patient_id=patient.id,
        appointment_id=appt.id,
        token_number=1,
        display_token="CRD-001",
        source="WALK_IN",
        is_arrived=True,
        status="IN_CONSULTATION",
        checked_in_at=datetime.now(timezone.utc),
        consultation_start_at=datetime.now(timezone.utc),
    )
    db.add(tok)
    db.commit()

    ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic.id,
        payload=ConsultationFinalize(
            patient_id=patient.id,
            doctor_id=doc1.id,
            token_id=tok.id,
            chief_complaint="Severe Abdominal Pain",
            clinical_notes="Sensitive physical exam findings",
            diagnoses=[DiagnosisCreate(diagnosis_name="Acute Pancreatitis", icd10_code="K85.9", is_provisional=False)],
            prescription_items=[
                PrescriptionItemCreate(
                    drug_name="Morphine Sulfate",
                    form="TABLET",
                    strength="10 mg",
                    dose="1 Tablet",
                    frequency="0-0-1",
                    timing="AFTER_MEAL",
                    duration_days=5,
                )
            ],
        ),
        current_user=doc_user_1,
    )

    report_res = api_get_operational_report(
        response=Response(),
        period="DAILY",
        target_date=date(2026, 11, 20),
        doctor_id=None,
        db=db,
        current_user=owner,
    )
    report_json = report_res.model_dump_json()

    # Strictly ZERO medical / PII leakage
    for forbidden_str in (
        patient.full_name,
        ctx["sensitive_phone"],
        "Acute Pancreatitis",
        "K85.9",
        "Morphine Sulfate",
        "Severe Abdominal Pain",
    ):
        assert forbidden_str not in report_json

    # Permitted CSV Export & Audit Log check
    csv_resp = api_export_operational_report(
        request=None,
        period="DAILY",
        target_date=date(2026, 11, 20),
        doctor_id=None,
        export_format="csv",
        db=db,
        current_user=owner,
    )
    csv_text = csv_resp.body.decode("utf-8")
    assert "ClinicFlow Operational Management Report" in csv_text
    assert doc1.name in csv_text
    assert "Acute Pancreatitis" not in csv_text
    assert patient.full_name not in csv_text

    audit_row = (
        db.query(AuditLog)
        .filter(AuditLog.clinic_id == clinic.id, AuditLog.action == "OWNER_REPORT_EXPORTED")
        .first()
    )
    assert audit_row is not None

    # Enforce RBAC: Receptionist, Doctor, TV Display, and Patient cannot pass RequireRole
    owner_guard = RequireRole("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN")
    for non_owner_key in ("receptionist", "doc_users", "tv_user", "patient_user"):
        actor = ctx[non_owner_key][0] if non_owner_key == "doc_users" else ctx[non_owner_key]
        with pytest.raises(ForbiddenException):
            owner_guard(current_user=actor)


def test_owner_settings_clinic_profile_timings_and_receptionist_accounts(owner_test_context):
    """
    Verifies Screen 2 settings management:
    - Clinic Profile & Timings updates (+ invalid closing <= opening rejection)
    - Queue policies, appointment limits, language defaults, waiting room & notification preferences
    - Receptionist account creation, edit, activation/deactivation
    """
    ctx = owner_test_context
    db: Session = ctx["db"]
    clinic = ctx["clinic"]
    owner = ctx["owner"]

    # 1. Update Clinic Profile & Timings
    updated_profile = OwnerService.update_clinic_profile(
        db=db,
        clinic_id=clinic.id,
        payload=ClinicProfileUpdate(
            name="Kalinga Apex Clinic",
            opening_time="08:00",
            closing_time="21:00",
            working_days=["MON", "TUE", "WED", "THU", "FRI"],
        ),
        current_user=owner,
    )
    assert updated_profile.name == "Kalinga Apex Clinic"
    assert updated_profile.opening_time == "08:00"
    assert updated_profile.closing_time == "21:00"
    assert updated_profile.working_days == ["MON", "TUE", "WED", "THU", "FRI"]

    # Reject closing_time <= opening_time
    with pytest.raises(BadRequestException):
        OwnerService.update_clinic_profile(
            db=db,
            clinic_id=clinic.id,
            payload=ClinicProfileUpdate(opening_time="18:00", closing_time="09:00"),
            current_user=owner,
        )

    # 2. Update Operational Settings (Queue policies, Appointment limits, Languages, Waiting Room, Notifications)
    updated_settings = OwnerService.update_clinic_settings(
        db=db,
        clinic_id=clinic.id,
        payload=ClinicSettingsUpdate(
            daily_walkin_cutoff_time="19:30",
            online_appointment_grace_minutes=30,
            default_queue_ordering_policy="FIFO_STRICT",
            skipped_patient_return_policy="END_OF_QUEUE",
            max_advance_booking_days=21,
            default_online_slots_per_shift=16,
            default_walkin_slots_per_shift=25,
            allow_same_day_online_booking=False,
            max_appointments_per_patient_per_day=3,
            default_language="or",
            supported_languages=["en", "hi", "or"],
            enable_audio_chime=True,
            audio_languages=["or", "en"],
            waiting_room_refresh_seconds=10,
            waiting_room_show_next_count=3,
            waiting_room_mask_patient_names=True,
            notify_sms_enabled=True,
            notify_whatsapp_enabled=True,
            notify_email_enabled=False,
            notify_on_appointment_confirm=True,
            notify_on_token_issued=True,
            notify_near_turn_threshold=2,
        ),
        current_user=owner,
    )
    assert updated_settings.default_queue_ordering_policy == "FIFO_STRICT"
    assert updated_settings.max_advance_booking_days == 21
    assert updated_settings.default_language == "or"
    assert updated_settings.notify_whatsapp_enabled is True
    assert updated_settings.notify_near_turn_threshold == 2

    full_bundle = OwnerService.get_full_settings(db=db, clinic_id=clinic.id)
    assert full_bundle.clinic_profile.name == "Kalinga Apex Clinic"
    assert full_bundle.settings.allow_same_day_online_booking is False

    # 3. Create, Update, and Deactivate Receptionist Account
    unique_phone = f"+919555{uuid.uuid4().hex[:6]}"
    created_rec = OwnerService.create_staff_account(
        db=db,
        clinic_id=clinic.id,
        payload=StaffAccountCreate(
            full_name="Meena Frontdesk",
            phone=unique_phone,
            email=f"meena-{uuid.uuid4().hex[:4]}@clinicflow.org",
            password="StrongPassword!123",
            role="RECEPTIONIST",
        ),
        current_user=owner,
    )
    assert created_rec.role == "RECEPTIONIST"
    assert created_rec.is_active is True

    staff_list = OwnerService.list_staff_accounts(db=db, clinic_id=clinic.id, role_filter="RECEPTIONIST")
    assert any(s.id == created_rec.id for s in staff_list)

    toggled = OwnerService.update_staff_account(
        db=db,
        clinic_id=clinic.id,
        user_id=created_rec.id,
        payload=StaffAccountUpdate(full_name="Meena Senior Frontdesk", is_active=False),
        current_user=owner,
    )
    assert toggled.full_name == "Meena Senior Frontdesk"
    assert toggled.is_active is False

    # Prevent owner self-deactivation
    with pytest.raises(ConflictException):
        OwnerService.update_staff_account(
            db=db,
            clinic_id=clinic.id,
            user_id=owner.id,
            payload=StaffAccountUpdate(is_active=False),
            current_user=owner,
        )
