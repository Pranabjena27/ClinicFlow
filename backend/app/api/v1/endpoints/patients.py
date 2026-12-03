"""
Patient Master Index (MPI) & Patient Management API Endpoints
Enforces RBAC & ABAC:
- Receptionist / Staff: Registration, search, view demographics, edit records with audit.
- Receptionist: Strictly BLOCKED from clinical consultation notes (Rule 2.3).
- Doctors & Clinic Owner: Full demographic and clinical history access.
- Patient: Can only access their own records.
- TV Display: Strictly forbidden from individual patient records (Rule 11).
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import (
    RequireRole,
    check_patient_resource_access,
    get_current_user,
)
from app.core.exceptions import ForbiddenException
from app.database.session import get_db
from app.models.auth import User
from app.schemas.patient import (
    DuplicateCheckRequest,
    DuplicateCheckResponse,
    PatientAppointmentHistoryItem,
    PatientConsultationHistoryItem,
    PatientCorrectionResponse,
    PatientCreate,
    PatientDetailResponse,
    PatientSummaryResponse,
    PatientUpdate,
)
from app.services.patient_service import PatientService

router = APIRouter(prefix="/patients", tags=["Patients & MPI"])


# -----------------------------------------------------------------------------
# 1. Patient Registration (Staff Walk-in)
# -----------------------------------------------------------------------------
@router.post(
    "",
    response_model=PatientDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequireRole("RECEPTIONIST", "NURSE", "DOCTOR", "OWNER", "SYSTEM_ADMIN"))],
)
def register_patient(
    data: PatientCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PatientDetailResponse:
    """
    Register a new patient at the clinic.
    - Generates unique Universal Health ID (CF-YYYYMM-XXXXX).
    - Permits family members to share phone number.
    - Records initial treatment consent and writes immutable audit log.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    return PatientService.register_patient(
        db=db,
        clinic_id=current_user.clinic_id,
        data=data,
        registered_by_user_id=current_user.id,
        client_ip=client_ip,
    )


# -----------------------------------------------------------------------------
# 2. Duplicate Detection
# -----------------------------------------------------------------------------
@router.post(
    "/check-duplicates",
    response_model=DuplicateCheckResponse,
    dependencies=[Depends(RequireRole("RECEPTIONIST", "NURSE", "DOCTOR", "OWNER", "SYSTEM_ADMIN"))],
)
def check_potential_duplicates(
    data: DuplicateCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DuplicateCheckResponse:
    """
    Identifies potential duplicate registrations before creating a record.
    Checks exact name/phone, family phone sharing, or matching name/DOB.
    Never merges automatically. Staff must verify identity.
    """
    return PatientService.detect_potential_duplicates(
        db=db, clinic_id=current_user.clinic_id, data=data
    )


# -----------------------------------------------------------------------------
# 3. Patient Master Index Search
# -----------------------------------------------------------------------------
@router.get(
    "",
    response_model=List[PatientSummaryResponse],
    dependencies=[Depends(RequireRole("RECEPTIONIST", "NURSE", "DOCTOR", "OWNER", "SYSTEM_ADMIN"))],
)
def search_patients(
    query: Optional[str] = Query(default=None, description="Universal search (UHID, Name, Phone, Email)"),
    phone: Optional[str] = Query(default=None, description="Filter by phone number"),
    uhid: Optional[str] = Query(default=None, description="Filter by exact or partial UHID"),
    name: Optional[str] = Query(default=None, description="Filter by name substring"),
    status: Optional[str] = Query(default=None, description="ACTIVE, INACTIVE, SUSPENDED"),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[PatientSummaryResponse]:
    """
    Search Master Patient Index (MPI) by UHID, patient name, or phone number.
    Family phone numbers return all registered household members.
    """
    return PatientService.search_patients(
        db=db,
        clinic_id=current_user.clinic_id,
        query=query,
        phone=phone,
        uhid=uhid,
        name=name,
        status_filter=status,
        limit=limit,
    )


# -----------------------------------------------------------------------------
# 4. Patient Profile & Demographics
# -----------------------------------------------------------------------------
@router.get("/{patient_id}", response_model=PatientDetailResponse)
def get_patient_profile(
    patient_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PatientDetailResponse:
    """
    Retrieve full demographic profile.
    Enforces ABAC: Patients can only view their own profile.
    TV Displays are strictly forbidden.
    """
    # Enforce tenancy and role isolation
    check_patient_resource_access(patient_id, current_user, db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    return PatientService.get_patient_detail(
        db=db,
        clinic_id=current_user.clinic_id,
        patient_id=patient_id,
        viewed_by_user_id=current_user.id,
        client_ip=client_ip,
    )


@router.patch("/{patient_id}", response_model=PatientDetailResponse)
def update_patient_profile(
    patient_id: str,
    data: PatientUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PatientDetailResponse:
    """
    Update patient profile details.
    Captures field-level record corrections in patient_corrections with reasons and audit logging.
    """
    check_patient_resource_access(patient_id, current_user, db)

    # Patients can only update their own contact details (cannot change clinical status)
    if current_user.role == "PATIENT" and data.status is not None:
        raise ForbiddenException("Patients cannot alter their administrative account status.")

    client_ip = request.client.host if request.client else "127.0.0.1"
    return PatientService.update_patient_profile(
        db=db,
        clinic_id=current_user.clinic_id,
        patient_id=patient_id,
        data=data,
        changed_by_user=current_user,
        client_ip=client_ip,
    )


# -----------------------------------------------------------------------------
# 5. Record Correction History
# -----------------------------------------------------------------------------
@router.get(
    "/{patient_id}/corrections",
    response_model=List[PatientCorrectionResponse],
    dependencies=[Depends(RequireRole("RECEPTIONIST", "NURSE", "DOCTOR", "OWNER", "SYSTEM_ADMIN"))],
)
def get_patient_correction_history(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[PatientCorrectionResponse]:
    """
    View chronological history of master record corrections for this patient.
    Shows what field changed, previous value, new value, reason, and editor staff ID.
    """
    check_patient_resource_access(patient_id, current_user, db)
    return PatientService.list_patient_corrections(
        db=db, clinic_id=current_user.clinic_id, patient_id=patient_id
    )


# -----------------------------------------------------------------------------
# 6. Patient Appointment History
# -----------------------------------------------------------------------------
@router.get("/{patient_id}/appointments", response_model=List[PatientAppointmentHistoryItem])
def get_patient_appointments(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[PatientAppointmentHistoryItem]:
    """
    View all scheduled, checked-in, and completed appointments for this patient.
    """
    check_patient_resource_access(patient_id, current_user, db)
    return PatientService.get_patient_appointments(
        db=db, clinic_id=current_user.clinic_id, patient_id=patient_id
    )


# -----------------------------------------------------------------------------
# 7. Patient Clinical Consultation History
# -----------------------------------------------------------------------------
@router.get("/{patient_id}/consultations", response_model=List[PatientConsultationHistoryItem])
def get_patient_consultations(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[PatientConsultationHistoryItem]:
    """
    View past clinical consultations, diagnoses, and prescriptions for this patient.
    SPECIAL RULE 2.3 & RECEPTIONIST BLOCK:
    Front-desk receptionists are strictly prohibited from accessing clinical data (HTTP 403 Forbidden).
    """
    # Receptionist Block (Rule 2.3)
    if current_user.role == "RECEPTIONIST":
        raise ForbiddenException("Receptionists are strictly prohibited from accessing clinical consultation records.")

    if current_user.role == "TV_DISPLAY":
        raise ForbiddenException("Public waiting displays cannot access patient clinical records.")

    check_patient_resource_access(patient_id, current_user, db)
    return PatientService.get_patient_consultations(
        db=db, clinic_id=current_user.clinic_id, patient_id=patient_id
    )

