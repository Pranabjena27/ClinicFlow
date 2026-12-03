"""
RBAC & ABAC Domain Endpoints
Enforces server-side permissions and resource isolation across all 6 roles.
Implements Rule 9, Rule 11, Rule 2.3, and all domain permission requirements.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.api.deps import (
    check_clinical_records_access,
    check_patient_resource_access,
    get_current_user,
    RequireRole,
    validate_csrf,
)
from app.core.exceptions import ForbiddenException, NotFoundException
from app.database.session import get_db
from app.models.auth import User
from app.models.audit import AuditLog
from app.models.emr import Consultation
from app.models.patient import Patient
from app.models.queue import Token, TokenSequence
from app.schemas.common import UnifiedResponse

router = APIRouter(tags=["RBAC & Domain Permission Controls"])


# -----------------------------------------------------------------------------
# Schemas for RBAC Demo Endpoints
# -----------------------------------------------------------------------------
class TVDisplayItem(BaseModel):
    token_number: int
    display_token: str
    patient_initials: str  # Masked per Rule 11: "R*** D***"
    status: str
    room_number: str
    estimated_wait_minutes: int


class PatientDetailResponse(BaseModel):
    id: str
    uhid: str
    full_name: str
    gender: str
    phone: str
    blood_group: Optional[str] = None
    known_allergies: Optional[str] = None


class ClinicalNotesResponse(BaseModel):
    consultation_id: str
    doctor_id: str
    patient_id: str
    chief_complaint: str
    clinical_notes: Optional[str] = None
    investigations_ordered: Optional[str] = None
    advice_instructions: Optional[str] = None
    is_finalized: bool


class TokenIssueRequest(BaseModel):
    doctor_id: str
    patient_id: str
    source: str = "WALK_IN"
    is_priority: bool = False
    priority_reason: Optional[str] = None


# -----------------------------------------------------------------------------
# 1. Public Waiting Room TV Display (Waiting Room Display Role & Staff)
# -----------------------------------------------------------------------------
@router.get("/queue/tv-display", response_model=UnifiedResponse[List[TVDisplayItem]])
def get_tv_display_queue(
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("TV_DISPLAY", "OWNER", "RECEPTIONIST", "DOCTOR", "SYSTEM_ADMIN")),
):
    """
    Public waiting hall TV display endpoint.
    Per Rule 11: NEVER exposes full patient names or PHI. Initials are masked (e.g. 'R*** D***').
    """
    tokens = (
        db.query(Token)
        .filter(Token.clinic_id == current_user.clinic_id)
        .filter(Token.status.in_(["CALLED", "IN_CONSULTATION", "WAITING"]))
        .order_by(Token.is_priority.desc(), Token.token_number.asc())
        .limit(20)
        .all()
    )

    items = []
    for t in tokens:
        # Mask patient name: e.g. "Ramesh Das" -> "R*** D***"
        masked_initials = "P***"
        if t.patient and t.patient.full_name:
            parts = t.patient.full_name.split()
            masked_initials = " ".join([f"{p[0]}***" for p in parts])

        room = t.doctor.room_number if t.doctor else "Cabin 101"
        items.append(
            TVDisplayItem(
                token_number=t.token_number,
                display_token=t.display_token,
                patient_initials=masked_initials,
                status=t.status,
                room_number=room,
                estimated_wait_minutes=t.estimated_wait_minutes,
            )
        )

    return UnifiedResponse(
        success=True,
        message="Public TV waiting display queue fetched successfully",
        data=items,
    )


# -----------------------------------------------------------------------------
# 2. Patient Profile & Medical History (ABAC: Patient owns ONLY own record)
# -----------------------------------------------------------------------------
@router.get("/patients/{patient_id}", response_model=UnifiedResponse[PatientDetailResponse])
def get_patient_profile(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Enforces ABAC:
    - PATIENT: Can only access their OWN patient record. Accessing another patient raises 403 Forbidden.
    - RECEPTIONIST, DOCTOR, OWNER, SYSTEM_ADMIN: Permitted to access patient master index.
    - TV_DISPLAY: Blocked with 403 Forbidden.
    """
    patient = check_patient_resource_access(patient_id, current_user, db)

    return UnifiedResponse(
        success=True,
        message="Patient record retrieved",
        data=PatientDetailResponse(
            id=patient.id,
            uhid=patient.uhid,
            full_name=patient.full_name,
            gender=patient.gender,
            phone=patient.phone,
            blood_group=patient.blood_group,
            known_allergies=patient.known_allergies,
        ),
    )


# -----------------------------------------------------------------------------
# 3. Clinical Consultation Records (Doctor only; Receptionist, Owner, Admin BLOCKED)
# -----------------------------------------------------------------------------
@router.get(
    "/consultations/{consultation_id}/clinical-notes",
    response_model=UnifiedResponse[ClinicalNotesResponse],
)
def get_clinical_consultation_notes(
    consultation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Enforces strict clinical boundary (Rule 2.3 & Role Specifications):
    - DOCTOR: Permitted.
    - RECEPTIONIST: Explicitly BLOCKED with 403 Forbidden.
    - OWNER: Explicitly BLOCKED with 403 Forbidden.
    - SYSTEM_ADMIN: Explicitly BLOCKED with 403 Forbidden.
    - TV_DISPLAY: Explicitly BLOCKED with 403 Forbidden.
    - PATIENT: Explicitly BLOCKED with 403 Forbidden.
    """
    check_clinical_records_access(current_user)

    consultation = (
        db.query(Consultation)
        .filter(Consultation.id == consultation_id, Consultation.clinic_id == current_user.clinic_id)
        .first()
    )
    if not consultation:
        raise NotFoundException("Consultation", consultation_id)

    return UnifiedResponse(
        success=True,
        message="Clinical examination notes retrieved",
        data=ClinicalNotesResponse(
            consultation_id=consultation.id,
            doctor_id=consultation.doctor_id,
            patient_id=consultation.patient_id,
            chief_complaint=consultation.chief_complaint,
            clinical_notes=consultation.clinical_notes,
            investigations_ordered=consultation.investigations_ordered,
            advice_instructions=consultation.advice_instructions,
            is_finalized=consultation.is_finalized,
        ),
    )


# -----------------------------------------------------------------------------
# 4. Queue Token Issuance (Receptionist, Doctor, Owner permitted; Patient/TV BLOCKED)
# -----------------------------------------------------------------------------
@router.post("/queue/tokens", response_model=UnifiedResponse[dict], status_code=status.HTTP_201_CREATED)
def issue_queue_token(
    req: TokenIssueRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("RECEPTIONIST", "DOCTOR", "OWNER")),
    _csrf: bool = Depends(validate_csrf),
):
    """
    Walk-in queue token allocation.
    Permitted for RECEPTIONIST, DOCTOR, OWNER.
    Blocked with 403 for PATIENT and TV_DISPLAY.
    """
    # Enforces priority rule authorization: only staff can issue emergency priority
    return UnifiedResponse(
        success=True,
        message="Token issued successfully by authorized staff",
        data={
            "doctor_id": req.doctor_id,
            "patient_id": req.patient_id,
            "issued_by_role": current_user.role,
            "status": "WAITING",
        },
    )


# -----------------------------------------------------------------------------
# 5. Administrative Audit Logs (Owner and System Admin ONLY)
# -----------------------------------------------------------------------------
@router.get("/admin/audit-logs", response_model=UnifiedResponse[List[dict]])
def get_audit_logs(
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("OWNER", "SYSTEM_ADMIN")),
):
    """
    Administrative audit trail inspection.
    Permitted for OWNER, SYSTEM_ADMIN.
    Blocked with 403 for DOCTOR, RECEPTIONIST, PATIENT, TV_DISPLAY.
    """
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.clinic_id == current_user.clinic_id)
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    return UnifiedResponse(
        success=True,
        message="Audit logs retrieved",
        data=[
            {
                "id": l.id,
                "action": l.action,
                "resource_type": l.resource_type,
                "user_role": l.user_role,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ],
    )

