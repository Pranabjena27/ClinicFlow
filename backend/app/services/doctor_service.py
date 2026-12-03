"""
Doctor, Specialty, Schedule, and Leave Management Service Layer
Enforces Rule 2 (Modular Monolith Service Layer), Rule 10 (SQL Transactions),
and comprehensive schedule and leave conflict validation.
"""

from datetime import date, datetime, time, timedelta
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo
import uuid
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.core.security import hash_password
from app.models.appointment import Appointment
from app.models.auth import Role, User, UserRole
from app.models.doctor import Doctor, DoctorLeave, DoctorSchedule, DoctorSpecialty, Specialty
from app.schemas.doctor import (
    DoctorAvailableSlotsResponse,
    DoctorCreate,
    DoctorDetailResponse,
    DoctorLeaveCreate,
    DoctorLeaveResponse,
    DoctorQueueSettingsUpdate,
    DoctorScheduleCreate,
    DoctorScheduleResponse,
    DoctorScheduleUpdate,
    DoctorSpecialtyAssign,
    DoctorSpecialtyResponse,
    DoctorSummaryResponse,
    DoctorUpdate,
    SpecialtyCreate,
    SpecialtyResponse,
    SpecialtyUpdate,
    TimeSlotItem,
)

DAYS_MAP = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAYS_SHORT_MAP = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _parse_time_str(time_str: str) -> time:
    """Parses HH:MM or HH:MM:SS string to time object."""
    parts = time_str.strip().split(":")
    if len(parts) == 2:
        return time(hour=int(parts[0]), minute=int(parts[1]))
    elif len(parts) == 3:
        return time(hour=int(parts[0]), minute=int(parts[1]), second=int(parts[2]))
    raise BadRequestException(f"Invalid time format '{time_str}', expected HH:MM or HH:MM:SS")


def _format_time_str(t: time) -> str:
    """Formats time object to HH:MM:SS."""
    return f"{t.hour:02d}:{t.minute:02d}:{t.second:02d}"


def _format_display_time(t: time) -> str:
    """Formats time to 12-hour AM/PM string (e.g. 09:00 AM)."""
    period = "AM" if t.hour < 12 else "PM"
    display_hour = t.hour if 1 <= t.hour <= 12 else (12 if t.hour == 0 else t.hour - 12)
    return f"{display_hour:02d}:{t.minute:02d} {period}"


class DoctorService:
    """Central business logic for specialties, doctor profiles, schedules, and leaves."""

    # -------------------------------------------------------------------------
    # 1. Specialty Operations
    # -------------------------------------------------------------------------
    @staticmethod
    def list_specialties(
        db: Session, clinic_id: str, is_active_only: bool = False
    ) -> List[SpecialtyResponse]:
        query = db.query(Specialty).filter(Specialty.clinic_id == clinic_id)
        if is_active_only:
            query = query.filter(Specialty.is_active == True)

        specialties = query.order_by(Specialty.name).all()
        result = []
        for s in specialties:
            doc_count = (
                db.query(func.count(DoctorSpecialty.id))
                .filter(DoctorSpecialty.specialty_id == s.id)
                .scalar()
                or 0
            )
            result.append(
                SpecialtyResponse(
                    id=s.id,
                    clinic_id=s.clinic_id,
                    name=s.name,
                    code=s.code,
                    description=s.description,
                    is_active=s.is_active,
                    doctor_count=doc_count,
                )
            )
        return result

    @staticmethod
    def create_specialty(
        db: Session, clinic_id: str, data: SpecialtyCreate
    ) -> SpecialtyResponse:
        code_upper = data.code.upper().strip()
        existing = (
            db.query(Specialty)
            .filter(Specialty.clinic_id == clinic_id, Specialty.code == code_upper)
            .first()
        )
        if existing:
            raise ConflictException(f"Specialty with code '{code_upper}' already exists in this clinic.")

        specialty = Specialty(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            name=data.name.strip(),
            code=code_upper,
            description=data.description,
            is_active=data.is_active,
        )
        db.add(specialty)
        db.commit()
        db.refresh(specialty)
        return SpecialtyResponse(
            id=specialty.id,
            clinic_id=specialty.clinic_id,
            name=specialty.name,
            code=specialty.code,
            description=specialty.description,
            is_active=specialty.is_active,
            doctor_count=0,
        )

    @staticmethod
    def update_specialty(
        db: Session, specialty_id: str, data: SpecialtyUpdate
    ) -> SpecialtyResponse:
        specialty = db.query(Specialty).filter(Specialty.id == specialty_id).first()
        if not specialty:
            raise NotFoundException("Specialty", specialty_id)

        if data.code is not None:
            code_upper = data.code.upper().strip()
            existing = (
                db.query(Specialty)
                .filter(
                    Specialty.clinic_id == specialty.clinic_id,
                    Specialty.code == code_upper,
                    Specialty.id != specialty_id,
                )
                .first()
            )
            if existing:
                raise ConflictException(f"Specialty code '{code_upper}' is already in use.")
            specialty.code = code_upper

        if data.name is not None:
            specialty.name = data.name.strip()
        if data.description is not None:
            specialty.description = data.description
        if data.is_active is not None:
            specialty.is_active = data.is_active

        db.commit()
        db.refresh(specialty)
        doc_count = (
            db.query(func.count(DoctorSpecialty.id))
            .filter(DoctorSpecialty.specialty_id == specialty.id)
            .scalar()
            or 0
        )
        return SpecialtyResponse(
            id=specialty.id,
            clinic_id=specialty.clinic_id,
            name=specialty.name,
            code=specialty.code,
            description=specialty.description,
            is_active=specialty.is_active,
            doctor_count=doc_count,
        )

    # -------------------------------------------------------------------------
    # 2. Doctor Master Profile Operations
    # -------------------------------------------------------------------------
    @staticmethod
    def list_doctors(
        db: Session,
        clinic_id: str,
        specialty_id: Optional[str] = None,
        is_available_only: bool = False,
        search: Optional[str] = None,
    ) -> List[DoctorSummaryResponse]:
        today = datetime.now().date()
        query = db.query(Doctor).filter(Doctor.clinic_id == clinic_id)

        if is_available_only:
            query = query.filter(Doctor.is_active == True, Doctor.status != "OFF_DUTY")

        if specialty_id:
            query = query.join(DoctorSpecialty).filter(DoctorSpecialty.specialty_id == specialty_id)

        if search:
            search_term = f"%{search.strip()}%"
            query = query.join(User).filter(
                or_(
                    User.full_name.ilike(search_term),
                    Doctor.qualification.ilike(search_term),
                    Doctor.room_number.ilike(search_term),
                )
            )

        doctors = query.order_by(Doctor.room_number).all()
        result = []

        for doc in doctors:
            user = doc.user
            # Check if doctor is on leave today
            active_leave = (
                db.query(DoctorLeave)
                .filter(
                    DoctorLeave.doctor_id == doc.id,
                    DoctorLeave.start_date <= today,
                    DoctorLeave.end_date >= today,
                    DoctorLeave.is_approved == True,
                )
                .first()
            )

            is_available = doc.is_active and doc.status != "OFF_DUTY" and (active_leave is None)

            # If patient portal requests only available doctors, skip those on leave
            if is_available_only and not is_available:
                continue

            # Specialties mapping
            doc_specs = []
            primary_spec = None
            for ds in doc.specialties:
                spec_dto = DoctorSpecialtyResponse(
                    specialty_id=ds.specialty.id,
                    name=ds.specialty.name,
                    code=ds.specialty.code,
                    is_primary=ds.is_primary,
                )
                doc_specs.append(spec_dto)
                if ds.is_primary:
                    primary_spec = spec_dto

            if not primary_spec and doc_specs:
                primary_spec = doc_specs[0]

            # Working days summary
            active_days_set = {
                DAYS_SHORT_MAP[s.day_of_week] for s in doc.schedules if s.is_active
            }
            ordered_active_days = [d for d in DAYS_SHORT_MAP if d in active_days_set]

            leave_notice = None
            if active_leave:
                leave_notice = f"On Leave: {active_leave.reason} ({active_leave.start_date} to {active_leave.end_date})"

            result.append(
                DoctorSummaryResponse(
                    id=doc.id,
                    full_name=user.full_name if user else "Dr. Unknown",
                    qualification=doc.qualification,
                    room_number=doc.room_number,
                    consultation_fee=float(doc.consultation_fee),
                    avg_consult_minutes=doc.avg_consult_minutes,
                    status=doc.status,
                    is_active=doc.is_active,
                    is_available=is_available,
                    primary_specialty=primary_spec,
                    specialties=doc_specs,
                    active_working_days=ordered_active_days,
                    leave_notice=leave_notice,
                )
            )

        return result

    @staticmethod
    def get_doctor_detail(db: Session, doctor_id: str) -> DoctorDetailResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        user = doc.user
        today = datetime.now().date()

        # Check leaves
        active_leave = (
            db.query(DoctorLeave)
            .filter(
                DoctorLeave.doctor_id == doc.id,
                DoctorLeave.start_date <= today,
                DoctorLeave.end_date >= today,
                DoctorLeave.is_approved == True,
            )
            .first()
        )

        upcoming_leaves = (
            db.query(DoctorLeave)
            .filter(DoctorLeave.doctor_id == doc.id, DoctorLeave.end_date >= today)
            .order_by(DoctorLeave.start_date)
            .all()
        )

        # Specialties
        specs = [
            DoctorSpecialtyResponse(
                specialty_id=ds.specialty.id,
                name=ds.specialty.name,
                code=ds.specialty.code,
                is_primary=ds.is_primary,
            )
            for ds in doc.specialties
        ]

        # Schedules
        schedules = [
            DoctorScheduleResponse(
                id=s.id,
                doctor_id=s.doctor_id,
                day_of_week=s.day_of_week,
                day_name=DAYS_MAP[s.day_of_week],
                shift_name=s.shift_name,
                start_time=s.start_time,
                end_time=s.end_time,
                slot_duration_mins=s.slot_duration_mins,
                max_online_slots=s.max_online_slots,
                max_walkin_slots=s.max_walkin_slots,
                is_active=s.is_active,
            )
            for s in sorted(doc.schedules, key=lambda x: (x.day_of_week, x.start_time))
        ]

        leaves_dto = [
            DoctorLeaveResponse(
                id=l.id,
                doctor_id=l.doctor_id,
                clinic_id=l.clinic_id,
                start_date=l.start_date,
                end_date=l.end_date,
                reason=l.reason,
                leave_type=l.leave_type,
                is_approved=l.is_approved,
                created_at=l.created_at,
            )
            for l in upcoming_leaves
        ]

        return DoctorDetailResponse(
            id=doc.id,
            user_id=doc.user_id,
            full_name=user.full_name if user else "",
            email=user.email if user else None,
            phone=user.phone if user else "",
            medical_reg_no=doc.medical_reg_no,
            qualification=doc.qualification,
            room_number=doc.room_number,
            consultation_fee=float(doc.consultation_fee),
            avg_consult_minutes=doc.avg_consult_minutes,
            status=doc.status,
            is_active=doc.is_active,
            daily_token_limit=doc.daily_token_limit,
            auto_call_next=doc.auto_call_next,
            buffer_minutes=doc.buffer_minutes,
            specialties=specs,
            schedules=schedules,
            upcoming_leaves=leaves_dto,
            is_on_leave=active_leave is not None,
        )

    @staticmethod
    def create_doctor(db: Session, clinic_id: str, data: DoctorCreate) -> DoctorDetailResponse:
        # 1. Uniqueness checks
        existing_phone = db.query(User).filter(User.phone == data.phone).first()
        if existing_phone:
            raise ConflictException(f"Account with phone number '{data.phone}' already exists.")

        existing_reg = (
            db.query(Doctor)
            .filter(Doctor.clinic_id == clinic_id, Doctor.medical_reg_no == data.medical_reg_no)
            .first()
        )
        if existing_reg:
            raise ConflictException(
                f"Doctor with medical registration '{data.medical_reg_no}' already exists in this clinic."
            )

        # 2. Verify primary specialty exists
        primary_spec = db.query(Specialty).filter(Specialty.id == data.primary_specialty_id).first()
        if not primary_spec:
            raise NotFoundException("Primary Specialty", data.primary_specialty_id)

        # 3. Create User account with Argon2id hash
        hashed_pwd = hash_password(data.password)
        user = User(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            full_name=data.full_name.strip(),
            email=data.email,
            phone=data.phone.strip(),
            hashed_password=hashed_pwd,
            role="DOCTOR",
            is_active=True,
        )
        db.add(user)
        db.flush()

        # Link in user_roles
        role_obj = db.query(Role).filter(Role.name == "DOCTOR").first()
        if role_obj:
            user_role = UserRole(
                id=str(uuid.uuid4()),
                user_id=user.id,
                role_id=role_obj.id,
                clinic_id=clinic_id,
            )
            db.add(user_role)

        # 4. Create Doctor Profile
        doctor = Doctor(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            user_id=user.id,
            medical_reg_no=data.medical_reg_no.strip(),
            qualification=data.qualification.strip(),
            room_number=data.room_number.strip(),
            consultation_fee=data.consultation_fee,
            avg_consult_minutes=data.avg_consult_minutes,
            status="AVAILABLE",
            is_active=True,
            daily_token_limit=data.daily_token_limit,
            auto_call_next=data.auto_call_next,
            buffer_minutes=data.buffer_minutes,
        )
        db.add(doctor)
        db.flush()

        # 5. Assign Primary Specialty
        primary_ds = DoctorSpecialty(
            id=str(uuid.uuid4()),
            doctor_id=doctor.id,
            specialty_id=primary_spec.id,
            is_primary=True,
        )
        db.add(primary_ds)

        # 6. Assign Secondary Specialties
        for sec_id in data.secondary_specialty_ids:
            if sec_id != primary_spec.id:
                sec_spec = db.query(Specialty).filter(Specialty.id == sec_id).first()
                if sec_spec:
                    sec_ds = DoctorSpecialty(
                        id=str(uuid.uuid4()),
                        doctor_id=doctor.id,
                        specialty_id=sec_spec.id,
                        is_primary=False,
                    )
                    db.add(sec_ds)

        # 7. Create Initial Schedules if provided
        if data.initial_schedules:
            for sched in data.initial_schedules:
                DoctorService._validate_schedule_conflict(db, doctor.id, sched.day_of_week, sched.start_time, sched.end_time)
                dsched = DoctorSchedule(
                    id=str(uuid.uuid4()),
                    doctor_id=doctor.id,
                    clinic_id=clinic_id,
                    day_of_week=sched.day_of_week,
                    shift_name=sched.shift_name,
                    start_time=sched.start_time,
                    end_time=sched.end_time,
                    slot_duration_mins=sched.slot_duration_mins,
                    max_online_slots=sched.max_online_slots,
                    max_walkin_slots=sched.max_walkin_slots,
                    is_active=sched.is_active,
                )
                db.add(dsched)

        db.commit()
        return DoctorService.get_doctor_detail(db, doctor.id)

    @staticmethod
    def update_doctor(db: Session, doctor_id: str, data: DoctorUpdate) -> DoctorDetailResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        user = doc.user

        if data.full_name is not None and user:
            user.full_name = data.full_name.strip()
        if data.email is not None and user:
            user.email = data.email
        if data.phone is not None and user:
            # Check phone uniqueness if changed
            if data.phone != user.phone:
                existing_p = db.query(User).filter(User.phone == data.phone, User.id != user.id).first()
                if existing_p:
                    raise ConflictException(f"Phone number '{data.phone}' already in use.")
                user.phone = data.phone.strip()

        if data.qualification is not None:
            doc.qualification = data.qualification.strip()
        if data.room_number is not None:
            doc.room_number = data.room_number.strip()
        if data.consultation_fee is not None:
            doc.consultation_fee = data.consultation_fee
        if data.avg_consult_minutes is not None:
            doc.avg_consult_minutes = data.avg_consult_minutes
        if data.status is not None:
            doc.status = data.status.upper().strip()
        if data.is_active is not None:
            doc.is_active = data.is_active
            if user:
                user.is_active = data.is_active
        if data.daily_token_limit is not None:
            doc.daily_token_limit = data.daily_token_limit
        if data.auto_call_next is not None:
            doc.auto_call_next = data.auto_call_next
        if data.buffer_minutes is not None:
            doc.buffer_minutes = data.buffer_minutes

        db.commit()
        return DoctorService.get_doctor_detail(db, doc.id)

    @staticmethod
    def update_queue_settings(
        db: Session, doctor_id: str, data: DoctorQueueSettingsUpdate
    ) -> DoctorDetailResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        if data.daily_token_limit is not None:
            doc.daily_token_limit = data.daily_token_limit
        if data.auto_call_next is not None:
            doc.auto_call_next = data.auto_call_next
        if data.buffer_minutes is not None:
            doc.buffer_minutes = data.buffer_minutes

        db.commit()
        return DoctorService.get_doctor_detail(db, doc.id)

    # -------------------------------------------------------------------------
    # 3. Specialty Assignment Operations
    # -------------------------------------------------------------------------
    @staticmethod
    def assign_specialty(
        db: Session, doctor_id: str, data: DoctorSpecialtyAssign
    ) -> DoctorSpecialtyResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        spec = db.query(Specialty).filter(Specialty.id == data.specialty_id).first()
        if not spec:
            raise NotFoundException("Specialty", data.specialty_id)

        existing = (
            db.query(DoctorSpecialty)
            .filter(DoctorSpecialty.doctor_id == doctor_id, DoctorSpecialty.specialty_id == spec.id)
            .first()
        )

        if data.is_primary:
            # Clear previous primary specialty flag
            db.query(DoctorSpecialty).filter(DoctorSpecialty.doctor_id == doctor_id).update(
                {"is_primary": False}
            )

        if existing:
            existing.is_primary = data.is_primary
            db.commit()
            return DoctorSpecialtyResponse(
                specialty_id=spec.id, name=spec.name, code=spec.code, is_primary=existing.is_primary
            )

        new_ds = DoctorSpecialty(
            id=str(uuid.uuid4()),
            doctor_id=doctor_id,
            specialty_id=spec.id,
            is_primary=data.is_primary,
        )
        db.add(new_ds)
        db.commit()
        return DoctorSpecialtyResponse(
            specialty_id=spec.id, name=spec.name, code=spec.code, is_primary=new_ds.is_primary
        )

    @staticmethod
    def remove_specialty(db: Session, doctor_id: str, specialty_id: str) -> None:
        ds = (
            db.query(DoctorSpecialty)
            .filter(DoctorSpecialty.doctor_id == doctor_id, DoctorSpecialty.specialty_id == specialty_id)
            .first()
        )
        if not ds:
            raise NotFoundException("Doctor Specialty Mapping", specialty_id)

        total_specs = db.query(DoctorSpecialty).filter(DoctorSpecialty.doctor_id == doctor_id).count()
        if total_specs <= 1:
            raise BadRequestException("Cannot remove doctor's only specialty. A doctor must have at least one specialty.")

        was_primary = ds.is_primary
        db.delete(ds)
        db.flush()

        # If primary was removed, promote another specialty to primary
        if was_primary:
            remaining = (
                db.query(DoctorSpecialty)
                .filter(DoctorSpecialty.doctor_id == doctor_id)
                .first()
            )
            if remaining:
                remaining.is_primary = True

        db.commit()

    # -------------------------------------------------------------------------
    # 4. Schedule Management & Overlap Conflict Validation
    # -------------------------------------------------------------------------
    @staticmethod
    def _validate_schedule_conflict(
        db: Session,
        doctor_id: str,
        day_of_week: int,
        start_time_str: str,
        end_time_str: str,
        exclude_schedule_id: Optional[str] = None,
    ) -> None:
        start_t = _parse_time_str(start_time_str)
        end_t = _parse_time_str(end_time_str)

        if start_t >= end_t:
            raise BadRequestException(f"Shift start time ({start_time_str}) must be before end time ({end_time_str}).")

        # Query existing active schedules for that doctor on that day
        query = db.query(DoctorSchedule).filter(
            DoctorSchedule.doctor_id == doctor_id,
            DoctorSchedule.day_of_week == day_of_week,
            DoctorSchedule.is_active == True,
        )
        if exclude_schedule_id:
            query = query.filter(DoctorSchedule.id != exclude_schedule_id)

        existing_shifts = query.all()
        for shift in existing_shifts:
            e_start = _parse_time_str(shift.start_time)
            e_end = _parse_time_str(shift.end_time)

            # Check overlap: (start_t < e_end) and (end_t > e_start)
            if start_t < e_end and end_t > e_start:
                raise ConflictException(
                    f"Schedule conflict on {DAYS_MAP[day_of_week]}: "
                    f"Proposed shift ({start_time_str} - {end_time_str}) overlaps with "
                    f"existing shift '{shift.shift_name}' ({shift.start_time} - {shift.end_time})."
                )

    @staticmethod
    def add_schedule(
        db: Session, doctor_id: str, clinic_id: str, data: DoctorScheduleCreate
    ) -> DoctorScheduleResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        DoctorService._validate_schedule_conflict(
            db, doctor_id, data.day_of_week, data.start_time, data.end_time
        )

        schedule = DoctorSchedule(
            id=str(uuid.uuid4()),
            doctor_id=doctor_id,
            clinic_id=clinic_id,
            day_of_week=data.day_of_week,
            shift_name=data.shift_name.strip(),
            start_time=_format_time_str(_parse_time_str(data.start_time)),
            end_time=_format_time_str(_parse_time_str(data.end_time)),
            slot_duration_mins=data.slot_duration_mins,
            max_online_slots=data.max_online_slots,
            max_walkin_slots=data.max_walkin_slots,
            is_active=data.is_active,
        )
        db.add(schedule)
        db.commit()
        db.refresh(schedule)
        return DoctorScheduleResponse(
            id=schedule.id,
            doctor_id=schedule.doctor_id,
            day_of_week=schedule.day_of_week,
            day_name=DAYS_MAP[schedule.day_of_week],
            shift_name=schedule.shift_name,
            start_time=schedule.start_time,
            end_time=schedule.end_time,
            slot_duration_mins=schedule.slot_duration_mins,
            max_online_slots=schedule.max_online_slots,
            max_walkin_slots=schedule.max_walkin_slots,
            is_active=schedule.is_active,
        )

    @staticmethod
    def delete_schedule(db: Session, schedule_id: str) -> None:
        sched = db.query(DoctorSchedule).filter(DoctorSchedule.id == schedule_id).first()
        if not sched:
            raise NotFoundException("Doctor Schedule", schedule_id)
        db.delete(sched)
        db.commit()

    # -------------------------------------------------------------------------
    # 5. Doctor Leave Management & Holiday Blocking
    # -------------------------------------------------------------------------
    @staticmethod
    def add_leave(
        db: Session, doctor_id: str, clinic_id: str, data: DoctorLeaveCreate
    ) -> DoctorLeaveResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        if data.end_date < data.start_date:
            raise BadRequestException(f"Leave end date ({data.end_date}) cannot be before start date ({data.start_date}).")

        # Conflict check: overlapping leaves for this doctor
        overlapping = (
            db.query(DoctorLeave)
            .filter(
                DoctorLeave.doctor_id == doctor_id,
                DoctorLeave.start_date <= data.end_date,
                DoctorLeave.end_date >= data.start_date,
                DoctorLeave.is_approved == True,
            )
            .first()
        )
        if overlapping:
            raise ConflictException(
                f"Doctor already has an approved leave from {overlapping.start_date} to {overlapping.end_date}."
            )

        leave = DoctorLeave(
            id=str(uuid.uuid4()),
            doctor_id=doctor_id,
            clinic_id=clinic_id,
            start_date=data.start_date,
            end_date=data.end_date,
            reason=data.reason.strip(),
            leave_type=data.leave_type.upper(),
            is_approved=True,
        )
        db.add(leave)
        db.commit()
        db.refresh(leave)
        return DoctorLeaveResponse(
            id=leave.id,
            doctor_id=leave.doctor_id,
            clinic_id=leave.clinic_id,
            start_date=leave.start_date,
            end_date=leave.end_date,
            reason=leave.reason,
            leave_type=leave.leave_type,
            is_approved=leave.is_approved,
            created_at=leave.created_at,
        )

    @staticmethod
    def delete_leave(db: Session, leave_id: str) -> None:
        leave = db.query(DoctorLeave).filter(DoctorLeave.id == leave_id).first()
        if not leave:
            raise NotFoundException("Doctor Leave", leave_id)
        db.delete(leave)
        db.commit()

    # -------------------------------------------------------------------------
    # 6. Slot Generation Algorithm (Schedule Shifts - Booked Slots - Leaves)
    # -------------------------------------------------------------------------
    @staticmethod
    def generate_available_slots(
        db: Session, doctor_id: str, target_date: date
    ) -> DoctorAvailableSlotsResponse:
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doc:
            raise NotFoundException("Doctor", doctor_id)

        day_of_week = target_date.weekday()  # 0=Monday, 6=Sunday
        day_name = DAYS_MAP[day_of_week]

        # 1. Doctor active check
        if not doc.is_active:
            return DoctorAvailableSlotsResponse(
                doctor_id=doc.id,
                doctor_name=doc.user.full_name if doc.user else "",
                date=target_date,
                day_name=day_name,
                is_on_leave=False,
                leave_reason="Doctor account is currently inactive",
                total_slots=0,
                available_slots=0,
                slots=[],
            )

        # 2. Check if doctor is on approved leave on target date
        leave = (
            db.query(DoctorLeave)
            .filter(
                DoctorLeave.doctor_id == doctor_id,
                DoctorLeave.start_date <= target_date,
                DoctorLeave.end_date >= target_date,
                DoctorLeave.is_approved == True,
            )
            .first()
        )
        if leave:
            return DoctorAvailableSlotsResponse(
                doctor_id=doc.id,
                doctor_name=doc.user.full_name if doc.user else "",
                date=target_date,
                day_name=day_name,
                is_on_leave=True,
                leave_reason=f"Doctor is on leave: {leave.reason}",
                total_slots=0,
                available_slots=0,
                slots=[],
            )

        # 3. Query active doctor schedules for this day of week
        schedules = (
            db.query(DoctorSchedule)
            .filter(
                DoctorSchedule.doctor_id == doctor_id,
                DoctorSchedule.day_of_week == day_of_week,
                DoctorSchedule.is_active == True,
            )
            .order_by(DoctorSchedule.start_time)
            .all()
        )

        if not schedules:
            return DoctorAvailableSlotsResponse(
                doctor_id=doc.id,
                doctor_name=doc.user.full_name if doc.user else "",
                date=target_date,
                day_name=day_name,
                is_on_leave=False,
                leave_reason=f"Doctor has no scheduled consultations on {day_name}s",
                total_slots=0,
                available_slots=0,
                slots=[],
            )

        # 4. Query existing appointments booked for this doctor on target date
        existing_apts = (
            db.query(Appointment)
            .filter(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_date == target_date,
                Appointment.status != "CANCELLED",
            )
            .all()
        )
        booked_times = {apt.slot_start_time for apt in existing_apts}

        # 5. Generate discrete time slots per shift
        now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
        today_ist = now_ist.date()
        slots: List[TimeSlotItem] = []
        for shift in schedules:
            slot_delta = timedelta(minutes=shift.slot_duration_mins)
            start_dt = datetime.combine(target_date, _parse_time_str(shift.start_time))
            end_dt = datetime.combine(target_date, _parse_time_str(shift.end_time))

            booked_online_in_shift = sum(
                1
                for apt in existing_apts
                if apt.source == "ONLINE"
                and apt.status in ("PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED")
                and apt.slot_start_time >= shift.start_time
                and apt.slot_end_time <= shift.end_time
            )
            is_shift_cap_reached = booked_online_in_shift >= shift.max_online_slots

            curr_dt = start_dt
            while curr_dt + slot_delta <= end_dt:
                slot_start_str = curr_dt.strftime("%H:%M:%S")
                slot_end_str = (curr_dt + slot_delta).strftime("%H:%M:%S")
                display_str = f"{_format_display_time(curr_dt.time())} - {_format_display_time((curr_dt + slot_delta).time())}"

                is_booked = slot_start_str in booked_times
                is_elapsed = target_date < today_ist or (
                    target_date == today_ist and curr_dt.time() <= now_ist.time()
                )

                if is_booked:
                    is_available = False
                    reason = "Already Booked"
                elif is_elapsed:
                    is_available = False
                    reason = "Slot Time Elapsed"
                elif is_shift_cap_reached:
                    is_available = False
                    reason = "Online Booking Cap Reached"
                else:
                    is_available = True
                    reason = None

                slots.append(
                    TimeSlotItem(
                        slot_start_time=slot_start_str,
                        slot_end_time=slot_end_str,
                        display_time=display_str,
                        shift_name=shift.shift_name,
                        is_available=is_available,
                        unavailability_reason=reason,
                    )
                )
                curr_dt += slot_delta

        total_count = len(slots)
        available_count = sum(1 for s in slots if s.is_available)

        return DoctorAvailableSlotsResponse(
            doctor_id=doc.id,
            doctor_name=doc.user.full_name if doc.user else "",
            date=target_date,
            day_name=day_name,
            is_on_leave=False,
            leave_reason=None,
            total_slots=total_count,
            available_slots=available_count,
            slots=slots,
        )

