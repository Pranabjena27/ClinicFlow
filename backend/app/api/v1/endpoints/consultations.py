"""
Consultation & EMR API Endpoints
REST endpoints for clinical examinations, draft/finalize workflows,
patient medical histories, tamper-evident prescriptions, and addenda.

Enforces:
- Rule 2.3: Receptionist role is strictly shielded from clinical consultation records (HTTP 403).
- Rule 2.3: Immutability of finalized notes. Once finalized, records become permanently read-only.
- Rule 9: Server-side RBAC/ABAC on all endpoints via FastAPI dependency injection.
- Rule 10: Atomic SQL transactions wrapping finalization, prescription issuance, and token completion.
- Rule 15: Immutable audit logging on all PHI access and clinical modifications.
"""

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, get_current_user, get_db
from app.models.auth import User
from app.schemas.emr import (
    ConsultationAddendumCreate,
    ConsultationCreate,
    ConsultationFinalize,
    ConsultationResponse,
    DoctorCompletedConsultationItem,
    PatientMedicalHistoryResponse,
    PrescriptionResponse,
)
from app.services.consultation_service import ConsultationService

router = APIRouter()


def _set_no_cache_phi_headers(response: Response) -> None:
    """Enforces Rule 16: Never allow browser caching of Protected Health Information."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"


@router.post("/draft", response_model=ConsultationResponse)
def save_draft_consultation(
    payload: ConsultationCreate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("DOCTOR", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN")),
):
    """
    Saves or updates an ongoing draft clinical consultation.
    Does not finalize the record or complete the token.
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    _set_no_cache_phi_headers(response)
    return ConsultationService.save_draft_consultation(
        db=db,
        clinic_id=clinic_id,
        payload=payload,
        current_user=current_user,
    )


@router.post("/finalize", response_model=ConsultationResponse)
def finalize_consultation(
    payload: ConsultationFinalize,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("DOCTOR", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN")),
):
    """
    Explicitly saves and finalizes the consultation inside an atomic database transaction.
    Issues a tamper-evident digital prescription with HMAC digital signature and QR verification code.
    Atomically marks the associated queue token and appointment as COMPLETED.
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    _set_no_cache_phi_headers(response)
    return ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic_id,
        payload=payload,
        current_user=current_user,
    )


@router.post("/{consultation_id}/addendum", response_model=ConsultationResponse)
def add_consultation_addendum(
    consultation_id: str,
    payload: ConsultationAddendumCreate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("DOCTOR", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN")),
):
    """
    Appends a permanent, timestamped addendum to an already finalized consultation record.
    Finalized consultation notes are permanently immutable (Rule 2.3).
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    _set_no_cache_phi_headers(response)
    return ConsultationService.add_addendum(
        db=db,
        clinic_id=clinic_id,
        consultation_id=consultation_id,
        payload=payload,
        current_user=current_user,
    )


@router.get("/patient/{patient_id}/history", response_model=PatientMedicalHistoryResponse)
def get_patient_medical_history(
    patient_id: str,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves comprehensive EMR history: previous visits, past prescriptions, vitals, diagnoses.
    Strictly blocked for RECEPTIONIST role (HTTP 403 Forbidden per Special Rule 2.3).
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    _set_no_cache_phi_headers(response)
    return ConsultationService.get_patient_medical_history(
        db=db,
        clinic_id=clinic_id,
        patient_id=patient_id,
        current_user=current_user,
    )


@router.get("/doctor/{doctor_id}/completed-today", response_model=List[DoctorCompletedConsultationItem])
def get_doctor_completed_consultations(
    doctor_id: str,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("DOCTOR", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN")),
):
    """
    Lists all patient consultations completed by doctor today.
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    # Ensure doctor can only view their own completed list unless OWNER/ADMIN
    if current_user.role == "DOCTOR":
        from app.models.doctor import Doctor
        doc = db.query(Doctor).filter(Doctor.user_id == current_user.id, Doctor.clinic_id == clinic_id).first()
        if not doc or doc.id != doctor_id:
            raise HTTPException(status_code=403, detail="Doctors may only view their own completed consultations.")

    _set_no_cache_phi_headers(response)
    return ConsultationService.get_doctor_completed_consultations_today(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor_id,
    )


@router.get("/token/{token_id}", response_model=Optional[ConsultationResponse])
def get_consultation_by_token(
    token_id: str,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves draft or finalized consultation linked to a queue token.
    Strictly blocked for RECEPTIONIST role (HTTP 403 Forbidden).
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    _set_no_cache_phi_headers(response)
    return ConsultationService.get_consultation_by_token(
        db=db,
        clinic_id=clinic_id,
        token_id=token_id,
        current_user=current_user,
    )


@router.get("/{consultation_id}", response_model=ConsultationResponse)
def get_consultation_detail(
    consultation_id: str,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves complete clinical consultation detail.
    Strictly blocked for RECEPTIONIST role (HTTP 403 Forbidden).
    """
    clinic_id = current_user.clinic_id
    if not clinic_id:
        raise HTTPException(status_code=400, detail="User account is not bound to a clinic")

    _set_no_cache_phi_headers(response)
    return ConsultationService.get_consultation_detail(
        db=db,
        clinic_id=clinic_id,
        consultation_id=consultation_id,
        current_user=current_user,
    )
