"""
Specialty Management API Endpoints
Enforces RBAC (Owner/Admin for mutation, authenticated or public for listing).
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, get_current_user, get_optional_current_user
from app.database.session import get_db
from app.models.auth import User
from app.models.clinic import Clinic
from app.schemas.doctor import SpecialtyCreate, SpecialtyResponse, SpecialtyUpdate
from app.services.doctor_service import DoctorService

router = APIRouter(prefix="/specialties", tags=["Specialties"])


@router.get("", response_model=List[SpecialtyResponse])
def list_specialties(
    is_active_only: bool = Query(default=False),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> List[SpecialtyResponse]:
    """
    List all clinical specialties configured for the clinic.
    Public callers, patients, and TV displays only see active specialties.
    """
    clinic_id = current_user.clinic_id if current_user and current_user.clinic_id else None
    if not clinic_id:
        clinic = db.query(Clinic).filter(Clinic.is_active == True).first()
        if not clinic:
            raise HTTPException(status_code=404, detail="No active clinic found.")
        clinic_id = clinic.id
    active_filter = is_active_only or (not current_user) or current_user.role in ("PATIENT", "TV_DISPLAY")
    return DoctorService.list_specialties(
        db=db, clinic_id=clinic_id, is_active_only=active_filter
    )


@router.post(
    "",
    response_model=SpecialtyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def create_specialty(
    data: SpecialtyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SpecialtyResponse:
    """
    Create a new clinical specialty (Owner and System Admin only).
    """
    return DoctorService.create_specialty(
        db=db, clinic_id=current_user.clinic_id, data=data
    )


@router.patch(
    "/{specialty_id}",
    response_model=SpecialtyResponse,
    dependencies=[Depends(RequireRole("OWNER", "SYSTEM_ADMIN"))],
)
def update_specialty(
    specialty_id: str,
    data: SpecialtyUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SpecialtyResponse:
    """
    Update clinical specialty details or toggle active status.
    """
    return DoctorService.update_specialty(
        db=db, specialty_id=specialty_id, data=data
    )

