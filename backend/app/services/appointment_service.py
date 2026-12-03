"""
Appointment Service Layer
Atomic transaction management, discrete slot calculation, concurrency row-locking,
doctor schedule and holiday validation, capacity limits, duplicate booking prevention,
strict status FSM transitions, and reception physical arrival check-in.
"""

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
import uuid

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.auth import Role, User
from app.models.clinic import Clinic
from app.models.doctor import Doctor, DoctorLeave, DoctorSchedule, Specialty
from app.models.patient import ConsentRecord, Patient
from app.models.queue import QueueEvent, Token, TokenSequence
from app.schemas.appointment import (
    AppointmentCancel,
    AppointmentCheckIn,
    AppointmentCreate,
    AppointmentReschedule,
    AppointmentResponse,
    AppointmentSummaryResponse,
)
from app.services.audit import log_audit_event
from app.services.patient_service import _generate_uhid


CLINIC_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _get_current_ist_datetime() -> datetime:
    """Return current wall-clock datetime in Asia/Kolkata timezone."""
    return datetime.now(timezone.utc).astimezone(CLINIC_TIMEZONE)


def _parse_time(time_str: str) -> time:
    """Parse HH:MM or HH:MM:SS string to time object."""
    parts = [int(p) for p in time_str.strip().split(":")]
    if len(parts) == 2:
        return time(hour=parts[0], minute=parts[1])
    elif len(parts) == 3:
        return time(hour=parts[0], minute=parts[1], second=parts[2])
    raise ValueError(f"Invalid time string: {time_str}")


def _get_user_roles(user: Optional[User]) -> set[str]:
    """Helper resolving role names from User model and user_roles association."""
    if not user:
        return {"ANONYMOUS"}
    roles = {user.role}
    if hasattr(user, "roles") and user.roles:
        for ur in user.roles:
            if hasattr(ur, "role") and ur.role:
                roles.add(ur.role.name)
            elif hasattr(ur, "name"):
                roles.add(ur.name)
    return roles


def _build_appointment_response(apt: Appointment) -> AppointmentResponse:
    """Construct strictly-typed AppointmentResponse with doctor and patient details."""
    doctor = apt.doctor
    patient = apt.patient
    token = apt.token

    spec_name = "General OPD"
    if doctor and doctor.specialties and len(doctor.specialties) > 0:
        spec_name = doctor.specialties[0].specialty.name

    return AppointmentResponse(
        id=apt.id,
        clinic_id=apt.clinic_id,
        doctor_id=apt.doctor_id,
        doctor_name=doctor.name if doctor else "Doctor",
        doctor_specialty=spec_name,
        doctor_room_number=doctor.cabin_number if doctor else None,
        consultation_fee=float(doctor.consultation_fee) if doctor and doctor.consultation_fee else 0.0,
        patient_id=apt.patient_id,
        patient_uhid=patient.uhid if patient else "UNKNOWN",
        patient_name=patient.full_name if patient else "Unknown Patient",
        patient_phone=patient.phone if patient else "",
        appointment_date=apt.appointment_date,
        slot_start_time=apt.slot_start_time,
        slot_end_time=apt.slot_end_time,
        source=apt.source,
        status=apt.status,
        reason=apt.reason,
        cancellation_reason=apt.cancellation_reason,
        rescheduled_from_id=apt.rescheduled_from_id,
        checked_in_at=apt.checked_in_at,
        token_id=token.id if token else None,
        token_number=token.token_number if token else None,
        display_token=token.display_token if token else None,
        token_status=token.status if token else None,
        is_arrived=token.is_arrived if token else False,
        created_at=apt.created_at,
        updated_at=apt.updated_at,
    )


class AppointmentService:
    """Service handling all appointment scheduling, availability, check-in, and lifecycle."""

    @staticmethod
    def book_appointment(
        db: Session,
        payload: AppointmentCreate,
        current_user: Optional[User] = None,
        clinic_id: Optional[str] = None,
    ) -> AppointmentResponse:
        """
        Atomically books an appointment.
        Validates doctor schedule, holidays, slot capacity, past times, duplicate bookings,
        and acquires pessimistic row locks to prevent simultaneous duplicate bookings.
        Pre-reserves a token in RESERVED unarrived state.
        """
        # 1. Resolve clinic boundary
        if not clinic_id:
            if current_user and current_user.clinic_id:
                clinic_id = current_user.clinic_id
            else:
                default_clinic = db.query(Clinic).first()
                if not default_clinic:
                    raise HTTPException(status_code=400, detail="No active clinic configured in system")
                clinic_id = default_clinic.id

        # 2. Verify Doctor
        doctor = (
            db.query(Doctor)
            .filter(Doctor.id == payload.doctor_id, Doctor.clinic_id == clinic_id)
            .first()
        )
        if not doctor:
            raise HTTPException(status_code=404, detail="Doctor not found in this clinic")
        if not doctor.is_active:
            raise HTTPException(status_code=400, detail="Doctor is currently inactive and cannot accept bookings")

        target_date = payload.appointment_date
        now_ist = _get_current_ist_datetime()
        today_ist = now_ist.date()

        # 3. Date & Past Time Validation
        if target_date < today_ist:
            raise HTTPException(status_code=400, detail="Cannot schedule an appointment for a past date")

        slot_start = _parse_time(payload.slot_start_time)
        slot_end = _parse_time(payload.slot_end_time)
        if slot_start >= slot_end:
            raise HTTPException(status_code=400, detail="Slot start time must be before slot end time")

        if target_date == today_ist:
            if slot_start <= now_ist.time():
                raise HTTPException(
                    status_code=400,
                    detail=f"Slot time {payload.slot_start_time} has already elapsed today (current clinic time: {now_ist.strftime('%H:%M:%S')})",
                )

        # 4. Holiday & Leave Validation
        overlapping_leave = (
            db.query(DoctorLeave)
            .filter(
                DoctorLeave.doctor_id == doctor.id,
                DoctorLeave.start_date <= target_date,
                DoctorLeave.end_date >= target_date,
            )
            .first()
        )
        if overlapping_leave:
            raise HTTPException(
                status_code=409,
                detail=f"Doctor is unavailable on {target_date}: {overlapping_leave.reason or 'Scheduled Leave'}",
            )

        # 5. Doctor Schedule & Discrete Slot Validation
        day_of_week = target_date.weekday()  # 0=Monday .. 6=Sunday
        schedules = (
            db.query(DoctorSchedule)
            .filter(
                DoctorSchedule.doctor_id == doctor.id,
                DoctorSchedule.day_of_week == day_of_week,
                DoctorSchedule.is_active == True,
            )
            .all()
        )
        if not schedules:
            raise HTTPException(
                status_code=400,
                detail=f"Doctor has no active consulting schedule on {target_date.strftime('%A')}s",
            )

        # Match slot within one of the doctor's shifts
        matching_shift: Optional[DoctorSchedule] = None
        for shift in schedules:
            shift_start = _parse_time(shift.start_time)
            shift_end = _parse_time(shift.end_time)
            if shift_start <= slot_start and slot_end <= shift_end:
                matching_shift = shift
                break

        if not matching_shift:
            raise HTTPException(
                status_code=400,
                detail=f"Requested slot {payload.slot_start_time}-{payload.slot_end_time} falls outside Dr. {doctor.name}'s consulting hours on {target_date.strftime('%A')}",
            )

        # 6. Patient Resolution
        patient: Optional[Patient] = None
        if payload.patient_id:
            patient = (
                db.query(Patient)
                .filter(Patient.id == payload.patient_id, Patient.clinic_id == clinic_id)
                .first()
            )
            if not patient:
                raise HTTPException(status_code=404, detail="Patient record not found")
        elif current_user and current_user.role == "PATIENT":
            patient = (
                db.query(Patient)
                .filter(Patient.user_id == current_user.id, Patient.clinic_id == clinic_id)
                .first()
            )

        if not patient and payload.patient_phone and payload.patient_name:
            # Check if patient exists with exact phone and name
            clean_phone = payload.patient_phone.strip()
            clean_name = payload.patient_name.strip()
            patient = (
                db.query(Patient)
                .filter(
                    Patient.clinic_id == clinic_id,
                    Patient.phone == clean_phone,
                    Patient.full_name.ilike(clean_name),
                )
                .first()
            )
            if not patient:
                # Auto-register new patient
                new_uhid = _generate_uhid(db)
                patient = Patient(
                    id=str(uuid.uuid4()),
                    clinic_id=clinic_id,
                    uhid=new_uhid,
                    user_id=current_user.id if (current_user and current_user.role == "PATIENT") else None,
                    full_name=clean_name,
                    gender=payload.patient_gender or "OTHER",
                    age_years=payload.patient_age,
                    phone=clean_phone,
                    email=payload.patient_email,
                    address=payload.patient_address,
                    status="ACTIVE",
                )
                db.add(patient)
                db.flush()

                # Record treatment consent
                consent = ConsentRecord(
                    id=str(uuid.uuid4()),
                    clinic_id=clinic_id,
                    patient_id=patient.id,
                    consent_type="GENERAL_TREATMENT",
                    is_granted=True,
                    granted_at=datetime.now(timezone.utc),
                )
                db.add(consent)
                db.flush()
        elif not patient:
            raise HTTPException(
                status_code=400,
                detail="Either patient_id or patient_name and patient_phone must be provided",
            )

        # 7. Duplicate Booking Prevention for Same Patient
        existing_patient_apt = (
            db.query(Appointment)
            .filter(
                Appointment.doctor_id == doctor.id,
                Appointment.patient_id == patient.id,
                Appointment.appointment_date == target_date,
                Appointment.status.in_(["PENDING", "CONFIRMED", "CHECKED_IN"]),
            )
            .first()
        )
        if existing_patient_apt:
            raise HTTPException(
                status_code=409,
                detail=f"Patient {patient.full_name} already has an active appointment with Dr. {doctor.name} on {target_date} ({existing_patient_apt.slot_start_time})",
            )

        # 8. Slot Capacity & Quota Management
        # Check doctor daily token limit
        if doctor.daily_token_limit and doctor.daily_token_limit > 0:
            active_daily_count = (
                db.query(Appointment)
                .filter(
                    Appointment.doctor_id == doctor.id,
                    Appointment.appointment_date == target_date,
                    Appointment.status.in_(["PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED"]),
                )
                .count()
            )
            if active_daily_count >= doctor.daily_token_limit:
                raise HTTPException(
                    status_code=409,
                    detail=f"Doctor has reached daily appointment capacity limit ({doctor.daily_token_limit}) for {target_date}",
                )

        # Check online quota for shift
        if payload.source == "ONLINE" and getattr(matching_shift, "max_online_slots", None):
            online_shift_count = (
                db.query(Appointment)
                .filter(
                    Appointment.doctor_id == doctor.id,
                    Appointment.appointment_date == target_date,
                    Appointment.source == "ONLINE",
                    Appointment.status.in_(["PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED"]),
                    Appointment.slot_start_time >= matching_shift.start_time,
                    Appointment.slot_end_time <= matching_shift.end_time,
                )
                .count()
            )
            if online_shift_count >= matching_shift.max_online_slots:
                raise HTTPException(
                    status_code=409,
                    detail=f"Online appointment quota ({matching_shift.max_online_slots}) reached for this shift",
                )

        # 9. Concurrency & Slot Locking + 10. Create Appointment Record, TokenSequence, and Reserved Token
        # When running on SQLite (which ignores SELECT ... FOR UPDATE and cannot lock rows),
        # synchronize the read-check-increment-commit critical section via _sqlite_lock so
        # concurrent requests never read a stale TokenSequence counter.
        from app.services.queue_service import _sqlite_lock

        is_sqlite = bool(db.bind and db.bind.dialect.name == "sqlite")
        if is_sqlite:
            _sqlite_lock.acquire()
        try:
            occupied_q = db.query(Appointment).filter(
                Appointment.doctor_id == doctor.id,
                Appointment.appointment_date == target_date,
                Appointment.slot_start_time == payload.slot_start_time,
                Appointment.status != "CANCELLED",
            )
            if not is_sqlite:
                occupied_q = occupied_q.with_for_update()
            occupied_slot = occupied_q.first()
            if occupied_slot:
                raise HTTPException(
                    status_code=409,
                    detail=f"Requested slot {payload.slot_start_time} with Dr. {doctor.name} is already booked",
                )

            try:
                seq_q = db.query(TokenSequence).filter(
                    TokenSequence.doctor_id == doctor.id,
                    TokenSequence.sequence_date == target_date,
                )
                if not is_sqlite:
                    seq_q = seq_q.with_for_update()
                sequence = seq_q.first()
                if not sequence:
                    try:
                        with db.begin_nested():
                            sequence = TokenSequence(
                                id=str(uuid.uuid4()),
                                clinic_id=clinic_id,
                                doctor_id=doctor.id,
                                sequence_date=target_date,
                                last_assigned_token=0,
                                is_active=True,
                            )
                            db.add(sequence)
                            db.flush()
                    except IntegrityError:
                        seq_q2 = db.query(TokenSequence).filter(
                            TokenSequence.doctor_id == doctor.id,
                            TokenSequence.sequence_date == target_date,
                        )
                        if not is_sqlite:
                            seq_q2 = seq_q2.with_for_update()
                        sequence = seq_q2.first()
                        if not sequence:
                            raise

                sequence.last_assigned_token += 1
                token_num = sequence.last_assigned_token
                display_prefix = doctor.cabin_number or "DR"
                display_tok = f"{display_prefix}-{token_num:03d}"

                new_appointment = Appointment(
                    id=str(uuid.uuid4()),
                    clinic_id=clinic_id,
                    doctor_id=doctor.id,
                    patient_id=patient.id,
                    appointment_date=target_date,
                    slot_start_time=payload.slot_start_time,
                    slot_end_time=payload.slot_end_time,
                    source=payload.source,
                    status="CONFIRMED",
                    reason=payload.reason,
                )
                db.add(new_appointment)
                db.flush()

                # 12. Create Reserved Token (is_arrived=False, status='RESERVED')
                # Rule: Creating an appointment NEVER assumes patient has physically arrived!
                reserved_token = Token(
                    id=str(uuid.uuid4()),
                    token_sequence_id=sequence.id,
                    clinic_id=clinic_id,
                    doctor_id=doctor.id,
                    patient_id=patient.id,
                    appointment_id=new_appointment.id,
                    token_number=token_num,
                    display_token=display_tok,
                    source=payload.source,
                    is_arrived=False,  # Unarrived until desk check-in
                    status="RESERVED",  # Does not enter doctor waiting pool until check-in
                    is_priority=False,
                )
                db.add(reserved_token)
                db.flush()

                # QueueEvent audit
                q_event = QueueEvent(
                    id=str(uuid.uuid4()),
                    clinic_id=clinic_id,
                    token_id=reserved_token.id,
                    previous_status=None,
                    new_status="RESERVED",
                    triggered_by_user_id=current_user.id if current_user else None,
                    event_reason=f"Appointment booked ({payload.source}) for {target_date} {payload.slot_start_time}",
                    created_at=datetime.now(timezone.utc),
                )
                db.add(q_event)

                # Log compliance audit event atomically with the appointment & token write
                log_audit_event(
                    db=db,
                    action="APPOINTMENT_BOOKED",
                    resource_type="appointment",
                    resource_id=new_appointment.id,
                    user_id=current_user.id if current_user else None,
                    user_role=current_user.role if current_user else "ANONYMOUS",
                    clinic_id=clinic_id,
                    details={
                        "doctor_id": doctor.id,
                        "doctor_name": doctor.name,
                        "patient_id": patient.id,
                        "patient_uhid": patient.uhid,
                        "appointment_date": str(target_date),
                        "slot_start_time": payload.slot_start_time,
                        "slot_end_time": payload.slot_end_time,
                        "source": payload.source,
                        "token_number": token_num,
                        "display_token": display_tok,
                    },
                )

                try:
                    from app.services.notification_service import NotificationService

                    with db.begin_nested():
                        NotificationService.emit_booking_confirmation(
                            db=db,
                            clinic_id=clinic_id,
                            appointment_id=new_appointment.id,
                            patient_id=patient.id,
                            doctor_name=doctor.name,
                            cabin=doctor.room_number or "OPD",
                            appt_date=target_date,
                            slot_time=payload.slot_start_time,
                            display_token=display_tok,
                            commit=False,
                        )
                except Exception:
                    pass

                # 13. Atomic Commit
                db.commit()
            except IntegrityError as exc:
                db.rollback()
                raise HTTPException(
                    status_code=409,
                    detail="Slot reservation conflict: Another booking simultaneously occupied this slot. Please select another slot.",
                ) from exc
        finally:
            if is_sqlite:
                _sqlite_lock.release()

        # Refresh for relations
        db.refresh(new_appointment)

        try:
            from app.services.queue_service import _safe_broadcast, mask_patient_name

            _safe_broadcast(
                clinic_id=clinic_id,
                channel="tv",
                message={
                    "event": "TOKEN_GENERATED",
                    "clinic_id": clinic_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "data": {
                        "doctor_id": doctor.id,
                        "doctor_name": doctor.name,
                        "token_number": token_num,
                        "display_token": display_tok,
                        "patient_name_masked": mask_patient_name(patient.full_name),
                        "status": "RESERVED",
                    },
                },
            )
        except Exception:
            pass

        return _build_appointment_response(new_appointment)

    @staticmethod
    def check_in_appointment(
        db: Session,
        appointment_id: str,
        payload: AppointmentCheckIn,
        current_user: User,
    ) -> AppointmentResponse:
        """
        Receptionist physical arrival check-in.
        Converts appointment status from CONFIRMED to CHECKED_IN.
        Activates reserved token: sets is_arrived=True, status='WAITING'.
        Token is now visible in the live doctor cabin queue and TV display!
        """
        apt = (
            db.query(Appointment)
            .filter(Appointment.id == appointment_id, Appointment.clinic_id == current_user.clinic_id)
            .with_for_update()
            .first()
        )
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        user_roles = _get_user_roles(current_user)
        is_self_patient = "PATIENT" in user_roles and not user_roles.intersection(
            {"RECEPTIONIST", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN"}
        )
        if is_self_patient:
            own_patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
            if not own_patient or own_patient.id != apt.patient_id:
                raise HTTPException(status_code=403, detail="Patients can only check in to their own appointments")
            if apt.appointment_date != _get_current_ist_datetime().date():
                raise HTTPException(
                    status_code=409,
                    detail="Self check-in is only permitted on the scheduled appointment date",
                )

        if apt.status == "CHECKED_IN":
            # Idempotent response
            return _build_appointment_response(apt)

        if apt.status in ["CANCELLED", "COMPLETED", "NO_SHOW"]:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot check in appointment with status '{apt.status}'",
            )

        now_utc = datetime.now(timezone.utc)
        apt.status = "CHECKED_IN"
        apt.checked_in_at = now_utc

        # Activate linked token
        token = db.query(Token).filter(Token.appointment_id == apt.id).with_for_update().first()
        if token:
            old_token_status = token.status
            token.is_arrived = True
            token.status = "WAITING"
            token.checked_in_at = now_utc

            if payload.is_priority and not is_self_patient:
                token.is_priority = True
                token.priority_reason = payload.priority_reason or "Receptionist emergency/priority bump"
                token.priority_set_by = current_user.id

            q_event = QueueEvent(
                id=str(uuid.uuid4()),
                clinic_id=current_user.clinic_id,
                token_id=token.id,
                previous_status=old_token_status,
                new_status="WAITING",
                triggered_by_user_id=current_user.id,
                event_reason="Patient self check-in" if is_self_patient else "Physical arrival check-in at reception desk",
                created_at=now_utc,
            )
            db.add(q_event)

        db.commit()

        log_audit_event(
            db=db,
            action="APPOINTMENT_CHECKED_IN",
            resource_type="appointment",
            resource_id=apt.id,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=current_user.clinic_id,
            details={
                "patient_id": apt.patient_id,
                "doctor_id": apt.doctor_id,
                "is_priority": payload.is_priority and not is_self_patient,
                "token_id": token.id if token else None,
            },
        )
        db.commit()

        db.refresh(apt)

        try:
            from app.services.queue_service import _safe_broadcast, mask_patient_name
            from app.services.notification_service import NotificationService

            _safe_broadcast(
                clinic_id=current_user.clinic_id,
                channel="tv",
                message={
                    "event": "TOKEN_CHECKED_IN",
                    "clinic_id": current_user.clinic_id,
                    "timestamp": now_utc.isoformat(),
                    "data": {
                        "doctor_id": apt.doctor_id,
                        "doctor_name": apt.doctor.name if apt.doctor else "Doctor",
                        "token_id": token.id if token else None,
                        "display_token": token.display_token if token else None,
                        "patient_name_masked": mask_patient_name(apt.patient.full_name) if apt.patient else "P***",
                        "status": "WAITING",
                    },
                },
            )
            if token:
                NotificationService.emit_queue_change(
                    db=db,
                    clinic_id=current_user.clinic_id,
                    doctor_id=apt.doctor_id,
                    doctor_name=apt.doctor.name if apt.doctor else "Doctor",
                    summary_text=f"Token {token.display_token} checked in and entered waiting queue.",
                    patient_id=apt.patient_id,
                    token_id=token.id,
                )
        except Exception:
            pass

        return _build_appointment_response(apt)

    @staticmethod
    def cancel_appointment(
        db: Session,
        appointment_id: str,
        payload: AppointmentCancel,
        current_user: User,
    ) -> AppointmentResponse:
        """
        Cancels an appointment and releases its reserved token and slot.
        Enforces server-side permissions: Staff can cancel any appointment;
        Patient can only cancel their own appointment.
        """
        apt = (
            db.query(Appointment)
            .filter(Appointment.id == appointment_id, Appointment.clinic_id == current_user.clinic_id)
            .with_for_update()
            .first()
        )
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        # Patient ownership check
        user_roles = _get_user_roles(current_user)
        if "PATIENT" in user_roles and not user_roles.intersection({"OWNER", "SYSTEM_ADMIN", "RECEPTIONIST"}):
            # Find patient record linked to current user
            patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
            if not patient or patient.id != apt.patient_id:
                raise HTTPException(status_code=403, detail="You do not have permission to cancel this appointment")

        if apt.status == "CANCELLED":
            return _build_appointment_response(apt)

        if apt.status == "COMPLETED":
            raise HTTPException(status_code=409, detail="Completed consultations cannot be cancelled")

        apt.status = "CANCELLED"
        apt.cancellation_reason = payload.cancellation_reason.strip()

        # Cancel linked token
        token = db.query(Token).filter(Token.appointment_id == apt.id).with_for_update().first()
        if token:
            old_status = token.status
            token.status = "CANCELLED"
            q_event = QueueEvent(
                id=str(uuid.uuid4()),
                clinic_id=current_user.clinic_id,
                token_id=token.id,
                previous_status=old_status,
                new_status="CANCELLED",
                triggered_by_user_id=current_user.id,
                event_reason=f"Appointment cancelled: {payload.cancellation_reason}",
                created_at=datetime.now(timezone.utc),
            )
            db.add(q_event)

        db.commit()

        log_audit_event(
            db=db,
            action="APPOINTMENT_CANCELLED",
            resource_type="appointment",
            resource_id=apt.id,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=current_user.clinic_id,
            details={
                "patient_id": apt.patient_id,
                "doctor_id": apt.doctor_id,
                "cancellation_reason": payload.cancellation_reason,
            },
        )
        db.commit()

        db.refresh(apt)

        try:
            from app.services.queue_service import _safe_broadcast
            from app.services.notification_service import NotificationService

            _safe_broadcast(
                clinic_id=current_user.clinic_id,
                channel="tv",
                message={
                    "event": "APPOINTMENT_UPDATED",
                    "clinic_id": current_user.clinic_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "data": {"doctor_id": apt.doctor_id, "appointment_id": apt.id, "status": "CANCELLED"},
                },
            )
            NotificationService.emit_appointment_cancellation(
                db=db,
                clinic_id=current_user.clinic_id,
                appointment_id=apt.id,
                patient_id=apt.patient_id,
                doctor_name=apt.doctor.name if apt.doctor else "Doctor",
                appt_date=apt.appointment_date,
                reason=payload.cancellation_reason,
            )
        except Exception:
            db.rollback()

        return _build_appointment_response(apt)

    @staticmethod
    def reschedule_appointment(
        db: Session,
        appointment_id: str,
        payload: AppointmentReschedule,
        current_user: User,
    ) -> AppointmentResponse:
        """
        Reschedules an existing appointment to a new date and time slot.
        Cancels the existing slot and atomically books the new slot with audit history.
        """
        old_apt = (
            db.query(Appointment)
            .filter(Appointment.id == appointment_id, Appointment.clinic_id == current_user.clinic_id)
            .with_for_update()
            .first()
        )
        if not old_apt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        # Patient ownership check
        user_roles = _get_user_roles(current_user)
        if "PATIENT" in user_roles and not user_roles.intersection({"OWNER", "SYSTEM_ADMIN", "RECEPTIONIST"}):
            patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
            if not patient or patient.id != old_apt.patient_id:
                raise HTTPException(status_code=403, detail="You do not have permission to reschedule this appointment")

        if old_apt.status in ["CANCELLED", "COMPLETED", "CHECKED_IN"]:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot reschedule appointment with status '{old_apt.status}'",
            )

        # Book new appointment with same doctor and patient
        book_payload = AppointmentCreate(
            doctor_id=old_apt.doctor_id,
            patient_id=old_apt.patient_id,
            appointment_date=payload.new_appointment_date,
            slot_start_time=payload.new_slot_start_time,
            slot_end_time=payload.new_slot_end_time,
            source=old_apt.source,
            reason=old_apt.reason,
        )

        # Cancel old appointment
        old_apt.status = "CANCELLED"
        old_apt.cancellation_reason = f"Rescheduled to {payload.new_appointment_date} {payload.new_slot_start_time}: {payload.reschedule_reason}"

        old_token = db.query(Token).filter(Token.appointment_id == old_apt.id).with_for_update().first()
        if old_token:
            old_token.status = "CANCELLED"
            q_event = QueueEvent(
                id=str(uuid.uuid4()),
                clinic_id=current_user.clinic_id,
                token_id=old_token.id,
                previous_status="RESERVED",
                new_status="CANCELLED",
                triggered_by_user_id=current_user.id,
                event_reason=f"Rescheduled to {payload.new_appointment_date}",
                created_at=datetime.now(timezone.utc),
            )
            db.add(q_event)

        db.flush()

        # Book new appointment
        new_apt_res = AppointmentService.book_appointment(
            db=db,
            payload=book_payload,
            current_user=current_user,
            clinic_id=current_user.clinic_id,
        )

        # Update rescheduled_from_id on the newly created appointment
        new_apt = db.query(Appointment).filter(Appointment.id == new_apt_res.id).first()
        if new_apt:
            new_apt.rescheduled_from_id = old_apt.id
            db.commit()
            db.refresh(new_apt)
            return _build_appointment_response(new_apt)

        return new_apt_res

    @staticmethod
    def mark_no_show(
        db: Session,
        appointment_id: str,
        current_user: User,
    ) -> AppointmentResponse:
        """Marks an appointment as NO_SHOW if patient failed to arrive during slot window."""
        apt = (
            db.query(Appointment)
            .filter(Appointment.id == appointment_id, Appointment.clinic_id == current_user.clinic_id)
            .with_for_update()
            .first()
        )
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        if apt.status in ["COMPLETED", "CANCELLED"]:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot mark status '{apt.status}' as NO_SHOW",
            )

        apt.status = "NO_SHOW"
        token = db.query(Token).filter(Token.appointment_id == apt.id).first()
        if token:
            old_status = token.status
            token.status = "NO_SHOW"
            q_event = QueueEvent(
                id=str(uuid.uuid4()),
                clinic_id=current_user.clinic_id,
                token_id=token.id,
                previous_status=old_status,
                new_status="NO_SHOW",
                triggered_by_user_id=current_user.id,
                event_reason="Marked NO_SHOW due to absence at clinic",
                created_at=datetime.now(timezone.utc),
            )
            db.add(q_event)

        db.commit()

        log_audit_event(
            db=db,
            action="APPOINTMENT_NO_SHOW",
            resource_type="appointment",
            resource_id=apt.id,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=current_user.clinic_id,
            details={"patient_id": apt.patient_id, "doctor_id": apt.doctor_id},
        )
        db.commit()

        db.refresh(apt)

        try:
            from app.services.queue_service import _safe_broadcast

            _safe_broadcast(
                clinic_id=current_user.clinic_id,
                channel="tv",
                message={
                    "event": "APPOINTMENT_UPDATED",
                    "clinic_id": current_user.clinic_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "data": {"doctor_id": apt.doctor_id, "appointment_id": apt.id, "status": "NO_SHOW"},
                },
            )
        except Exception:
            pass

        return _build_appointment_response(apt)

    @staticmethod
    def get_appointment(
        db: Session,
        appointment_id: str,
        current_user: User,
    ) -> AppointmentResponse:
        """Retrieve single appointment detail with role security."""
        apt = (
            db.query(Appointment)
            .filter(Appointment.id == appointment_id, Appointment.clinic_id == current_user.clinic_id)
            .first()
        )
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        # Patient ABAC check
        user_roles = _get_user_roles(current_user)
        if "PATIENT" in user_roles and not user_roles.intersection({"OWNER", "SYSTEM_ADMIN", "RECEPTIONIST", "DOCTOR"}):
            patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
            if not patient or patient.id != apt.patient_id:
                raise HTTPException(status_code=403, detail="You do not have permission to view this appointment")

        return _build_appointment_response(apt)

    @staticmethod
    def list_appointments(
        db: Session,
        clinic_id: str,
        target_date: Optional[date] = None,
        doctor_id: Optional[str] = None,
        patient_id: Optional[str] = None,
        status_filter: Optional[str] = None,
        search_query: Optional[str] = None,
    ) -> List[AppointmentResponse]:
        """
        List appointments matching filters (defaults to today's appointments for clinic).
        Supports search across patient name, phone, UHID, and doctor name.
        """
        query = db.query(Appointment).filter(Appointment.clinic_id == clinic_id)

        if target_date:
            query = query.filter(Appointment.appointment_date == target_date)
        if doctor_id:
            query = query.filter(Appointment.doctor_id == doctor_id)
        if patient_id:
            query = query.filter(Appointment.patient_id == patient_id)
        if status_filter:
            query = query.filter(Appointment.status == status_filter)

        if search_query:
            clean_q = f"%{search_query.strip()}%"
            query = query.join(Appointment.patient).filter(
                or_(
                    Patient.full_name.ilike(clean_q),
                    Patient.phone.like(clean_q),
                    Patient.uhid.ilike(clean_q),
                )
            )

        query = query.order_by(Appointment.appointment_date.asc(), Appointment.slot_start_time.asc())
        apts = query.all()
        return [_build_appointment_response(a) for a in apts]

    @staticmethod
    def get_summary_kpi(
        db: Session,
        clinic_id: str,
        target_date: date,
    ) -> AppointmentSummaryResponse:
        """Computes summary statistics for clinic appointments on target date."""
        apts = (
            db.query(Appointment)
            .filter(Appointment.clinic_id == clinic_id, Appointment.appointment_date == target_date)
            .all()
        )

        total = len(apts)
        confirmed = sum(1 for a in apts if a.status == "CONFIRMED")
        checked_in = sum(1 for a in apts if a.status == "CHECKED_IN")
        pending = sum(1 for a in apts if a.status == "PENDING")
        completed = sum(1 for a in apts if a.status == "COMPLETED")
        cancelled = sum(1 for a in apts if a.status == "CANCELLED")
        no_show = sum(1 for a in apts if a.status == "NO_SHOW")

        return AppointmentSummaryResponse(
            target_date=target_date,
            total_appointments=total,
            confirmed=confirmed,
            checked_in=checked_in,
            pending=pending,
            completed=completed,
            cancelled=cancelled,
            no_show=no_show,
        )
