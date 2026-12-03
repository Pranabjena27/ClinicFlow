"""
Patient Master Index (MPI) and Patient Management Service Layer
Enforces:
- Rule 8: Comprehensive input validation
- Rule 10: Atomic SQL Transactions
- Rule 11: Protected Health Information (PHI) shielding
- Rule 12: Tenancy isolation by clinic_id
- Rule 15: Immutable Audit Logging for PHI creation, updates, and accesses
- Family phone sharing (multiple patients with same phone allowed without auto-merging)
- Potential duplicate detection with match classification
- Auditable record correction tracking
"""

from datetime import date, datetime, timezone
from typing import List, Optional, Tuple
import uuid
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.models.appointment import Appointment
from app.models.auth import User
from app.models.doctor import Doctor, DoctorSpecialty, Specialty
from app.models.emr import Consultation, Diagnosis, Prescription
from app.models.patient import ConsentRecord, Patient, PatientCorrection
from app.services.audit import log_audit_event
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
    PotentialDuplicateItem,
)


def _generate_uhid(db: Session, clinic_id: str) -> str:
    """
    Generates a deterministic, sequential Universal Health ID: CF-YYYYMM-XXXXX.
    Uses count of patients in current month + 1 with collision retry.
    """
    now = datetime.now(timezone.utc)
    prefix = f"CF-{now.year}{now.month:02d}-"

    # Query current count for month prefix in clinic
    count = (
        db.query(func.count(Patient.id))
        .filter(Patient.clinic_id == clinic_id, Patient.uhid.like(f"{prefix}%"))
        .scalar()
        or 0
    )

    seq = count + 1
    candidate = f"{prefix}{seq:05d}"

    # Verify uniqueness
    while db.query(Patient).filter(Patient.clinic_id == clinic_id, Patient.uhid == candidate).first():
        seq += 1
        candidate = f"{prefix}{seq:05d}"

    return candidate


def _calculate_age(dob: date) -> int:
    """Calculates age in years from date of birth."""
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class PatientService:
    """Central business logic for Master Patient Index, profiles, corrections, and duplicate detection."""

    # -------------------------------------------------------------------------
    # 1. Patient Registration
    # -------------------------------------------------------------------------
    @staticmethod
    def register_patient(
        db: Session,
        clinic_id: str,
        data: PatientCreate,
        registered_by_user_id: Optional[str] = None,
        client_ip: Optional[str] = None,
    ) -> PatientDetailResponse:
        """
        Registers a new patient:
        - Auto-generates unique UHID (CF-YYYYMM-XXXXX).
        - Allows family members to share phone number (family phone sharing).
        - Records mandatory General Treatment consent.
        - Writes immutable entry to audit_logs.
        """
        # Calculate age if DOB provided
        age_years = data.age_years
        if data.date_of_birth and age_years is None:
            age_years = _calculate_age(data.date_of_birth)

        uhid = _generate_uhid(db, clinic_id)
        patient_id = str(uuid.uuid4())

        patient = Patient(
            id=patient_id,
            clinic_id=clinic_id,
            uhid=uhid,
            full_name=data.full_name.strip(),
            gender=data.gender.upper().strip(),
            date_of_birth=data.date_of_birth,
            age_years=age_years,
            phone=data.phone.strip(),
            email=data.email.strip().lower() if data.email else None,
            address=data.address.strip() if data.address else None,
            emergency_contact_name=data.emergency_contact_name.strip() if data.emergency_contact_name else None,
            emergency_contact_phone=data.emergency_contact_phone.strip() if data.emergency_contact_phone else None,
            blood_group=data.blood_group.strip() if data.blood_group else None,
            known_allergies=data.known_allergies.strip() if data.known_allergies else None,
            status="ACTIVE",
        )
        db.add(patient)
        db.flush()

        # Add initial general treatment consent record
        if data.consent_granted:
            consent = ConsentRecord(
                id=str(uuid.uuid4()),
                clinic_id=clinic_id,
                patient_id=patient.id,
                consent_type="GENERAL_TREATMENT",
                is_granted=True,
                ip_address=client_ip or "127.0.0.1",
            )
            db.add(consent)

        # Write immutable audit log entry (Rule 15)
        log_audit_event(
            db=db,
            action="PATIENT_REGISTRATION",
            resource_type="PATIENT",
            resource_id=patient.id,
            user_id=registered_by_user_id,
            user_role="STAFF",
            client_ip=client_ip or "127.0.0.1",
            clinic_id=clinic_id,
            details={
                "full_name": patient.full_name,
                "uhid": patient.uhid,
                "phone": patient.phone,
            },
        )
        db.commit()
        db.refresh(patient)

        return PatientService._to_detail_dto(patient)

    # -------------------------------------------------------------------------
    # 2. Patient Search & Lookup
    # -------------------------------------------------------------------------
    @staticmethod
    def search_patients(
        db: Session,
        clinic_id: str,
        query: Optional[str] = None,
        phone: Optional[str] = None,
        uhid: Optional[str] = None,
        name: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 50,
    ) -> List[PatientSummaryResponse]:
        """
        Multi-criteria patient search supporting:
        - Search by UHID (e.g. CF-202611-00001)
        - Search by Name (case-insensitive substring)
        - Search by Phone number (returns all patients sharing that phone)
        - Universal search query matching across UHID, Name, or Phone
        """
        q = db.query(Patient).filter(Patient.clinic_id == clinic_id)

        if status_filter:
            q = q.filter(Patient.status == status_filter.upper())

        # Exact UHID search
        if uhid:
            q = q.filter(Patient.uhid.ilike(f"%{uhid.strip()}%"))

        # Phone search
        if phone:
            q = q.filter(Patient.phone.like(f"%{phone.strip()}%"))

        # Name search
        if name:
            q = q.filter(Patient.full_name.ilike(f"%{name.strip()}%"))

        # Universal search query
        if query:
            clean_query = query.strip()
            search_pattern = f"%{clean_query}%"
            q = q.filter(
                or_(
                    Patient.uhid.ilike(search_pattern),
                    Patient.full_name.ilike(search_pattern),
                    Patient.phone.like(search_pattern),
                    Patient.email.ilike(search_pattern),
                )
            )

        patients = q.order_by(Patient.created_at.desc()).limit(limit).all()
        return [
            PatientSummaryResponse(
                id=p.id,
                uhid=p.uhid,
                full_name=p.full_name,
                gender=p.gender,
                date_of_birth=p.date_of_birth,
                age_years=p.age_years,
                phone=p.phone,
                email=p.email,
                address=p.address,
                status=p.status,
                created_at=p.created_at,
            )
            for p in patients
        ]

    # -------------------------------------------------------------------------
    # 3. Patient Profile Retrieval
    # -------------------------------------------------------------------------
    @staticmethod
    def get_patient_detail(
        db: Session,
        clinic_id: str,
        patient_id: str,
        viewed_by_user_id: Optional[str] = None,
        client_ip: Optional[str] = None,
    ) -> PatientDetailResponse:
        """Fetches full patient profile by UUID or UHID and records audit log."""
        patient = (
            db.query(Patient)
            .filter(
                Patient.clinic_id == clinic_id,
                or_(Patient.id == patient_id, Patient.uhid == patient_id),
            )
            .first()
        )
        if not patient:
            raise NotFoundException("Patient", patient_id)

        # Audit view access (Rule 15)
        log_audit_event(
            db=db,
            action="PATIENT_DEMOGRAPHICS_VIEW",
            resource_type="PATIENT",
            resource_id=patient.id,
            user_id=viewed_by_user_id,
            user_role="STAFF",
            client_ip=client_ip or "127.0.0.1",
            clinic_id=clinic_id,
            details={"full_name": patient.full_name, "uhid": patient.uhid},
        )
        db.commit()

        return PatientService._to_detail_dto(patient)

    # -------------------------------------------------------------------------
    # 4. Patient Profile Update & Record Correction History
    # -------------------------------------------------------------------------
    @staticmethod
    def update_patient_profile(
        db: Session,
        clinic_id: str,
        patient_id: str,
        data: PatientUpdate,
        changed_by_user: User,
        client_ip: Optional[str] = None,
    ) -> PatientDetailResponse:
        """
        Updates patient demographic profile and records immutable field corrections.
        Enforces Rule 12 & Feature 12: Record Correction History.
        """
        patient = (
            db.query(Patient)
            .filter(Patient.clinic_id == clinic_id, Patient.id == patient_id)
            .first()
        )
        if not patient:
            raise NotFoundException("Patient", patient_id)

        corrections_to_record: List[Tuple[str, Optional[str], Optional[str]]] = []
        reason = data.correction_reason or "Demographic record update"

        # Check each field for diff
        if data.full_name is not None and data.full_name.strip() != patient.full_name:
            corrections_to_record.append(("full_name", patient.full_name, data.full_name.strip()))
            patient.full_name = data.full_name.strip()

        if data.gender is not None and data.gender.upper().strip() != patient.gender:
            corrections_to_record.append(("gender", patient.gender, data.gender.upper().strip()))
            patient.gender = data.gender.upper().strip()

        if data.date_of_birth is not None and data.date_of_birth != patient.date_of_birth:
            corrections_to_record.append(
                ("date_of_birth", str(patient.date_of_birth) if patient.date_of_birth else None, str(data.date_of_birth))
            )
            patient.date_of_birth = data.date_of_birth
            if data.age_years is None:
                patient.age_years = _calculate_age(data.date_of_birth)

        if data.age_years is not None and data.age_years != patient.age_years:
            corrections_to_record.append(
                ("age_years", str(patient.age_years) if patient.age_years is not None else None, str(data.age_years))
            )
            patient.age_years = data.age_years

        if data.phone is not None and data.phone.strip() != patient.phone:
            corrections_to_record.append(("phone", patient.phone, data.phone.strip()))
            patient.phone = data.phone.strip()

        if data.email is not None:
            clean_email = data.email.strip().lower() if data.email else None
            if clean_email != patient.email:
                corrections_to_record.append(("email", patient.email, clean_email))
                patient.email = clean_email

        if data.address is not None:
            clean_addr = data.address.strip() if data.address else None
            if clean_addr != patient.address:
                corrections_to_record.append(("address", patient.address, clean_addr))
                patient.address = clean_addr

        if data.emergency_contact_name is not None:
            clean_ec_name = data.emergency_contact_name.strip() if data.emergency_contact_name else None
            if clean_ec_name != patient.emergency_contact_name:
                corrections_to_record.append(("emergency_contact_name", patient.emergency_contact_name, clean_ec_name))
                patient.emergency_contact_name = clean_ec_name

        if data.emergency_contact_phone is not None:
            clean_ec_phone = data.emergency_contact_phone.strip() if data.emergency_contact_phone else None
            if clean_ec_phone != patient.emergency_contact_phone:
                corrections_to_record.append(("emergency_contact_phone", patient.emergency_contact_phone, clean_ec_phone))
                patient.emergency_contact_phone = clean_ec_phone

        if data.blood_group is not None:
            clean_bg = data.blood_group.strip() if data.blood_group else None
            if clean_bg != patient.blood_group:
                corrections_to_record.append(("blood_group", patient.blood_group, clean_bg))
                patient.blood_group = clean_bg

        if data.known_allergies is not None:
            clean_allergies = data.known_allergies.strip() if data.known_allergies else None
            if clean_allergies != patient.known_allergies:
                corrections_to_record.append(("known_allergies", patient.known_allergies, clean_allergies))
                patient.known_allergies = clean_allergies

        if data.status is not None:
            clean_status = data.status.upper().strip()
            if clean_status != patient.status:
                corrections_to_record.append(("status", patient.status, clean_status))
                patient.status = clean_status

        # Insert correction history entries
        for field_name, old_val, new_val in corrections_to_record:
            correction = PatientCorrection(
                id=str(uuid.uuid4()),
                patient_id=patient.id,
                clinic_id=clinic_id,
                changed_by_user_id=changed_by_user.id,
                field_name=field_name,
                old_value=old_val,
                new_value=new_val,
                reason=reason,
            )
            db.add(correction)

        # Audit log entry
        if corrections_to_record:
            changed_fields_summary = ", ".join([c[0] for c in corrections_to_record])
            log_audit_event(
                db=db,
                action="PATIENT_PROFILE_UPDATE",
                resource_type="PATIENT",
                resource_id=patient.id,
                user_id=changed_by_user.id,
                user_role=changed_by_user.role,
                client_ip=client_ip or "127.0.0.1",
                clinic_id=clinic_id,
                details={
                    "full_name": patient.full_name,
                    "uhid": patient.uhid,
                    "fields": changed_fields_summary,
                    "reason": reason,
                },
            )

        db.commit()
        db.refresh(patient)
        return PatientService._to_detail_dto(patient)

    # -------------------------------------------------------------------------
    # 5. Record Correction History List
    # -------------------------------------------------------------------------
    @staticmethod
    def list_patient_corrections(
        db: Session, clinic_id: str, patient_id: str
    ) -> List[PatientCorrectionResponse]:
        """Returns chronological record correction history for this patient."""
        patient = db.query(Patient).filter(Patient.clinic_id == clinic_id, Patient.id == patient_id).first()
        if not patient:
            raise NotFoundException("Patient", patient_id)

        corrections = (
            db.query(PatientCorrection)
            .filter(PatientCorrection.clinic_id == clinic_id, PatientCorrection.patient_id == patient_id)
            .order_by(PatientCorrection.created_at.desc())
            .all()
        )

        result = []
        for c in corrections:
            user = db.query(User).filter(User.id == c.changed_by_user_id).first()
            user_name = user.full_name if user else "System Staff"
            result.append(
                PatientCorrectionResponse(
                    id=c.id,
                    patient_id=c.patient_id,
                    changed_by_user_id=c.changed_by_user_id,
                    changed_by_name=user_name,
                    field_name=c.field_name,
                    old_value=c.old_value,
                    new_value=c.new_value,
                    reason=c.reason,
                    created_at=c.created_at,
                )
            )
        return result

    # -------------------------------------------------------------------------
    # 6. Possible Duplicate Detection
    # -------------------------------------------------------------------------
    @staticmethod
    def detect_potential_duplicates(
        db: Session, clinic_id: str, data: DuplicateCheckRequest
    ) -> DuplicateCheckResponse:
        """
        Detects potential duplicate registrations.
        Rules:
        - One family phone number may belong to multiple patients (family sharing).
        - NEVER automatically merge patient records.
        - Staff must verify identity before using an existing record.
        Match criteria:
        1. EXACT_MATCH: identical phone AND identical full_name.
        2. SAME_PHONE_DIFFERENT_NAME: same phone, different name (likely family member / child / parent).
        3. SAME_NAME_AND_DOB: matching full_name and matching date_of_birth under different phone.
        """
        clean_phone = data.phone.strip()
        clean_name = data.full_name.strip().lower()

        potential_duplicates: List[PotentialDuplicateItem] = []
        seen_ids = set()

        # 1. Check phone matches
        phone_matches = (
            db.query(Patient)
            .filter(Patient.clinic_id == clinic_id, Patient.phone == clean_phone)
            .all()
        )

        for p in phone_matches:
            seen_ids.add(p.id)
            if p.full_name.lower().strip() == clean_name:
                potential_duplicates.append(
                    PotentialDuplicateItem(
                        patient_id=p.id,
                        uhid=p.uhid,
                        full_name=p.full_name,
                        phone=p.phone,
                        gender=p.gender,
                        date_of_birth=p.date_of_birth,
                        age_years=p.age_years,
                        match_level="EXACT_MATCH",
                        match_reason=f"Existing record with identical phone ({p.phone}) and identical name '{p.full_name}'.",
                    )
                )
            else:
                potential_duplicates.append(
                    PotentialDuplicateItem(
                        patient_id=p.id,
                        uhid=p.uhid,
                        full_name=p.full_name,
                        phone=p.phone,
                        gender=p.gender,
                        date_of_birth=p.date_of_birth,
                        age_years=p.age_years,
                        match_level="SAME_PHONE_DIFFERENT_NAME",
                        match_reason=f"Same family/household phone ({p.phone}), registered for '{p.full_name}'. Verify if family member or distinct individual.",
                    )
                )

        # 2. Check Name + DOB match (if DOB provided and different phone)
        if data.date_of_birth:
            name_dob_matches = (
                db.query(Patient)
                .filter(
                    Patient.clinic_id == clinic_id,
                    Patient.full_name.ilike(f"%{clean_name}%"),
                    Patient.date_of_birth == data.date_of_birth,
                )
                .all()
            )
            for p in name_dob_matches:
                if p.id not in seen_ids:
                    seen_ids.add(p.id)
                    potential_duplicates.append(
                        PotentialDuplicateItem(
                            patient_id=p.id,
                            uhid=p.uhid,
                            full_name=p.full_name,
                            phone=p.phone,
                            gender=p.gender,
                            date_of_birth=p.date_of_birth,
                            age_years=p.age_years,
                            match_level="SAME_NAME_AND_DOB",
                            match_reason=f"Matching name '{p.full_name}' and date of birth ({p.date_of_birth}) found under different phone ({p.phone}).",
                        )
                    )

        return DuplicateCheckResponse(
            is_duplicate_suspected=len(potential_duplicates) > 0,
            potential_duplicates=potential_duplicates,
        )

    # -------------------------------------------------------------------------
    # 7. Patient History Operations (Appointments & Consultations)
    # -------------------------------------------------------------------------
    @staticmethod
    def get_patient_appointments(
        db: Session, clinic_id: str, patient_id: str
    ) -> List[PatientAppointmentHistoryItem]:
        """Lists all appointments booked by or for this patient."""
        patient = db.query(Patient).filter(Patient.clinic_id == clinic_id, Patient.id == patient_id).first()
        if not patient:
            raise NotFoundException("Patient", patient_id)

        appointments = (
            db.query(Appointment)
            .filter(Appointment.clinic_id == clinic_id, Appointment.patient_id == patient_id)
            .order_by(Appointment.appointment_date.desc(), Appointment.slot_start_time.desc())
            .all()
        )

        result = []
        for apt in appointments:
            doc = apt.doctor
            doc_name = doc.user.full_name if doc and doc.user else "Dr. Unknown"
            spec_name = doc.specialties[0].specialty.name if doc and doc.specialties else "General"
            result.append(
                PatientAppointmentHistoryItem(
                    id=apt.id,
                    appointment_date=apt.appointment_date,
                    slot_start_time=apt.slot_start_time,
                    slot_end_time=apt.slot_end_time,
                    doctor_id=apt.doctor_id,
                    doctor_name=doc_name,
                    specialty_name=spec_name,
                    source=apt.source,
                    status=apt.status,
                    reason=apt.reason,
                )
            )
        return result

    @staticmethod
    def get_patient_consultations(
        db: Session, clinic_id: str, patient_id: str
    ) -> List[PatientConsultationHistoryItem]:
        """
        Lists consultation history for this patient.
        Restricted to Doctors, Owner, and Patient themself (Special Rule 2.3).
        """
        patient = db.query(Patient).filter(Patient.clinic_id == clinic_id, Patient.id == patient_id).first()
        if not patient:
            raise NotFoundException("Patient", patient_id)

        consultations = (
            db.query(Consultation)
            .filter(Consultation.clinic_id == clinic_id, Consultation.patient_id == patient_id)
            .order_by(Consultation.created_at.desc())
            .all()
        )

        result = []
        for c in consultations:
            doc = c.doctor
            doc_name = doc.user.full_name if doc and doc.user else "Dr. Consulting Physician"
            spec_name = doc.specialties[0].specialty.name if doc and doc.specialties else "General"

            # Summarize diagnoses
            diag_text = ", ".join([d.condition_name for d in c.diagnoses]) if c.diagnoses else None
            rx_id = c.prescription.id if hasattr(c, "prescription") and c.prescription else None

            result.append(
                PatientConsultationHistoryItem(
                    id=c.id,
                    consultation_date=c.created_at,
                    doctor_id=c.doctor_id,
                    doctor_name=doc_name,
                    specialty_name=spec_name,
                    chief_complaint=c.chief_complaint,
                    diagnosis_summary=diag_text,
                    prescription_id=rx_id,
                    is_finalized=c.is_finalized,
                )
            )
        return result

    # -------------------------------------------------------------------------
    # Helper Serialization
    # -------------------------------------------------------------------------
    @staticmethod
    def _to_detail_dto(patient: Patient) -> PatientDetailResponse:
        return PatientDetailResponse(
            id=patient.id,
            clinic_id=patient.clinic_id,
            uhid=patient.uhid,
            user_id=patient.user_id,
            full_name=patient.full_name,
            gender=patient.gender,
            date_of_birth=patient.date_of_birth,
            age_years=patient.age_years,
            phone=patient.phone,
            email=patient.email,
            address=patient.address,
            emergency_contact_name=patient.emergency_contact_name,
            emergency_contact_phone=patient.emergency_contact_phone,
            blood_group=patient.blood_group,
            known_allergies=patient.known_allergies,
            status=patient.status,
            created_at=patient.created_at,
            updated_at=patient.updated_at,
        )
