"""
Prescription API & Authenticity Verification Endpoints
Tamper-evident verification of digital prescriptions.
"""

import hmac
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.auth import User
from app.models.emr import Prescription
from app.schemas.emr import PrescriptionItemResponse, PrescriptionResponse

router = APIRouter()


@router.get("/{rx_number}/verify")
def verify_prescription(
    rx_number: str,
    sig: Optional[str] = Query(None, description="Cryptographic signature slice from QR code"),
    db: Session = Depends(get_db),
):
    """
    Public read-only verification endpoint for QR code scanned from physical/digital prescription.
    Confirms cryptographic signature authenticity, clinic authenticity, and issuance status.
    PHI is masked for privacy.
    """
    prescription = (
        db.query(Prescription)
        .filter(Prescription.rx_number == rx_number)
        .first()
    )
    if not prescription:
        raise HTTPException(status_code=404, detail="Prescription not found or invalid QR code")

    # Verify cryptographic signature slice (requires minimum 12 hex characters)
    is_valid_sig = False
    clean_sig = (sig or "").strip()
    if len(clean_sig) >= 12 and prescription.digital_signature_hash:
        expected_prefix = prescription.digital_signature_hash[: len(clean_sig)]
        is_valid_sig = hmac.compare_digest(expected_prefix, clean_sig)

    patient = prescription.patient
    doctor = prescription.doctor

    # Masked patient name for public verification
    parts = (patient.full_name or "Unknown").split()
    masked_name = " ".join([p[0] + "***" for p in parts if p])

    return {
        "status": "VALID" if is_valid_sig and prescription.is_finalized else "SIGNATURE_MISSING_OR_INVALID",
        "rx_number": prescription.rx_number,
        "is_authentic": is_valid_sig,
        "is_finalized": prescription.is_finalized,
        "issued_at": prescription.created_at.isoformat(),
        "doctor_name": f"Dr. {doctor.name}" if doctor else None,
        "doctor_reg_no": doctor.medical_reg_no if doctor else None,
        "clinic_name": prescription.clinic.name if hasattr(prescription, "clinic") and prescription.clinic else "ClinicFlow Clinic",
        "patient_masked_name": masked_name,
        "patient_uhid": patient.uhid if patient else None,
        "item_count": len(prescription.items),
    }


@router.get("/{rx_number}", response_model=PrescriptionResponse)
def get_prescription(
    rx_number: str,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves full prescription details for authorized doctor, owner, or patient self.
    Receptionists are strictly prohibited (Rule 2.3).
    """
    if current_user.role in ("RECEPTIONIST", "TV_DISPLAY"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Receptionists and waiting room displays are strictly prohibited from viewing prescription records.",
        )

    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"

    p = (
        db.query(Prescription)
        .filter(Prescription.rx_number == rx_number, Prescription.clinic_id == current_user.clinic_id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Prescription not found")

    if current_user.role == "PATIENT":
        patient = p.patient
        if not patient or patient.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="You do not have permission to view this prescription.")

    items_dto = [
        PrescriptionItemResponse(
            id=itm.id,
            prescription_id=itm.prescription_id,
            drug_name=itm.drug_name,
            form=itm.form,
            strength=itm.strength,
            dose=itm.dose,
            frequency=itm.frequency,
            timing=itm.timing,
            duration_days=itm.duration_days,
            instructions=itm.instructions,
            total_quantity=itm.total_quantity,
            created_at=itm.created_at,
        )
        for itm in p.items
    ]

    return PrescriptionResponse(
        id=p.id,
        clinic_id=p.clinic_id,
        consultation_id=p.consultation_id,
        doctor_id=p.doctor_id,
        doctor_name=p.doctor.name if p.doctor else None,
        doctor_reg_no=p.doctor.medical_reg_no if p.doctor else None,
        patient_id=p.patient_id,
        patient_name=p.patient.full_name if p.patient else None,
        patient_uhid=p.patient.uhid if p.patient else None,
        rx_number=p.rx_number,
        digital_signature_hash=p.digital_signature_hash,
        qr_verification_code=p.qr_verification_code,
        is_finalized=p.is_finalized,
        created_at=p.created_at,
        items=items_dto,
    )
