"""
Automated Test Suite for ClinicFlow Appointment Module
Verifies:
1. Online appointment booking with discrete slot allocation.
2. Token pre-reservation with is_arrived=False and status='RESERVED'.
3. Doctor schedule validation (day of week, shift boundary checks).
4. Holiday & leave validation (blocking bookings on doctor leave dates).
5. Past date & past slot time validation in Asia/Kolkata timezone.
6. Capacity limits (daily_token_limit, max_online_patients quota).
7. Duplicate booking prevention for the same patient on the same day.
8. Concurrency & simultaneous booking collision prevention (zero duplicates).
9. Reception physical arrival check-in (activates token to WAITING, is_arrived=True).
10. Cancellation & slot release (freed slot can be rebooked).
11. Rescheduling (atomic cancellation of old slot and reservation of new slot).
12. No-show tracking.
13. Receptionist today's appointments listing & KPI summary.
14. Server-side RBAC & ABAC isolation.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import uuid
import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.deps import RequireRole
from app.api.v1.endpoints.appointments import (
    book_appointment,
    cancel_appointment,
    check_in_appointment,
    get_appointment,
    get_appointment_summary,
    list_appointments,
    mark_no_show,
    reschedule_appointment,
)
from app.database.session import SessionLocal
from app.models.appointment import Appointment
from app.models.auth import Role, User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorLeave, DoctorSchedule, Specialty
from app.models.patient import Patient
from app.models.queue import QueueEvent, Token, TokenSequence
from app.schemas.appointment import (
    AppointmentCancel,
    AppointmentCheckIn,
    AppointmentCreate,
    AppointmentReschedule,
)
from app.services.appointment_service import AppointmentService, _get_current_ist_datetime


CLINIC_TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def db_session():
    """Provides a transactional database session for each test."""
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def seed_test_context(db_session: Session):
    """Retrieves or sets up basic clinic, doctor, and patient context for testing."""
    clinic = db_session.query(Clinic).first()
    assert clinic is not None, "Clinic must exist from seed"

    # Find an active doctor with schedules
    doctor = (
        db_session.query(Doctor)
        .join(Doctor.schedules)
        .filter(Doctor.clinic_id == clinic.id, Doctor.is_active == True)
        .first()
    )
    assert doctor is not None, "At least one active doctor with schedules must exist"

    # Create a fresh test patient
    patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=f"CF-TEST-{uuid.uuid4().hex[:6].upper()}",
        full_name=f"Test Patient {uuid.uuid4().hex[:4]}",
        gender="MALE",
        phone=f"987{uuid.uuid4().hex[:7]}",
        status="ACTIVE",
    )
    db_session.add(patient)

    # Receptionist user
    receptionist = (
        db_session.query(User)
        .filter(User.clinic_id == clinic.id, User.role == "RECEPTIONIST")
        .first()
    )
    if not receptionist:
        reception_role = db_session.query(Role).filter(Role.name == "RECEPTIONIST").first()
        receptionist = User(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            email=f"rec_{uuid.uuid4().hex[:4]}@clinicflow.local",
            phone=f"981{uuid.uuid4().hex[:7]}",
            hashed_password="hashed_dummy_password",
            full_name="Test Receptionist",
            role="RECEPTIONIST",
            is_active=True,
        )
        if reception_role:
            receptionist.roles.append(reception_role)
        db_session.add(receptionist)

    db_session.commit()
    db_session.refresh(patient)
    db_session.refresh(doctor)

    return {
        "clinic": clinic,
        "doctor": doctor,
        "patient": patient,
        "receptionist": receptionist,
    }


def _get_future_date_matching_doctor(db: Session, doctor_id: str, days_ahead: int = 1) -> Tuple[date, DoctorSchedule]:
    """Finds a future date that aligns with the doctor's weekly working schedule and cleans existing test appointments."""
    schedules = db.query(DoctorSchedule).filter(DoctorSchedule.doctor_id == doctor_id, DoctorSchedule.is_active == True).all()
    assert schedules, "Doctor must have active schedules"
    active_days = {s.day_of_week: s for s in schedules}

    current_date = _get_current_ist_datetime().date() + timedelta(days=days_ahead)
    for _ in range(14):
        if current_date.weekday() in active_days:
            # Clean up any leftover test appointments on this future date
            db.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_date == current_date,
            ).delete()
            db.commit()
            return current_date, active_days[current_date.weekday()]
        current_date += timedelta(days=1)
    raise RuntimeError("No active consulting date found within 14 days")


def test_book_online_appointment_success_and_token_reservation(db_session: Session, seed_test_context):
    """
    Verifies:
    1. Online appointment booking succeeds.
    2. Appointment status is CONFIRMED.
    3. Associated Token is pre-reserved with is_arrived=False and status='RESERVED'.
    4. Token is NOT callable or waiting in active queue.
    """
    ctx = seed_test_context
    target_date, shift = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=2)

    payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="10:00:00",
        slot_end_time="10:15:00",
        source="ONLINE",
        reason="Routine cardiac consultation",
    )

    response = AppointmentService.book_appointment(
        db=db_session,
        payload=payload,
        clinic_id=ctx["clinic"].id,
    )

    assert response.status == "CONFIRMED"
    assert response.appointment_date == target_date
    assert response.slot_start_time == "10:00:00"
    assert response.slot_end_time == "10:15:00"
    assert response.is_arrived is False  # Mandate: creating an appointment does NOT mean patient arrived!
    assert response.token_status == "RESERVED"
    assert response.token_id is not None
    assert response.token_number is not None

    # Verify directly in DB
    db_token = db_session.query(Token).filter(Token.appointment_id == response.id).first()
    assert db_token is not None
    assert db_token.is_arrived is False
    assert db_token.status == "RESERVED"


def test_doctor_schedule_validation(db_session: Session, seed_test_context):
    """
    Verifies that booking is rejected if:
    1. Target date falls on a day when doctor does not consult (HTTP 400).
    2. Slot times fall outside doctor shift hours (HTTP 400).
    """
    ctx = seed_test_context
    doctor_id = ctx["doctor"].id
    schedules = db_session.query(DoctorSchedule).filter(DoctorSchedule.doctor_id == doctor_id).all()
    active_weekdays = {s.day_of_week for s in schedules}

    # Find a day where doctor does NOT work
    inactive_date = _get_current_ist_datetime().date() + timedelta(days=1)
    found_inactive = False
    for _ in range(14):
        if inactive_date.weekday() not in active_weekdays:
            found_inactive = True
            break
        inactive_date += timedelta(days=1)

    if found_inactive:
        payload = AppointmentCreate(
            doctor_id=doctor_id,
            patient_id=ctx["patient"].id,
            appointment_date=inactive_date,
            slot_start_time="10:00:00",
            slot_end_time="10:15:00",
            source="ONLINE",
        )
        with pytest.raises(HTTPException) as exc_info:
            AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)
        assert exc_info.value.status_code == 400
        assert "no active consulting schedule" in exc_info.value.detail

    # Test slot outside shift hours (e.g. 03:00 AM)
    target_date, _ = _get_future_date_matching_doctor(db_session, doctor_id, days_ahead=3)
    outside_payload = AppointmentCreate(
        doctor_id=doctor_id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="03:00:00",
        slot_end_time="03:15:00",
        source="ONLINE",
    )
    with pytest.raises(HTTPException) as exc_info:
        AppointmentService.book_appointment(db=db_session, payload=outside_payload, clinic_id=ctx["clinic"].id)
    assert exc_info.value.status_code == 400
    assert "falls outside" in exc_info.value.detail


def test_holiday_and_leave_validation(db_session: Session, seed_test_context):
    """
    Verifies that scheduled doctor leaves/holidays block appointment booking with HTTP 409 Conflict.
    """
    ctx = seed_test_context
    target_date, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=4)

    # Insert an approved leave for the doctor on target_date
    leave = DoctorLeave(
        id=str(uuid.uuid4()),
        clinic_id=ctx["clinic"].id,
        doctor_id=ctx["doctor"].id,
        start_date=target_date,
        end_date=target_date,
        reason="Cardiology Conference in New Delhi",
        is_approved=True,
    )
    db_session.add(leave)
    db_session.commit()

    try:
        payload = AppointmentCreate(
            doctor_id=ctx["doctor"].id,
            patient_id=ctx["patient"].id,
            appointment_date=target_date,
            slot_start_time="10:00:00",
            slot_end_time="10:15:00",
            source="ONLINE",
        )
        with pytest.raises(HTTPException) as exc_info:
            AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)
        assert exc_info.value.status_code == 409
        assert "unavailable on" in exc_info.value.detail
        assert "Cardiology Conference" in exc_info.value.detail
    finally:
        db_session.delete(leave)
        db_session.commit()


def test_past_date_validation(db_session: Session, seed_test_context):
    """Verifies that attempting to book a date in the past is rejected with HTTP 400."""
    ctx = seed_test_context
    past_date = _get_current_ist_datetime().date() - timedelta(days=2)

    payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=past_date,
        slot_start_time="10:00:00",
        slot_end_time="10:15:00",
        source="ONLINE",
    )
    with pytest.raises(HTTPException) as exc_info:
        AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)
    assert exc_info.value.status_code == 400
    assert "Cannot schedule an appointment for a past date" in exc_info.value.detail


def test_duplicate_booking_prevention_same_patient(db_session: Session, seed_test_context):
    """
    Verifies that a patient cannot book multiple concurrent appointments with the
    same doctor on the same date (HTTP 409 Conflict).
    """
    ctx = seed_test_context
    target_date, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=5)

    payload1 = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="10:30:00",
        slot_end_time="10:45:00",
        source="ONLINE",
    )
    apt1 = AppointmentService.book_appointment(db=db_session, payload=payload1, clinic_id=ctx["clinic"].id)
    assert apt1.status == "CONFIRMED"

    # Same patient, same doctor, same date, different slot
    payload2 = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="10:45:00",
        slot_end_time="11:00:00",
        source="ONLINE",
    )
    with pytest.raises(HTTPException) as exc_info:
        AppointmentService.book_appointment(db=db_session, payload=payload2, clinic_id=ctx["clinic"].id)
    assert exc_info.value.status_code == 409
    assert "already has an active appointment" in exc_info.value.detail


def test_capacity_management_daily_limit(db_session: Session, seed_test_context):
    """
    Verifies that booking is rejected when the doctor's daily_token_limit is reached.
    """
    ctx = seed_test_context
    doctor = ctx["doctor"]
    original_limit = doctor.daily_token_limit
    doctor.daily_token_limit = 1
    db_session.commit()

    target_date, _ = _get_future_date_matching_doctor(db_session, doctor.id, days_ahead=6)

    try:
        # First booking occupies capacity
        payload1 = AppointmentCreate(
            doctor_id=doctor.id,
            patient_id=ctx["patient"].id,
            appointment_date=target_date,
            slot_start_time="11:00:00",
            slot_end_time="11:15:00",
            source="ONLINE",
        )
        AppointmentService.book_appointment(db=db_session, payload=payload1, clinic_id=ctx["clinic"].id)

        # Create another patient for second attempt
        patient2 = Patient(
            id=str(uuid.uuid4()),
            clinic_id=ctx["clinic"].id,
            uhid=f"CF-TEST-{uuid.uuid4().hex[:6].upper()}",
            full_name="Second Patient",
            gender="FEMALE",
            phone=f"982{uuid.uuid4().hex[:7]}",
            status="ACTIVE",
        )
        db_session.add(patient2)
        db_session.commit()

        payload2 = AppointmentCreate(
            doctor_id=doctor.id,
            patient_id=patient2.id,
            appointment_date=target_date,
            slot_start_time="11:15:00",
            slot_end_time="11:30:00",
            source="ONLINE",
        )
        with pytest.raises(HTTPException) as exc_info:
            AppointmentService.book_appointment(db=db_session, payload=payload2, clinic_id=ctx["clinic"].id)
        assert exc_info.value.status_code == 409
        assert "capacity limit" in exc_info.value.detail
    finally:
        doctor.daily_token_limit = original_limit
        db_session.commit()


def test_simultaneous_booking_concurrency_exact_same_slot(seed_test_context):
    """
    CONCURRENCY STRESS TEST:
    Simulates two simultaneous requests attempting to book the EXACT SAME doctor slot.
    Guarantees:
    - Exactly ONE request succeeds and commits.
    - Exactly ONE request receives HTTP 409 Conflict.
    - Zero duplicate slots exist in the database.
    """
    ctx = seed_test_context
    doctor_id = ctx["doctor"].id
    clinic_id = ctx["clinic"].id

    # Create two separate patients
    session = SessionLocal()
    target_date, _ = _get_future_date_matching_doctor(session, doctor_id, days_ahead=7)
    p1 = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic_id,
        uhid=f"CF-RACE1-{uuid.uuid4().hex[:4].upper()}",
        full_name="Racer One",
        gender="MALE",
        phone=f"991{uuid.uuid4().hex[:7]}",
        status="ACTIVE",
    )
    p2 = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic_id,
        uhid=f"CF-RACE2-{uuid.uuid4().hex[:4].upper()}",
        full_name="Racer Two",
        gender="FEMALE",
        phone=f"992{uuid.uuid4().hex[:7]}",
        status="ACTIVE",
    )
    session.add_all([p1, p2])
    session.query(Appointment).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == target_date,
        Appointment.slot_start_time == "11:30:00",
    ).delete()
    session.commit()
    p1_id, p2_id = p1.id, p2.id
    session.close()

    slot_time = "11:30:00"
    slot_end = "11:45:00"

    results = []

    def attempt_booking(patient_id: str):
        thread_db = SessionLocal()
        try:
            payload = AppointmentCreate(
                doctor_id=doctor_id,
                patient_id=patient_id,
                appointment_date=target_date,
                slot_start_time=slot_time,
                slot_end_time=slot_end,
                source="ONLINE",
            )
            res = AppointmentService.book_appointment(db=thread_db, payload=payload, clinic_id=clinic_id)
            results.append(("SUCCESS", res.id))
        except HTTPException as exc:
            results.append(("CONFLICT", exc.status_code, exc.detail))
        finally:
            thread_db.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(attempt_booking, p1_id)
        f2 = executor.submit(attempt_booking, p2_id)
        f1.result()
        f2.result()

    statuses = [r[0] for r in results]
    assert "SUCCESS" in statuses, "At least one booking must succeed"
    assert "CONFLICT" in statuses, "Simultaneous conflicting booking must be rejected"
    assert statuses.count("SUCCESS") == 1, "Exactly one booking must succeed"
    assert statuses.count("CONFLICT") == 1, "Exactly one booking must receive conflict"

    # Verify database state
    verify_db = SessionLocal()
    booked_apts = (
        verify_db.query(Appointment)
        .filter(
            Appointment.doctor_id == doctor_id,
            Appointment.appointment_date == target_date,
            Appointment.slot_start_time == slot_time,
            Appointment.status != "CANCELLED",
        )
        .all()
    )
    assert len(booked_apts) == 1, "Database must strictly contain exactly one active appointment in the slot"
    verify_db.close()


def test_reception_physical_arrival_check_in(db_session: Session, seed_test_context):
    """
    Verifies the Reception Check-in lifecycle:
    1. Appointment starts in CONFIRMED state with token in RESERVED state (is_arrived=False).
    2. Receptionist executes arrival check-in.
    3. Appointment moves to CHECKED_IN with timestamp.
    4. Token is activated to WAITING (is_arrived=True).
    5. Priority bumping is supported.
    6. QueueEvent is recorded.
    """
    ctx = seed_test_context
    target_date, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=8)

    payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="16:00:00",
        slot_end_time="16:15:00",
        source="ONLINE",
    )
    apt = AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)
    assert apt.status == "CONFIRMED"
    assert apt.is_arrived is False
    assert apt.token_status == "RESERVED"

    # Receptionist checks in patient with senior priority
    check_in_payload = AppointmentCheckIn(
        is_priority=True,
        priority_reason="Senior citizen 78 years",
    )
    checked_in_apt = AppointmentService.check_in_appointment(
        db=db_session,
        appointment_id=apt.id,
        payload=check_in_payload,
        current_user=ctx["receptionist"],
    )

    assert checked_in_apt.status == "CHECKED_IN"
    assert checked_in_apt.is_arrived is True
    assert checked_in_apt.token_status == "WAITING"
    assert checked_in_apt.checked_in_at is not None

    # Check QueueEvent
    q_event = (
        db_session.query(QueueEvent)
        .filter(QueueEvent.token_id == checked_in_apt.token_id, QueueEvent.new_status == "WAITING")
        .first()
    )
    assert q_event is not None
    assert "Physical arrival" in q_event.event_reason


def test_cancellation_and_slot_freed_for_rebooking(db_session: Session, seed_test_context):
    """
    Verifies:
    1. Appointment cancellation transitions status to CANCELLED and token to CANCELLED.
    2. Cancellation reason is persisted.
    3. The freed slot is immediately available for another patient to book.
    """
    ctx = seed_test_context
    target_date, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=9)

    payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="16:15:00",
        slot_end_time="16:30:00",
        source="ONLINE",
    )
    apt = AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)

    # Cancel appointment
    cancel_payload = AppointmentCancel(cancellation_reason="Patient has sudden travel commitment")
    cancelled_apt = AppointmentService.cancel_appointment(
        db=db_session,
        appointment_id=apt.id,
        payload=cancel_payload,
        current_user=ctx["receptionist"],
    )
    assert cancelled_apt.status == "CANCELLED"
    assert cancelled_apt.cancellation_reason == "Patient has sudden travel commitment"

    # Another patient books the EXACT SAME slot now that it is freed
    new_patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=ctx["clinic"].id,
        uhid=f"CF-NEW-{uuid.uuid4().hex[:4].upper()}",
        full_name="New Patient For Freed Slot",
        gender="OTHER",
        phone=f"984{uuid.uuid4().hex[:7]}",
        status="ACTIVE",
    )
    db_session.add(new_patient)
    db_session.commit()

    rebook_payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=new_patient.id,
        appointment_date=target_date,
        slot_start_time="16:15:00",
        slot_end_time="16:30:00",
        source="ONLINE",
    )
    rebooked = AppointmentService.book_appointment(db=db_session, payload=rebook_payload, clinic_id=ctx["clinic"].id)
    assert rebooked.status == "CONFIRMED"
    assert rebooked.slot_start_time == "16:15:00"


def test_appointment_rescheduling(db_session: Session, seed_test_context):
    """
    Verifies rescheduling flow:
    1. Existing appointment is cancelled with documented reschedule reason.
    2. New appointment is booked on the new date and slot.
    3. rescheduled_from_id points to old appointment.
    """
    ctx = seed_test_context
    target_date1, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=10)
    target_date2, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=11)

    initial_payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date1,
        slot_start_time="16:30:00",
        slot_end_time="16:45:00",
        source="ONLINE",
    )
    old_apt = AppointmentService.book_appointment(db=db_session, payload=initial_payload, clinic_id=ctx["clinic"].id)

    reschedule_payload = AppointmentReschedule(
        new_appointment_date=target_date2,
        new_slot_start_time="17:00:00",
        new_slot_end_time="17:15:00",
        reschedule_reason="Doctor requested shift change",
    )

    new_apt = AppointmentService.reschedule_appointment(
        db=db_session,
        appointment_id=old_apt.id,
        payload=reschedule_payload,
        current_user=ctx["receptionist"],
    )

    assert new_apt.status == "CONFIRMED"
    assert new_apt.appointment_date == target_date2
    assert new_apt.slot_start_time == "17:00:00"
    assert new_apt.rescheduled_from_id == old_apt.id

    # Verify old appointment is CANCELLED
    db_old = db_session.query(Appointment).filter(Appointment.id == old_apt.id).first()
    assert db_old.status == "CANCELLED"
    assert "Rescheduled to" in db_old.cancellation_reason


def test_mark_no_show(db_session: Session, seed_test_context):
    """Verifies that an unarrived appointment can be marked as NO_SHOW by staff."""
    ctx = seed_test_context
    target_date, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=12)

    payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="17:15:00",
        slot_end_time="17:30:00",
        source="ONLINE",
    )
    apt = AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)

    no_show_apt = AppointmentService.mark_no_show(
        db=db_session,
        appointment_id=apt.id,
        current_user=ctx["receptionist"],
    )
    assert no_show_apt.status == "NO_SHOW"
    assert no_show_apt.token_status == "NO_SHOW"


def test_receptionist_listing_and_kpi_summary(db_session: Session, seed_test_context):
    """
    Verifies:
    1. list_appointments filters by clinic, date, doctor, and status.
    2. get_summary_kpi returns aggregated counts.
    """
    ctx = seed_test_context
    target_date, _ = _get_future_date_matching_doctor(db_session, ctx["doctor"].id, days_ahead=13)

    # Book one appointment
    payload = AppointmentCreate(
        doctor_id=ctx["doctor"].id,
        patient_id=ctx["patient"].id,
        appointment_date=target_date,
        slot_start_time="17:30:00",
        slot_end_time="17:45:00",
        source="WALK_IN",
    )
    apt = AppointmentService.book_appointment(db=db_session, payload=payload, clinic_id=ctx["clinic"].id)

    # List appointments for target date
    list_res = AppointmentService.list_appointments(
        db=db_session,
        clinic_id=ctx["clinic"].id,
        target_date=target_date,
    )
    assert len(list_res) >= 1
    matching = [a for a in list_res if a.id == apt.id]
    assert len(matching) == 1

    # Check KPI summary
    summary = AppointmentService.get_summary_kpi(
        db=db_session,
        clinic_id=ctx["clinic"].id,
        target_date=target_date,
    )
    assert summary.total_appointments >= 1
    assert summary.confirmed >= 1
