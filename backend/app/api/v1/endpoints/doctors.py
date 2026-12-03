"""
Doctor Management API Endpoints
Enforces RBAC/ABAC:
- Owner/Admin: Full management (add, update, schedules, leaves, queue settings, activate/deactivate).
- Doctor: Manage own status, queue settings, schedules, leaves.
- Receptionist / Staff: View doctors and schedules.
- Patient / Waiting Room: View only available doctors and slots without sensitive administrative info.
"""

from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, get_current_user, get_optional_current_user
from app.core.exceptions import ForbiddenException, NotFoundException
from app.database.session import get_db
from app.models.auth import User
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.schemas.doctor import (
    DoctorAvailableSlotsResponse,
    DoctorCreate,
    DoctorDetailResponse,
    DoctorLeaveCreate,
    DoctorLeaveResponse,
    DoctorQueueSettingsUpdate,
    DoctorScheduleCreate,
    DoctorScheduleResponse,
    DoctorSpecialtyAssign,
    DoctorSpecialtyResponse,
    DoctorSummaryResponse,
    DoctorUpdate,
)
from app.services.doctor_service import DoctorService

router = APIRouter(prefix="/doctors", tags=["Doctors"])


def _check_doctor_management_access(doctor_id: str, current_user: User, db: Session) -> Doctor:
    """
    Ensures caller is SYSTEM_ADMIN, same-clinic OWNER, or the DOCTOR themself.
    """
    doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if not doc:
        raise NotFoundException("Doctor", doctor_id)

    if current_user.role == "SYSTEM_ADMIN":
        return doc

    if doc.clinic_id != current_user.clinic_id:
        raise ForbiddenException("Cross-clinic doctor profile management is forbidden.")

    if current_user.role == "OWNER":
        return doc

    if current_user.role == "DOCTOR" and doc.user_id == current_user.id:
        return doc

    raise ForbiddenException("You are not authorized to manage this doctor's profile or schedules.")


# -----------------------------------------------------------------------------
# 1. Doctor Directory & Profiles
# -----------------------------------------------------------------------------
@router.get("", response_model=List[DoctorSummaryResponse])
def list_doctors(
    specialty_id: Optional[str] = Query(default=None),
    is_available_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> List[DoctorSummaryResponse]:
    """
    List doctors in the clinic.
    Public directory callers, Patients, and TV Displays only view active/available doctors.
    """
    clinic_id = current_user.clinic_id if current_user and current_user.clinic_id else None
    if not clinic_id:
        clinic = db.query(Clinic).filter(Clinic.is_active == True).first()
        if not clinic:
            raise HTTPException(status_code=404, detail="No active clinic found.")
        clinic_id = clinic.id
    available_filter = is_available_only or (not current_user) or (current_user.role in ("PATIENT", "TV_DISPLAY"))
    return DoctorService.list_doctors(
        db=db,
        clinic_id=clinic_id,
        specialty_id=specialty_id,
        is_available_only=available_filter,
        search=search,
    )


@router.get("/{doctor_id}", response_model=DoctorDetailResponse)
def get_doctor_detail(
    doctor_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Get full doctor details including specialties, schedules, and leaves.
    """
    return DoctorService.get_doctor_detail(db=db, doctor_id=doctor_id)


@router.post(
    "",
    response_model=DoctorDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def create_doctor(
    data: DoctorCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Create a new doctor account, profile, specialties, and schedules (Owner & Admin only).
    """
    return DoctorService.create_doctor(
        db=db, clinic_id=current_user.clinic_id, data=data
    )


@router.patch("/{doctor_id}", response_model=DoctorDetailResponse)
def update_doctor(
    doctor_id: str,
    data: DoctorUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Update doctor profile.
    Owner/Admin can update all fields.
    Doctors can only update their own contact info, qualification, and status.
    """
    doc = _check_doctor_management_access(doctor_id, current_user, db)

    # If DOCTOR role, prevent changing room, fees, or active status
    if current_user.role == "DOCTOR":
        if data.room_number is not None and data.room_number != doc.room_number:
            raise ForbiddenException("Only clinic administrators can change consultation room assignment.")
        if data.consultation_fee is not None and data.consultation_fee != doc.consultation_fee:
            raise ForbiddenException("Only clinic administrators can modify consultation fees.")
        if data.is_active is not None and data.is_active != doc.is_active:
            raise ForbiddenException("Only clinic administrators can deactivate or activate doctor accounts.")

    return DoctorService.update_doctor(db=db, doctor_id=doctor_id, data=data)


@router.patch("/{doctor_id}/status", response_model=DoctorDetailResponse)
def update_doctor_status(
    doctor_id: str,
    status: str = Query(..., description="AVAILABLE, ON_BREAK, OFF_DUTY, IN_CONSULTATION"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Quick status toggle for doctor availability (Doctor self or Owner/Admin).
    """
    _check_doctor_management_access(doctor_id, current_user, db)
    return DoctorService.update_doctor(
        db=db, doctor_id=doctor_id, data=DoctorUpdate(status=status)
    )


@router.patch(
    "/{doctor_id}/deactivate",
    response_model=DoctorDetailResponse,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def deactivate_doctor(
    doctor_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Deactivate doctor account and profile (Owner/Admin only).
    """
    return DoctorService.update_doctor(
        db=db, doctor_id=doctor_id, data=DoctorUpdate(is_active=False, status="OFF_DUTY")
    )


@router.patch(
    "/{doctor_id}/activate",
    response_model=DoctorDetailResponse,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def activate_doctor(
    doctor_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Reactivate doctor account and profile (Owner/Admin only).
    """
    return DoctorService.update_doctor(
        db=db, doctor_id=doctor_id, data=DoctorUpdate(is_active=True, status="AVAILABLE")
    )


# -----------------------------------------------------------------------------
# 2. Specialty Assignment
# -----------------------------------------------------------------------------
@router.post(
    "/{doctor_id}/specialties",
    response_model=DoctorSpecialtyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def assign_specialty_to_doctor(
    doctor_id: str,
    data: DoctorSpecialtyAssign,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorSpecialtyResponse:
    """
    Assign primary or secondary specialty to doctor (Owner/Admin only).
    """
    return DoctorService.assign_specialty(db=db, doctor_id=doctor_id, data=data)


@router.delete(
    "/{doctor_id}/specialties/{specialty_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def remove_specialty_from_doctor(
    doctor_id: str,
    specialty_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """
    Remove secondary specialty from doctor (Owner/Admin only).
    Cannot remove doctor's only specialty.
    """
    DoctorService.remove_specialty(db=db, doctor_id=doctor_id, specialty_id=specialty_id)


# -----------------------------------------------------------------------------
# 3. Schedule Management
# -----------------------------------------------------------------------------
@router.post(
    "/{doctor_id}/schedules",
    response_model=DoctorScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_doctor_schedule(
    doctor_id: str,
    data: DoctorScheduleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorScheduleResponse:
    """
    Add weekly schedule shift for doctor (Owner/Admin or doctor themself).
    Validates against shift overlaps on the same day (HTTP 409).
    """
    _check_doctor_management_access(doctor_id, current_user, db)
    return DoctorService.add_schedule(
        db=db, doctor_id=doctor_id, clinic_id=current_user.clinic_id, data=data
    )


@router.delete(
    "/{doctor_id}/schedules/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_doctor_schedule(
    doctor_id: str,
    schedule_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """
    Remove a schedule shift (Owner/Admin or doctor themself).
    """
    _check_doctor_management_access(doctor_id, current_user, db)
    DoctorService.delete_schedule(db=db, schedule_id=schedule_id)


# -----------------------------------------------------------------------------
# 4. Doctor Leave & Holiday Management
# -----------------------------------------------------------------------------
@router.post(
    "/{doctor_id}/leaves",
    response_model=DoctorLeaveResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_doctor_leave(
    doctor_id: str,
    data: DoctorLeaveCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorLeaveResponse:
    """
    Record doctor leave/holiday (Owner/Admin or doctor themself).
    Blocks appointment booking and token generation during the leave period.
    """
    _check_doctor_management_access(doctor_id, current_user, db)
    return DoctorService.add_leave(
        db=db, doctor_id=doctor_id, clinic_id=current_user.clinic_id, data=data
    )


@router.delete(
    "/{doctor_id}/leaves/{leave_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_doctor_leave(
    doctor_id: str,
    leave_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """
    Cancel an upcoming leave (Owner/Admin or doctor themself).
    """
    _check_doctor_management_access(doctor_id, current_user, db)
    DoctorService.delete_leave(db=db, leave_id=leave_id)


# -----------------------------------------------------------------------------
# 5. Queue Settings
# -----------------------------------------------------------------------------
@router.patch("/{doctor_id}/queue-settings", response_model=DoctorDetailResponse)
def update_doctor_queue_settings(
    doctor_id: str,
    data: DoctorQueueSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorDetailResponse:
    """
    Configure individual queue settings (daily token limit, auto-call next, buffer minutes).
    Permitted for Owner/Admin or doctor themself.
    """
    _check_doctor_management_access(doctor_id, current_user, db)
    return DoctorService.update_queue_settings(
        db=db, doctor_id=doctor_id, data=data
    )


# -----------------------------------------------------------------------------
# 6. Real-Time Slot Generation & Availability
# -----------------------------------------------------------------------------
@router.get("/{doctor_id}/slots", response_model=DoctorAvailableSlotsResponse)
def get_doctor_available_slots(
    doctor_id: str,
    date_str: Optional[str] = Query(default=None, alias="date", description="Target date YYYY-MM-DD"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> DoctorAvailableSlotsResponse:
    """
    Compute real-time available time slots for booking on target date.
    Calculates shift intervals minus booked appointments and checks doctor leaves.
    """
    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            target_date = datetime.now().date()
    else:
        target_date = datetime.now().date()

    return DoctorService.generate_available_slots(
        db=db, doctor_id=doctor_id, target_date=target_date
    )

