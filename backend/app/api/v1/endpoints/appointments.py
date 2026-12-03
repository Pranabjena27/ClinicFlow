"""
Appointment API Endpoints
Handles booking, calendar listing, physical arrival check-in, cancellation,
rescheduling, and no-show processing.
"""

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, get_current_user, get_optional_current_user
from app.database.session import get_db
from app.models.auth import User
from app.models.patient import Patient
from app.schemas.appointment import (
    AppointmentCancel,
    AppointmentCheckIn,
    AppointmentCreate,
    AppointmentReschedule,
    AppointmentResponse,
    AppointmentSummaryResponse,
)
from app.schemas.common import UnifiedResponse
from app.services.appointment_service import AppointmentService, _get_current_ist_datetime


router = APIRouter()


@router.post(
    "",
    response_model=UnifiedResponse[AppointmentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Book a new consultation appointment",
)
def book_appointment(
    payload: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> UnifiedResponse[AppointmentResponse]:
    """
    Public online booking and front-desk walk-in appointment scheduling.
    Pessimistic concurrency row-locking ensures no two simultaneous requests
    can claim the same remaining capacity or discrete slot.
    Pre-reserves a token in 'RESERVED' state (is_arrived=False).
    """
    apt = AppointmentService.book_appointment(
        db=db,
        payload=payload,
        current_user=current_user,
    )
    return UnifiedResponse(data=apt)


@router.get(
    "",
    response_model=UnifiedResponse[List[AppointmentResponse]],
    dependencies=[Depends(RequireRole("RECEPTIONIST", "DOCTOR", "OWNER", "SYSTEM_ADMIN"))],
    summary="List appointments for clinic with multi-criteria filters",
)
def list_appointments(
    target_date: Optional[date] = Query(None, description="Filter by date (YYYY-MM-DD). Defaults to today if omitted"),
    doctor_id: Optional[str] = Query(None, description="Filter by doctor UUID"),
    patient_id: Optional[str] = Query(None, description="Filter by patient UUID"),
    status: Optional[str] = Query(None, description="Filter by status (CONFIRMED, CHECKED_IN, CANCELLED, etc.)"),
    q: Optional[str] = Query(None, description="Search by patient name, phone, or UHID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[List[AppointmentResponse]]:
    """
    Lists appointments matching filters.
    If target_date is not specified, defaults to today in Asia/Kolkata timezone.
    """
    effective_date = target_date if target_date is not None else _get_current_ist_datetime().date()

    apts = AppointmentService.list_appointments(
        db=db,
        clinic_id=current_user.clinic_id,
        target_date=effective_date,
        doctor_id=doctor_id,
        patient_id=patient_id,
        status_filter=status,
        search_query=q,
    )
    return UnifiedResponse(data=apts)


@router.get(
    "/summary",
    response_model=UnifiedResponse[AppointmentSummaryResponse],
    dependencies=[Depends(RequireRole("RECEPTIONIST", "OWNER", "SYSTEM_ADMIN"))],
    summary="Get today's appointment KPI summary for reception desk",
)
def get_appointment_summary(
    target_date: Optional[date] = Query(None, description="Target date (defaults to today in IST)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[AppointmentSummaryResponse]:
    """Returns aggregated footfall and status counts for reception desk operations."""
    effective_date = target_date if target_date is not None else _get_current_ist_datetime().date()
    summary = AppointmentService.get_summary_kpi(
        db=db,
        clinic_id=current_user.clinic_id,
        target_date=effective_date,
    )
    return UnifiedResponse(data=summary)


@router.get(
    "/my",
    response_model=UnifiedResponse[List[AppointmentResponse]],
    summary="List current logged-in patient's appointments",
)
def get_my_appointments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[List[AppointmentResponse]]:
    """Retrieves all appointments belonging to the logged-in patient user."""
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        return UnifiedResponse(data=[])

    apts = AppointmentService.list_appointments(
        db=db,
        clinic_id=current_user.clinic_id,
        target_date=None,  # All dates (upcoming + past)
        patient_id=patient.id,
    )
    return UnifiedResponse(data=apts)


@router.get(
    "/{appointment_id}",
    response_model=UnifiedResponse[AppointmentResponse],
    summary="Get single appointment details",
)
def get_appointment(
    appointment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[AppointmentResponse]:
    """Retrieves single appointment details with RBAC/ABAC role enforcement."""
    apt = AppointmentService.get_appointment(
        db=db,
        appointment_id=appointment_id,
        current_user=current_user,
    )
    return UnifiedResponse(data=apt)


@router.post(
    "/{appointment_id}/check-in",
    response_model=UnifiedResponse[AppointmentResponse],
    dependencies=[Depends(RequireRole("RECEPTIONIST", "PATIENT", "OWNER", "SYSTEM_ADMIN"))],
    summary="Physical arrival check-in (reception desk or self-check-in by authenticated patient)",
)
def check_in_appointment(
    appointment_id: str,
    payload: Optional[AppointmentCheckIn] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[AppointmentResponse]:
    """
    Confirms physical arrival of patient at clinic reception desk.
    Transitions appointment status to 'CHECKED_IN' and activates the reserved token
    to 'WAITING' (is_arrived=True), placing it into the doctor's live calling queue.
    """
    check_in_data = payload or AppointmentCheckIn()
    apt = AppointmentService.check_in_appointment(
        db=db,
        appointment_id=appointment_id,
        payload=check_in_data,
        current_user=current_user,
    )
    return UnifiedResponse(data=apt)


@router.patch(
    "/{appointment_id}/cancel",
    response_model=UnifiedResponse[AppointmentResponse],
    summary="Cancel an appointment",
)
def cancel_appointment(
    appointment_id: str,
    payload: AppointmentCancel,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[AppointmentResponse]:
    """
    Cancels an appointment, releases the reserved slot for other patients,
    and marks any pre-reserved token as CANCELLED.
    """
    apt = AppointmentService.cancel_appointment(
        db=db,
        appointment_id=appointment_id,
        payload=payload,
        current_user=current_user,
    )
    return UnifiedResponse(data=apt)


@router.post(
    "/{appointment_id}/reschedule",
    response_model=UnifiedResponse[AppointmentResponse],
    summary="Reschedule an appointment to a new date and time slot",
)
def reschedule_appointment(
    appointment_id: str,
    payload: AppointmentReschedule,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[AppointmentResponse]:
    """
    Reschedules an existing appointment to a new date and slot.
    Cancels the old appointment and atomically confirms the new appointment.
    """
    apt = AppointmentService.reschedule_appointment(
        db=db,
        appointment_id=appointment_id,
        payload=payload,
        current_user=current_user,
    )
    return UnifiedResponse(data=apt)


@router.post(
    "/{appointment_id}/no-show",
    response_model=UnifiedResponse[AppointmentResponse],
    dependencies=[Depends(RequireRole("RECEPTIONIST", "OWNER", "SYSTEM_ADMIN"))],
    summary="Mark appointment as NO_SHOW",
)
def mark_no_show(
    appointment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedResponse[AppointmentResponse]:
    """Marks patient as NO_SHOW if they failed to arrive for their scheduled consultation."""
    apt = AppointmentService.mark_no_show(
        db=db,
        appointment_id=appointment_id,
        current_user=current_user,
    )
    return UnifiedResponse(data=apt)

