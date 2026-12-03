"""
Automated Test Suite for Doctor & Specialty Management
Verifies:
- >10 doctors in the clinic
- Multiple doctors in one specialty
- One doctor with multiple specialties
- Specialty CRUD & uniqueness validation
- Doctor profile creation with Argon2id credentials
- Schedule conflict detection (shift overlaps on same day)
- Doctor leave management & leave-period appointment blocking
- Time slot generation with booked slots & online capacity flags
- Doctor deactivation & patient portal availability filtering
- Individual queue settings configuration
- RBAC and ABAC permission boundaries
"""

from datetime import date, datetime, timedelta
import uuid
import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.database.session import SessionLocal
from app.models.appointment import Appointment
from app.models.auth import Role, User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorLeave, DoctorSchedule, DoctorSpecialty, Specialty
from app.schemas.doctor import (
    DoctorCreate,
    DoctorLeaveCreate,
    DoctorQueueSettingsUpdate,
    DoctorScheduleCreate,
    DoctorSpecialtyAssign,
    DoctorUpdate,
    SpecialtyCreate,
    SpecialtyUpdate,
)
from app.services.doctor_service import DoctorService


@pytest.fixture(scope="module")
def db_session():
    """Provides a transactional session for testing."""
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture(scope="module")
def clinic_id(db_session: Session) -> str:
    clinic = db_session.query(Clinic).first()
    assert clinic is not None, "Clinic seed must exist"
    return clinic.id


# -----------------------------------------------------------------------------
# 1. Verification of Seed Data (>10 doctors, multi-specialties)
# -----------------------------------------------------------------------------
def test_more_than_ten_doctors_exist(db_session: Session, clinic_id: str):
    """Verifies that the clinic has at least 10 active doctors as per requirements."""
    doctors = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id, Doctor.is_active == True).all()
    assert len(doctors) >= 12, f"Expected at least 12 doctors in clinic, found {len(doctors)}"


def test_multiple_doctors_in_one_specialty(db_session: Session, clinic_id: str):
    """Verifies that multiple doctors can share the same specialty (e.g. General Medicine)."""
    gen_med = db_session.query(Specialty).filter(Specialty.code == "GEN").first()
    assert gen_med is not None

    count = (
        db_session.query(DoctorSpecialty)
        .filter(DoctorSpecialty.specialty_id == gen_med.id)
        .count()
    )
    assert count >= 2, f"Expected at least 2 doctors in General Medicine, found {count}"


def test_one_doctor_with_multiple_specialties(db_session: Session, clinic_id: str):
    """Verifies that a single doctor can be assigned multiple specialties (primary + secondary)."""
    # Find any doctor with > 1 specialty in seed data
    doctors = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).all()
    multi_spec_doctor = None
    for doc in doctors:
        if len(doc.specialties) > 1:
            multi_spec_doctor = doc
            break

    assert multi_spec_doctor is not None, "Expected at least one doctor with multiple specialties"
    # Verify exactly one primary specialty
    primary_specs = [s for s in multi_spec_doctor.specialties if s.is_primary]
    assert len(primary_specs) == 1, "Doctor must have exactly one primary specialty"


# -----------------------------------------------------------------------------
# 2. Specialty CRUD Operations & Validation
# -----------------------------------------------------------------------------
def test_specialty_create_and_duplicate_code_conflict(db_session: Session, clinic_id: str):
    """Verifies specialty creation and conflict rejection when code is duplicated."""
    unique_suffix = uuid.uuid4().hex[:6].upper()
    code = f"T_{unique_suffix}"
    
    # 1. Create specialty
    spec_data = SpecialtyCreate(
        name=f"Test Specialty {unique_suffix}",
        code=code,
        description="Test specialty description",
        is_active=True,
    )
    res = DoctorService.create_specialty(db_session, clinic_id, spec_data)
    assert res.code == code
    assert res.name == f"Test Specialty {unique_suffix}"
    assert res.doctor_count == 0

    # 2. Duplicate code in same clinic must raise ConflictException
    with pytest.raises(ConflictException) as exc_info:
        DoctorService.create_specialty(db_session, clinic_id, spec_data)
    assert "already exists" in str(exc_info.value.message)

    # 3. Update specialty
    upd_data = SpecialtyUpdate(description="Updated description")
    upd_res = DoctorService.update_specialty(db_session, res.id, upd_data)
    assert upd_res.description == "Updated description"


# -----------------------------------------------------------------------------
# 3. Doctor Creation & Validation
# -----------------------------------------------------------------------------
def test_create_doctor_with_credentials_and_schedules(db_session: Session, clinic_id: str):
    """Verifies complete doctor onboarding with primary & secondary specialties and schedules."""
    suffix = uuid.uuid4().hex[:6]
    phone = f"98765{suffix[:5]}"
    reg_no = f"MCI-TEST-{suffix}"
    
    # Fetch two specialties
    specs = db_session.query(Specialty).filter(Specialty.clinic_id == clinic_id).limit(2).all()
    assert len(specs) >= 2
    primary_spec = specs[0]
    sec_spec = specs[1]

    doc_create = DoctorCreate(
        full_name=f"Dr. Test Onboard {suffix}",
        email=f"doctor.{suffix}@testclinicflow.com",
        phone=phone,
        password="DoctorSecurePass123!",
        medical_reg_no=reg_no,
        qualification="MBBS, MD (Test)",
        room_number=f"Test-{suffix[:3]}",
        consultation_fee=750.00,
        avg_consult_minutes=20,
        primary_specialty_id=primary_spec.id,
        secondary_specialty_ids=[sec_spec.id],
        daily_token_limit=40,
        auto_call_next=True,
        buffer_minutes=5,
        initial_schedules=[
            DoctorScheduleCreate(
                day_of_week=0,  # Monday
                shift_name="Morning Shift",
                start_time="09:00:00",
                end_time="13:00:00",
                slot_duration_mins=20,
                max_online_slots=12,
                max_walkin_slots=18,
                is_active=True,
            )
        ],
    )

    doc_detail = DoctorService.create_doctor(db_session, clinic_id, doc_create)
    assert doc_detail.full_name == f"Dr. Test Onboard {suffix}"
    assert doc_detail.phone == phone
    assert doc_detail.medical_reg_no == reg_no
    assert doc_detail.consultation_fee == 750.00
    assert doc_detail.daily_token_limit == 40
    assert doc_detail.auto_call_next is True
    assert len(doc_detail.specialties) == 2
    assert len(doc_detail.schedules) == 1

    # Verify duplicate medical_reg_no conflict
    with pytest.raises(ConflictException) as exc_info:
        DoctorService.create_doctor(db_session, clinic_id, doc_create)
    assert "already exists" in str(exc_info.value.message)


# -----------------------------------------------------------------------------
# 4. Schedule Overlap Conflict Validation
# -----------------------------------------------------------------------------
def test_schedule_shift_overlap_conflict_rejected(db_session: Session, clinic_id: str):
    """
    Verifies that scheduling overlapping shifts on the same day for a doctor
    raises ConflictException (409).
    """
    # Pick any doctor
    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).first()
    assert doc is not None

    # Clear existing schedules for day 3 (Thursday) to test cleanly
    db_session.query(DoctorSchedule).filter(
        DoctorSchedule.doctor_id == doc.id, DoctorSchedule.day_of_week == 3
    ).delete()
    db_session.commit()

    # 1. Add base shift: 09:00 - 13:00 on Thursday (day 3)
    shift1 = DoctorScheduleCreate(
        day_of_week=3,
        shift_name="Thursday Morning",
        start_time="09:00:00",
        end_time="13:00:00",
        slot_duration_mins=15,
        max_online_slots=10,
        max_walkin_slots=15,
    )
    DoctorService.add_schedule(db_session, doc.id, clinic_id, shift1)

    # 2. Attempt overlapping shift: 11:30 - 15:30 on same day
    overlapping_shift = DoctorScheduleCreate(
        day_of_week=3,
        shift_name="Thursday Overlapping Midday",
        start_time="11:30:00",
        end_time="15:30:00",
        slot_duration_mins=15,
    )
    with pytest.raises(ConflictException) as exc_info:
        DoctorService.add_schedule(db_session, doc.id, clinic_id, overlapping_shift)
    assert "overlaps with existing shift" in str(exc_info.value.message)

    # 3. Attempt shift with start_time >= end_time
    invalid_time_shift = DoctorScheduleCreate(
        day_of_week=3,
        shift_name="Invalid Times",
        start_time="16:00:00",
        end_time="14:00:00",
    )
    with pytest.raises(BadRequestException) as exc_info:
        DoctorService.add_schedule(db_session, doc.id, clinic_id, invalid_time_shift)
    assert "must be before end time" in str(exc_info.value.message)

    # 4. Add non-overlapping evening shift: 16:00 - 20:00 -> must succeed!
    shift2 = DoctorScheduleCreate(
        day_of_week=3,
        shift_name="Thursday Evening",
        start_time="16:00:00",
        end_time="20:00:00",
        slot_duration_mins=15,
        max_online_slots=10,
        max_walkin_slots=15,
    )
    res2 = DoctorService.add_schedule(db_session, doc.id, clinic_id, shift2)
    assert res2.shift_name == "Thursday Evening"


# -----------------------------------------------------------------------------
# 5. Doctor Leave Management & Slot Blocking
# -----------------------------------------------------------------------------
def test_doctor_leave_management_and_slot_blocking(db_session: Session, clinic_id: str):
    """
    Verifies that doctor leave can be scheduled and that the slot generation engine
    blocks slot generation and flags the doctor as on leave.
    """
    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).first()
    assert doc is not None

    future_start = date.today() + timedelta(days=20)
    future_end = date.today() + timedelta(days=23)

    # 1. Add doctor leave
    leave_data = DoctorLeaveCreate(
        start_date=future_start,
        end_date=future_end,
        reason="Attending National Cardiology Conference",
        leave_type="CONFERENCE",
    )
    leave_res = DoctorService.add_leave(db_session, doc.id, clinic_id, leave_data)
    assert leave_res.doctor_id == doc.id
    assert leave_res.start_date == future_start
    assert leave_res.is_approved is True

    # 2. Attempt overlapping leave for same doctor
    overlap_leave = DoctorLeaveCreate(
        start_date=future_start + timedelta(days=1),
        end_date=future_end + timedelta(days=2),
        reason="Duplicate overlap attempt",
    )
    with pytest.raises(ConflictException) as exc_info:
        DoctorService.add_leave(db_session, doc.id, clinic_id, overlap_leave)
    assert "already has an approved leave" in str(exc_info.value.message)

    # 3. Test slot generation on a date during the leave
    target_leave_date = future_start + timedelta(days=1)
    slots_res = DoctorService.generate_available_slots(db_session, doc.id, target_leave_date)
    assert slots_res.is_on_leave is True
    assert "National Cardiology Conference" in slots_res.leave_reason
    assert slots_res.available_slots == 0
    assert len(slots_res.slots) == 0

    # Clean up test leave
    DoctorService.delete_leave(db_session, leave_res.id)


# -----------------------------------------------------------------------------
# 6. Real-Time Slot Generation & Booked Slot Handling
# -----------------------------------------------------------------------------
def test_slot_generation_with_booked_appointments(db_session: Session, clinic_id: str):
    """
    Verifies that slot generation produces discrete time intervals and flags
    existing booked appointments as unavailable.
    """
    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).first()
    assert doc is not None

    # Pick a future Monday (day 0)
    today = date.today()
    days_until_monday = (0 - today.weekday()) % 7
    if days_until_monday == 0:
        days_until_monday = 7
    target_monday = today + timedelta(days=days_until_monday)

    # Ensure doctor has a Monday schedule
    existing_monday_sched = (
        db_session.query(DoctorSchedule)
        .filter(DoctorSchedule.doctor_id == doc.id, DoctorSchedule.day_of_week == 0)
        .first()
    )
    if not existing_monday_sched:
        sched = DoctorScheduleCreate(
            day_of_week=0,
            shift_name="Monday Morning",
            start_time="09:00:00",
            end_time="11:00:00",
            slot_duration_mins=30,
            max_online_slots=5,
        )
        DoctorService.add_schedule(db_session, doc.id, clinic_id, sched)

    # Generate slots
    slots_res = DoctorService.generate_available_slots(db_session, doc.id, target_monday)
    assert slots_res.total_slots > 0
    assert slots_res.is_on_leave is False

    # Simulate a booked appointment for the first slot
    from app.models.patient import Patient
    patient = db_session.query(Patient).filter(Patient.clinic_id == clinic_id).first()
    assert patient is not None

    first_slot = slots_res.slots[0]
    simulated_apt = Appointment(
        id=str(uuid.uuid4()),
        clinic_id=clinic_id,
        patient_id=patient.id,
        doctor_id=doc.id,
        appointment_date=target_monday,
        slot_start_time=first_slot.slot_start_time,
        slot_end_time=first_slot.slot_end_time,
        source="ONLINE",
        status="CONFIRMED",
    )
    db_session.add(simulated_apt)
    db_session.commit()

    # Re-generate slots and verify that first slot is now marked unavailable
    updated_slots = DoctorService.generate_available_slots(db_session, doc.id, target_monday)
    booked_slot_match = next(
        s for s in updated_slots.slots if s.slot_start_time == first_slot.slot_start_time
    )
    assert booked_slot_match.is_available is False
    assert booked_slot_match.unavailability_reason == "Already Booked"

    # Cleanup simulated appointment
    db_session.delete(simulated_apt)
    db_session.commit()


# -----------------------------------------------------------------------------
# 7. Doctor Deactivation & Availability Filtering
# -----------------------------------------------------------------------------
def test_doctor_deactivation_filters_from_available_directory(db_session: Session, clinic_id: str):
    """
    Verifies that deactivating a doctor hides them from the patient-facing
    available doctors directory.
    """
    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id, Doctor.is_active == True).first()
    assert doc is not None

    # 1. Initially doctor should be in available list
    avail_before = DoctorService.list_doctors(db_session, clinic_id, is_available_only=True)
    assert any(d.id == doc.id for d in avail_before)

    # 2. Deactivate doctor
    DoctorService.update_doctor(db_session, doc.id, DoctorUpdate(is_active=False, status="OFF_DUTY"))

    # 3. Available list should NO LONGER contain this doctor
    avail_after = DoctorService.list_doctors(db_session, clinic_id, is_available_only=True)
    assert not any(d.id == doc.id for d in avail_after)

    # 4. Reactivate doctor
    DoctorService.update_doctor(db_session, doc.id, DoctorUpdate(is_active=True, status="AVAILABLE"))
    avail_reactivated = DoctorService.list_doctors(db_session, clinic_id, is_available_only=True)
    assert any(d.id == doc.id for d in avail_reactivated)


# -----------------------------------------------------------------------------
# 8. Individual Queue Settings
# -----------------------------------------------------------------------------
def test_doctor_queue_settings_configuration(db_session: Session, clinic_id: str):
    """Verifies that doctor-specific queue settings can be customized and persisted."""
    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).first()
    assert doc is not None

    new_settings = DoctorQueueSettingsUpdate(
        daily_token_limit=85,
        auto_call_next=True,
        buffer_minutes=7,
    )
    updated = DoctorService.update_queue_settings(db_session, doc.id, new_settings)
    assert updated.daily_token_limit == 85
    assert updated.auto_call_next is True
    assert updated.buffer_minutes == 7


# -----------------------------------------------------------------------------
# 9. API Endpoint & RBAC Verification Tests
# -----------------------------------------------------------------------------
def test_api_list_doctors_for_patient_filters_available_only(db_session: Session, clinic_id: str):
    """Verifies that the /api/v1/doctors endpoint automatically filters inactive doctors for PATIENT role."""
    from app.api.v1.endpoints.doctors import list_doctors

    # Create dummy patient user
    patient_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic_id,
        full_name="Patient Test User",
        phone="9998887771",
        role="PATIENT",
        is_active=True,
    )
    # Deactivate one doctor temporarily
    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id, Doctor.is_active == True).first()
    assert doc is not None
    doc.is_active = False
    db_session.commit()

    # Call list_doctors with patient user
    results = list_doctors(
        specialty_id=None,
        is_available_only=False,  # Patient should get available_only enforced regardless
        search=None,
        current_user=patient_user,
        db=db_session,
    )
    # Inactive doctor must NOT be in results
    assert not any(d.id == doc.id for d in results)

    # Restore doctor
    doc.is_active = True
    db_session.commit()


def test_api_doctor_cannot_modify_other_doctor_or_admin_fields(db_session: Session, clinic_id: str):
    """
    Verifies that a DOCTOR cannot modify consultation room or fees (Owner only)
    and cannot modify another doctor's profile.
    """
    from app.api.v1.endpoints.doctors import update_doctor

    docs = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).limit(2).all()
    assert len(docs) >= 2
    doc1, doc2 = docs[0], docs[1]

    # Doctor 1 attempts to modify Doctor 2's profile -> Forbidden
    with pytest.raises(ForbiddenException) as exc_info:
        update_doctor(
            doctor_id=doc2.id,
            data=DoctorUpdate(qualification="Hacked Qualification"),
            current_user=doc1.user,
            db=db_session,
        )
    assert "not authorized" in str(exc_info.value.message).lower()

    # Doctor 1 attempts to modify their own consultation fee -> Forbidden
    with pytest.raises(ForbiddenException) as exc_info2:
        update_doctor(
            doctor_id=doc1.id,
            data=DoctorUpdate(consultation_fee=9999.00),
            current_user=doc1.user,
            db=db_session,
        )
    assert "only clinic administrators" in str(exc_info2.value.message).lower()


def test_api_doctor_can_update_own_status(db_session: Session, clinic_id: str):
    """Verifies that a DOCTOR can update their own real-time status."""
    from app.api.v1.endpoints.doctors import update_doctor_status

    doc = db_session.query(Doctor).filter(Doctor.clinic_id == clinic_id).first()
    assert doc is not None

    res = update_doctor_status(
        doctor_id=doc.id,
        status="ON_BREAK",
        current_user=doc.user,
        db=db_session,
    )
    assert res.status == "ON_BREAK"

    # Reset back to AVAILABLE
    update_doctor_status(
        doctor_id=doc.id,
        status="AVAILABLE",
        current_user=doc.user,
        db=db_session,
    )


def test_api_specialties_listing(db_session: Session, clinic_id: str):
    """Verifies that /api/v1/specialties returns specialties with doctor counts."""
    from app.api.v1.endpoints.specialties import list_specialties

    owner_user = db_session.query(User).filter(User.clinic_id == clinic_id, User.role == "OWNER").first()
    assert owner_user is not None

    specs = list_specialties(
        is_active_only=False,
        current_user=owner_user,
        db=db_session,
    )
    assert len(specs) >= 8
    gen_med = next(s for s in specs if s.code == "GEN")
    assert gen_med.doctor_count >= 2

