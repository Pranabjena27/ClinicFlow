"""
Consultation & EMR Service Layer
Handles doctor clinical consultations, vital signs tracking, diagnostic coding,
tamper-evident digital prescriptions, addenda management, and atomic completion.

Enforces:
- Rule 2.3: Receptionist role is strictly shielded from clinical consultation records (HTTP 403).
- Rule 2.3: Immutability of finalized notes. Once finalized, records become permanently read-only.
- Rule 10: Atomic SQL transactions wrapping consultation finalization, prescription issuance, and token completion.
- Rule 15: Immutable audit logging on all PHI access and clinical modifications.
- Medical Safety Directives: No AI diagnoses, no invented medicines, doctor authorship strictly preserved.
"""

import hashlib
import hmac
import uuid
from datetime import date, datetime, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo
from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ForbiddenException, NotFoundException
from app.models.appointment import Appointment
from app.models.auth import User
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.emr import Consultation, Diagnosis, Prescription, PrescriptionItem, Vital
from app.models.patient import Patient
from app.models.queue import QueueEvent, Token
from app.schemas.emr import (
    ConsultationAddendumCreate,
    ConsultationCreate,
    ConsultationFinalize,
    ConsultationResponse,
    DiagnosisResponse,
    DoctorCompletedConsultationItem,
    PatientMedicalHistoryResponse,
    PrescriptionItemResponse,
    PrescriptionResponse,
    VitalCreate,
    VitalResponse,
)
from app.services.audit import log_audit_event
from app.services.queue_service import _safe_broadcast

CLINIC_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _get_current_ist_datetime() -> datetime:
    """Return current wall-clock datetime in Asia/Kolkata timezone."""
    return datetime.now(timezone.utc).astimezone(CLINIC_TIMEZONE)


def _compute_bmi(height_cm: Optional[float], weight_kg: Optional[float]) -> Optional[float]:
    """Calculate BMI: weight (kg) / (height (m) ^ 2)."""
    if not height_cm or not weight_kg or height_cm <= 0 or weight_kg <= 0:
        return None
    height_m = float(height_cm) / 100.0
    bmi_val = float(weight_kg) / (height_m * height_m)
    return round(bmi_val, 1)


def _generate_rx_number(db: Session, clinic_id: str) -> str:
    """Generates unique monotonic prescription number formatted as RX-YYYYMM-XXXXX."""
    now_ist = _get_current_ist_datetime()
    year_month = now_ist.strftime("%Y%m")
    prefix = f"RX-{year_month}-"

    # Count existing prescriptions in this month for clinic
    count = (
        db.query(Prescription)
        .filter(Prescription.clinic_id == clinic_id, Prescription.rx_number.like(f"{prefix}%"))
        .count()
    )
    for attempt in range(1, 100):
        candidate = f"{prefix}{count + attempt:05d}"
        exists = db.query(Prescription.id).filter(Prescription.rx_number == candidate).first()
        if not exists:
            return candidate
    return f"RX-{uuid.uuid4().hex[:10].upper()}"


def _compute_rx_hmac(secret_key: str, data_string: str) -> str:
    """Computes SHA-256 HMAC cryptographic signature for prescription tamper-evidence."""
    return hmac.new(secret_key.encode("utf-8"), data_string.encode("utf-8"), hashlib.sha256).hexdigest()


def _build_consultation_dto(c: Consultation) -> ConsultationResponse:
    """Converts SQLAlchemy Consultation model with related records into strictly-typed DTO."""
    doctor = c.doctor
    patient = c.patient
    token = c.token

    spec_name = "General OPD"
    if doctor and doctor.specialties and len(doctor.specialties) > 0:
        spec_name = doctor.specialties[0].specialty.name

    # Vitals
    vitals_dto: List[VitalResponse] = []
    if c.vitals:
        for v in c.vitals:
            vitals_dto.append(
                VitalResponse(
                    id=v.id,
                    clinic_id=v.clinic_id,
                    patient_id=v.patient_id,
                    consultation_id=v.consultation_id,
                    recorded_by_user_id=v.recorded_by_user_id,
                    systolic_bp=v.systolic_bp,
                    diastolic_bp=v.diastolic_bp,
                    pulse_rate=v.pulse_rate,
                    respiratory_rate=v.respiratory_rate,
                    temperature_f=float(v.temperature_f) if v.temperature_f is not None else None,
                    spo2_percent=v.spo2_percent,
                    height_cm=float(v.height_cm) if v.height_cm is not None else None,
                    weight_kg=float(v.weight_kg) if v.weight_kg is not None else None,
                    bmi=float(v.bmi) if v.bmi is not None else None,
                    recorded_at=v.recorded_at,
                )
            )

    # Diagnoses
    diagnoses_dto: List[DiagnosisResponse] = []
    if c.diagnoses:
        for d in c.diagnoses:
            diagnoses_dto.append(
                DiagnosisResponse(
                    id=d.id,
                    consultation_id=d.consultation_id,
                    patient_id=d.patient_id,
                    diagnosis_name=d.diagnosis_name,
                    icd10_code=d.icd10_code,
                    is_provisional=d.is_provisional,
                    notes=d.notes,
                    created_at=d.created_at,
                )
            )

    # Prescription
    rx_dto: Optional[PrescriptionResponse] = None
    if c.prescription:
        p = c.prescription
        items_dto: List[PrescriptionItemResponse] = []
        if p.items:
            for itm in p.items:
                items_dto.append(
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
                )

        rx_dto = PrescriptionResponse(
            id=p.id,
            clinic_id=p.clinic_id,
            consultation_id=p.consultation_id,
            doctor_id=p.doctor_id,
            doctor_name=doctor.name if doctor else None,
            doctor_reg_no=doctor.medical_reg_no if doctor else None,
            patient_id=p.patient_id,
            patient_name=patient.full_name if patient else None,
            patient_uhid=patient.uhid if patient else None,
            rx_number=p.rx_number,
            digital_signature_hash=p.digital_signature_hash,
            qr_verification_code=p.qr_verification_code,
            is_finalized=p.is_finalized,
            created_at=p.created_at,
            items=items_dto,
        )

    return ConsultationResponse(
        id=c.id,
        clinic_id=c.clinic_id,
        doctor_id=c.doctor_id,
        doctor_name=doctor.name if doctor else None,
        doctor_qualification=doctor.qualification if doctor else None,
        doctor_reg_no=doctor.medical_reg_no if doctor else None,
        doctor_specialty=spec_name,
        patient_id=c.patient_id,
        patient_name=patient.full_name if patient else None,
        patient_uhid=patient.uhid if patient else None,
        patient_age=patient.age_years if patient else None,
        patient_gender=patient.gender if patient else None,
        token_id=c.token_id,
        display_token=token.display_token if token else None,
        appointment_id=c.appointment_id,
        chief_complaint=c.chief_complaint,
        clinical_notes=c.clinical_notes,
        past_medical_history=c.past_medical_history,
        investigations_ordered=c.investigations_ordered,
        treatment_plan=c.treatment_plan,
        advice_instructions=c.advice_instructions,
        follow_up_date=c.follow_up_date,
        is_finalized=c.is_finalized,
        finalized_at=c.finalized_at,
        addendum_notes=c.addendum_notes,
        created_at=c.created_at,
        updated_at=c.updated_at,
        vitals=vitals_dto,
        diagnoses=diagnoses_dto,
        prescription=rx_dto,
    )


class ConsultationService:
    """Service handling clinical consultations, vitals, prescriptions, and EMR history."""

    @staticmethod
    def _resolve_doctor(db: Session, user: User, clinic_id: str, requested_doctor_id: Optional[str] = None) -> Doctor:
        """Resolves authenticated doctor ensuring proper role isolation and authorship."""
        if user.role == "DOCTOR":
            doc = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.clinic_id == clinic_id).first()
            if not doc:
                raise HTTPException(status_code=403, detail="Doctor profile not associated with this account")
            if requested_doctor_id and requested_doctor_id != doc.id:
                raise ForbiddenException("Doctors are not authorized to author consultations under another doctor's profile.")
            return doc
        elif user.role in ["OWNER", "SYSTEM_ADMIN"]:
            if requested_doctor_id:
                doc = db.query(Doctor).filter(Doctor.id == requested_doctor_id, Doctor.clinic_id == clinic_id).first()
                if not doc:
                    raise HTTPException(status_code=404, detail="Requested doctor profile not found")
                return doc
            doc = db.query(Doctor).filter(Doctor.clinic_id == clinic_id).first()
            if not doc:
                raise HTTPException(status_code=404, detail="No doctor configured in clinic")
            return doc
        else:
            raise ForbiddenException("Only licensed doctors or clinic owners may author consultations.")

    @classmethod
    def save_draft_consultation(
        cls,
        db: Session,
        clinic_id: str,
        payload: ConsultationCreate,
        current_user: User,
    ) -> ConsultationResponse:
        """
        Saves or updates an ongoing draft consultation.
        Does not mark token completed and does not seal the prescription.
        """
        doctor = cls._resolve_doctor(db, current_user, clinic_id, payload.doctor_id)

        # Patient verification
        patient = db.query(Patient).filter(Patient.id == payload.patient_id, Patient.clinic_id == clinic_id).first()
        if not patient:
            raise NotFoundException("Patient", payload.patient_id)

        # Check existing draft consultation for token or create new
        consultation: Optional[Consultation] = None
        if payload.token_id:
            consultation = (
                db.query(Consultation)
                .filter(
                    Consultation.token_id == payload.token_id,
                    Consultation.clinic_id == clinic_id,
                )
                .first()
            )

        if consultation and consultation.is_finalized:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Consultation record has already been finalized and sealed. Cannot edit draft.",
            )

        now_utc = datetime.now(timezone.utc)

        if not consultation:
            consultation = Consultation(
                id=str(uuid.uuid4()),
                clinic_id=clinic_id,
                doctor_id=doctor.id,
                patient_id=patient.id,
                token_id=payload.token_id,
                appointment_id=payload.appointment_id,
                chief_complaint=payload.chief_complaint.strip(),
                clinical_notes=payload.clinical_notes,
                past_medical_history=payload.past_medical_history,
                investigations_ordered=payload.investigations_ordered,
                treatment_plan=payload.treatment_plan,
                advice_instructions=payload.advice_instructions,
                follow_up_date=payload.follow_up_date,
                is_finalized=False,
                created_at=now_utc,
                updated_at=now_utc,
            )
            db.add(consultation)
            db.flush()
        else:
            consultation.chief_complaint = payload.chief_complaint.strip()
            consultation.clinical_notes = payload.clinical_notes
            consultation.past_medical_history = payload.past_medical_history
            consultation.investigations_ordered = payload.investigations_ordered
            consultation.treatment_plan = payload.treatment_plan
            consultation.advice_instructions = payload.advice_instructions
            consultation.follow_up_date = payload.follow_up_date
            consultation.updated_at = now_utc

        # Vitals
        if payload.vitals:
            cls._save_vitals(db, clinic_id, patient.id, consultation.id, current_user.id, payload.vitals)

        # Diagnoses
        if payload.diagnoses:
            cls._save_diagnoses(db, clinic_id, patient.id, consultation.id, payload.diagnoses)

        db.commit()
        db.refresh(consultation)
        return _build_consultation_dto(consultation)

    @classmethod
    def finalize_consultation(
        cls,
        db: Session,
        clinic_id: str,
        payload: ConsultationFinalize,
        current_user: User,
    ) -> ConsultationResponse:
        """
        Rule 10 & Medical Safety:
        Explicitly saves and finalizes the consultation inside an atomic SQL transaction.
        Issues tamper-evident prescription with HMAC digital signature & QR code.
        Only upon successful commit is the consultation finalized and linked Token marked COMPLETED.
        """
        doctor = cls._resolve_doctor(db, current_user, clinic_id, payload.doctor_id)

        # Patient verification
        patient = db.query(Patient).filter(Patient.id == payload.patient_id, Patient.clinic_id == clinic_id).first()
        if not patient:
            raise NotFoundException("Patient", payload.patient_id)

        # Load or create consultation
        consultation: Optional[Consultation] = None
        if payload.token_id:
            consultation = (
                db.query(Consultation)
                .filter(
                    Consultation.token_id == payload.token_id,
                    Consultation.clinic_id == clinic_id,
                )
                .first()
            )

        if consultation and consultation.is_finalized:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This consultation has already been finalized and sealed. Records are permanently immutable.",
            )

        now_utc = datetime.now(timezone.utc)

        # Begin atomic transaction block
        try:
            if not consultation:
                consultation = Consultation(
                    id=str(uuid.uuid4()),
                    clinic_id=clinic_id,
                    doctor_id=doctor.id,
                    patient_id=patient.id,
                    token_id=payload.token_id,
                    appointment_id=payload.appointment_id,
                    chief_complaint=payload.chief_complaint.strip(),
                    clinical_notes=payload.clinical_notes,
                    past_medical_history=payload.past_medical_history,
                    investigations_ordered=payload.investigations_ordered,
                    treatment_plan=payload.treatment_plan,
                    advice_instructions=payload.advice_instructions,
                    follow_up_date=payload.follow_up_date,
                    is_finalized=True,
                    finalized_at=now_utc,
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                db.add(consultation)
                db.flush()
            else:
                consultation.chief_complaint = payload.chief_complaint.strip()
                consultation.clinical_notes = payload.clinical_notes
                consultation.past_medical_history = payload.past_medical_history
                consultation.investigations_ordered = payload.investigations_ordered
                consultation.treatment_plan = payload.treatment_plan
                consultation.advice_instructions = payload.advice_instructions
                consultation.follow_up_date = payload.follow_up_date
                consultation.is_finalized = True
                consultation.finalized_at = now_utc
                consultation.updated_at = now_utc

            # Save Vitals
            if payload.vitals:
                cls._save_vitals(db, clinic_id, patient.id, consultation.id, current_user.id, payload.vitals)

            # Save Diagnoses
            if payload.diagnoses:
                cls._save_diagnoses(db, clinic_id, patient.id, consultation.id, payload.diagnoses)

            # Issue Tamper-Evident Prescription if items provided
            rx_number = None
            if payload.prescription_items and len(payload.prescription_items) > 0:
                rx_number = _generate_rx_number(db, clinic_id)
                items_summary = ";".join([
                    f"{i.drug_name}:{i.strength}:{i.dose or '1 unit'}:{i.frequency}:{i.duration_days}"
                    for i in payload.prescription_items
                ])
                sig_payload = f"{clinic_id}|{doctor.id}|{patient.id}|{rx_number}|{items_summary}|{now_utc.isoformat()}"
                signature_hash = _compute_rx_hmac(getattr(settings, "SECRET_KEY", "clinicflow-secret-key"), sig_payload)
                qr_code = f"/api/v1/prescriptions/{rx_number}/verify?sig={signature_hash[:16]}"

                prescription = Prescription(
                    id=str(uuid.uuid4()),
                    clinic_id=clinic_id,
                    consultation_id=consultation.id,
                    doctor_id=doctor.id,
                    patient_id=patient.id,
                    rx_number=rx_number,
                    digital_signature_hash=signature_hash,
                    qr_verification_code=qr_code,
                    is_finalized=True,
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                db.add(prescription)
                db.flush()

                for item in payload.prescription_items:
                    p_item = PrescriptionItem(
                        id=str(uuid.uuid4()),
                        prescription_id=prescription.id,
                        drug_name=item.drug_name.strip(),
                        form=item.form.upper(),
                        strength=item.strength.strip(),
                        dose=item.dose.strip() if item.dose else None,
                        frequency=item.frequency.strip(),
                        timing=item.timing.upper(),
                        duration_days=item.duration_days,
                        instructions=item.instructions,
                        total_quantity=item.total_quantity,
                        created_at=now_utc,
                    )
                    db.add(p_item)

            # Complete Token & Appointment Lifecycle
            if payload.token_id:
                token = db.query(Token).filter(Token.id == payload.token_id, Token.clinic_id == clinic_id).with_for_update().first()
                if token:
                    old_token_status = token.status
                    token.status = "COMPLETED"
                    token.consultation_end_at = now_utc

                    # Free doctor cabin
                    token.doctor.status = "AVAILABLE"

                    # Complete linked appointment
                    if token.appointment_id:
                        apt = db.query(Appointment).filter(Appointment.id == token.appointment_id).first()
                        if apt:
                            apt.status = "COMPLETED"

                    # QueueEvent
                    db.add(QueueEvent(
                        id=str(uuid.uuid4()),
                        clinic_id=clinic_id,
                        token_id=token.id,
                        previous_status=old_token_status,
                        new_status="COMPLETED",
                        triggered_by_user_id=current_user.id,
                        event_reason="Doctor saved and finalized clinical consultation",
                        created_at=now_utc,
                    ))

            # Audit Logs (persisted inside same transaction)
            log_audit_event(
                db=db,
                user_id=current_user.id,
                user_role=current_user.role,
                clinic_id=clinic_id,
                action="CONSULTATION_FINALIZED",
                resource_type="consultation",
                resource_id=consultation.id,
                details={
                    "doctor_id": doctor.id,
                    "patient_id": patient.id,
                    "token_id": payload.token_id,
                    "chief_complaint": consultation.chief_complaint,
                },
            )
            if rx_number:
                log_audit_event(
                    db=db,
                    user_id=current_user.id,
                    user_role=current_user.role,
                    clinic_id=clinic_id,
                    action="PRESCRIPTION_ISSUED",
                    resource_type="prescription",
                    resource_id=consultation.id,
                    details={"doctor_id": doctor.id, "patient_id": patient.id, "rx_number": rx_number},
                )

            db.commit()
        except Exception:
            db.rollback()
            raise

        # Broadcast live queue update to TV Display and Reception
        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "CONSULTATION_COMPLETED",
                "clinic_id": clinic_id,
                "timestamp": now_utc.isoformat(),
                "data": {
                    "doctor_id": doctor.id,
                    "doctor_name": doctor.name,
                    "token_id": payload.token_id,
                },
            },
        )

        db.refresh(consultation)

        if consultation.follow_up_date is not None:
            try:
                from app.services.notification_service import NotificationService

                NotificationService.emit_follow_up_reminder(
                    db=db,
                    clinic_id=clinic_id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    follow_up_date=consultation.follow_up_date,
                    consultation_id=consultation.id,
                )
            except Exception:
                db.rollback()

        return _build_consultation_dto(consultation)

    @classmethod
    def add_addendum(
        cls,
        db: Session,
        clinic_id: str,
        consultation_id: str,
        payload: ConsultationAddendumCreate,
        current_user: User,
    ) -> ConsultationResponse:
        """
        Rule 2.3: Immutability of Finalized Notes.
        Appends a permanent, timestamped addendum with doctor authorship rather than overwriting.
        """
        doctor = cls._resolve_doctor(db, current_user, clinic_id)
        consultation = (
            db.query(Consultation)
            .filter(Consultation.id == consultation_id, Consultation.clinic_id == clinic_id)
            .first()
        )
        if not consultation:
            raise NotFoundException("Consultation", consultation_id)

        if not consultation.is_finalized:
            raise HTTPException(
                status_code=400,
                detail="Consultation is still in draft state. Edits may be saved directly to draft.",
            )

        now_ist = _get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S IST")
        new_entry = f"[{now_ist} - Addendum by Dr. {doctor.name} (Reg: {doctor.medical_reg_no})]:\n{payload.addendum_notes.strip()}"

        if consultation.addendum_notes:
            consultation.addendum_notes = f"{consultation.addendum_notes}\n\n{new_entry}"
        else:
            consultation.addendum_notes = new_entry

        consultation.updated_at = datetime.now(timezone.utc)
        db.commit()

        log_audit_event(
            db=db,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=clinic_id,
            action="CONSULTATION_ADDENDUM_ADDED",
            resource_type="consultation",
            resource_id=consultation.id,
            details={"doctor_id": doctor.id, "addendum_length": len(payload.addendum_notes)},
        )
        db.commit()

        db.refresh(consultation)
        return _build_consultation_dto(consultation)

    @classmethod
    def get_patient_medical_history(
        cls,
        db: Session,
        clinic_id: str,
        patient_id: str,
        current_user: User,
    ) -> PatientMedicalHistoryResponse:
        """
        Special Rule 2.3: Receptionists strictly prohibited from viewing consultation notes,
        diagnoses, symptoms, or prescriptions (HTTP 403 Forbidden).
        Only authorized Doctors, Clinic Owners, or Patient Self may read clinical history.
        """
        if current_user.role in ("RECEPTIONIST", "TV_DISPLAY"):
            raise ForbiddenException(
                "Receptionists and public waiting displays are strictly prohibited from accessing clinical consultation notes, symptoms, and diagnoses."
            )

        patient = db.query(Patient).filter(Patient.id == patient_id, Patient.clinic_id == clinic_id).first()
        if not patient:
            raise NotFoundException("Patient", patient_id)

        # Patient Self ABAC check
        if current_user.role == "PATIENT" and patient.user_id != current_user.id:
            raise ForbiddenException("Patients may only access their own clinical records.")

        # Finalized Consultations
        consultations = (
            db.query(Consultation)
            .filter(Consultation.patient_id == patient_id, Consultation.clinic_id == clinic_id, Consultation.is_finalized == True)
            .order_by(Consultation.finalized_at.desc())
            .all()
        )
        consultation_dtos = [_build_consultation_dto(c) for c in consultations]

        # Prescriptions
        prescriptions = (
            db.query(Prescription)
            .filter(Prescription.patient_id == patient_id, Prescription.clinic_id == clinic_id)
            .order_by(Prescription.created_at.desc())
            .all()
        )
        prescription_dtos: List[PrescriptionResponse] = []
        for p in prescriptions:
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
            prescription_dtos.append(
                PrescriptionResponse(
                    id=p.id,
                    clinic_id=p.clinic_id,
                    consultation_id=p.consultation_id,
                    doctor_id=p.doctor_id,
                    doctor_name=p.doctor.name if p.doctor else None,
                    doctor_reg_no=p.doctor.medical_reg_no if p.doctor else None,
                    patient_id=p.patient_id,
                    patient_name=patient.full_name,
                    patient_uhid=patient.uhid,
                    rx_number=p.rx_number,
                    digital_signature_hash=p.digital_signature_hash,
                    qr_verification_code=p.qr_verification_code,
                    is_finalized=p.is_finalized,
                    created_at=p.created_at,
                    items=items_dto,
                )
            )

        # Recent Vitals
        vitals = (
            db.query(Vital)
            .filter(Vital.patient_id == patient_id, Vital.clinic_id == clinic_id)
            .order_by(Vital.recorded_at.desc())
            .limit(10)
            .all()
        )
        vitals_dtos = [
            VitalResponse(
                id=v.id,
                clinic_id=v.clinic_id,
                patient_id=v.patient_id,
                consultation_id=v.consultation_id,
                recorded_by_user_id=v.recorded_by_user_id,
                systolic_bp=v.systolic_bp,
                diastolic_bp=v.diastolic_bp,
                pulse_rate=v.pulse_rate,
                respiratory_rate=v.respiratory_rate,
                temperature_f=float(v.temperature_f) if v.temperature_f is not None else None,
                spo2_percent=v.spo2_percent,
                height_cm=float(v.height_cm) if v.height_cm is not None else None,
                weight_kg=float(v.weight_kg) if v.weight_kg is not None else None,
                bmi=float(v.bmi) if v.bmi is not None else None,
                recorded_at=v.recorded_at,
            )
            for v in vitals
        ]

        # Audit log PHI access
        log_audit_event(
            db=db,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=clinic_id,
            action="PATIENT_PHI_HISTORY_VIEWED",
            resource_type="patient_history",
            resource_id=patient.id,
            details={"patient_uhid": patient.uhid},
        )
        db.commit()

        return PatientMedicalHistoryResponse(
            patient_id=patient.id,
            uhid=patient.uhid,
            full_name=patient.full_name,
            age_years=patient.age_years,
            gender=patient.gender,
            phone=patient.phone,
            blood_group=patient.blood_group,
            known_allergies=patient.known_allergies,
            past_consultations=consultation_dtos,
            past_prescriptions=prescription_dtos,
            recent_vitals=vitals_dtos,
        )

    @classmethod
    def get_doctor_completed_consultations_today(
        cls,
        db: Session,
        clinic_id: str,
        doctor_id: str,
        target_date: Optional[date] = None,
    ) -> List[DoctorCompletedConsultationItem]:
        """Lists all consultations finalized by doctor today."""
        today = target_date or _get_current_ist_datetime().date()

        consultations = (
            db.query(Consultation)
            .filter(
                Consultation.doctor_id == doctor_id,
                Consultation.clinic_id == clinic_id,
                Consultation.is_finalized == True,
            )
            .order_by(Consultation.finalized_at.desc())
            .all()
        )

        results: List[DoctorCompletedConsultationItem] = []
        for c in consultations:
            if c.finalized_at:
                c_date = c.finalized_at.astimezone(CLINIC_TIMEZONE).date()
                if c_date == today:
                    patient = c.patient
                    token = c.token
                    rx = c.prescription
                    results.append(
                        DoctorCompletedConsultationItem(
                            consultation_id=c.id,
                            token_id=c.token_id,
                            display_token=token.display_token if token else None,
                            patient_id=c.patient_id,
                            patient_uhid=patient.uhid if patient else "UNKNOWN",
                            patient_name=patient.full_name if patient else "Unknown Patient",
                            chief_complaint=c.chief_complaint,
                            finalized_at=c.finalized_at,
                            has_prescription=rx is not None,
                            rx_number=rx.rx_number if rx else None,
                        )
                    )
        return results

    @classmethod
    def get_consultation_detail(
        cls,
        db: Session,
        clinic_id: str,
        consultation_id: str,
        current_user: User,
    ) -> ConsultationResponse:
        """Retrieves a single consultation record with role authorization."""
        if current_user.role in ("RECEPTIONIST", "TV_DISPLAY"):
            raise ForbiddenException("Receptionists and waiting room displays are strictly prohibited from viewing consultation details.")

        c = db.query(Consultation).filter(Consultation.id == consultation_id, Consultation.clinic_id == clinic_id).first()
        if not c:
            raise NotFoundException("Consultation", consultation_id)

        if current_user.role == "PATIENT":
            patient = db.query(Patient).filter(Patient.id == c.patient_id).first()
            if not patient or patient.user_id != current_user.id:
                raise ForbiddenException("You cannot view another patient's consultation.")

        if current_user.role == "DOCTOR" and not c.is_finalized:
            doc = db.query(Doctor).filter(Doctor.user_id == current_user.id, Doctor.clinic_id == clinic_id).first()
            if not doc or c.doctor_id != doc.id:
                raise ForbiddenException("Doctors cannot access another doctor's draft consultation notes.")

        return _build_consultation_dto(c)

    @classmethod
    def get_consultation_by_token(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        current_user: User,
    ) -> Optional[ConsultationResponse]:
        """Retrieves existing draft or finalized consultation associated with a queue token."""
        if current_user.role in ("RECEPTIONIST", "TV_DISPLAY"):
            raise ForbiddenException("Receptionists and waiting room displays are strictly prohibited from viewing consultation details.")

        c = db.query(Consultation).filter(Consultation.token_id == token_id, Consultation.clinic_id == clinic_id).first()
        if not c:
            return None

        if current_user.role == "DOCTOR":
            doc = db.query(Doctor).filter(Doctor.user_id == current_user.id, Doctor.clinic_id == clinic_id).first()
            if not doc or c.doctor_id != doc.id:
                raise ForbiddenException("Doctors may only view consultations assigned to their own queue.")

        if current_user.role == "PATIENT":
            patient = db.query(Patient).filter(Patient.id == c.patient_id).first()
            if not patient or patient.user_id != current_user.id:
                raise ForbiddenException("You cannot view another patient's consultation.")

        return _build_consultation_dto(c)

    @staticmethod
    def _save_vitals(
        db: Session,
        clinic_id: str,
        patient_id: str,
        consultation_id: str,
        user_id: str,
        v_in: VitalCreate,
    ) -> Vital:
        """Saves vital signs entry and calculates BMI."""
        bmi_calc = _compute_bmi(v_in.height_cm, v_in.weight_kg)
        vital = Vital(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            patient_id=patient_id,
            consultation_id=consultation_id,
            recorded_by_user_id=user_id,
            systolic_bp=v_in.systolic_bp,
            diastolic_bp=v_in.diastolic_bp,
            pulse_rate=v_in.pulse_rate,
            respiratory_rate=v_in.respiratory_rate,
            temperature_f=v_in.temperature_f,
            spo2_percent=v_in.spo2_percent,
            height_cm=v_in.height_cm,
            weight_kg=v_in.weight_kg,
            bmi=bmi_calc,
            recorded_at=datetime.now(timezone.utc),
        )
        db.add(vital)
        db.flush()
        return vital

    @staticmethod
    def _save_diagnoses(
        db: Session,
        clinic_id: str,
        patient_id: str,
        consultation_id: str,
        diagnoses_in: List,
    ) -> None:
        """Saves diagnoses for consultation, replacing drafts."""
        db.query(Diagnosis).filter(Diagnosis.consultation_id == consultation_id).delete()
        for d in diagnoses_in:
            diag = Diagnosis(
                id=str(uuid.uuid4()),
                clinic_id=clinic_id,
                consultation_id=consultation_id,
                patient_id=patient_id,
                diagnosis_name=d.diagnosis_name.strip(),
                icd10_code=d.icd10_code.strip() if d.icd10_code else None,
                is_provisional=d.is_provisional,
                notes=d.notes,
                created_at=datetime.now(timezone.utc),
            )
            db.add(diag)
        db.flush()

