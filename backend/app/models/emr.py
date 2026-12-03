"""
Electronic Medical Records (EMR) Models:
Consultation, Vital, Diagnosis, Prescription, and PrescriptionItem
"""

import uuid
from datetime import date, datetime, timezone
from typing import List, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Consultation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Doctor clinical examination notes, chief complaints, and observations.
    Once finalized (`is_finalized=True`), the record becomes strictly immutable.
    """

    __tablename__ = "consultations"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    token_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("tokens.id", ondelete="SET NULL"), nullable=True, index=True
    )
    appointment_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    chief_complaint: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    past_medical_history: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    investigations_ordered: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    treatment_plan: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    advice_instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    follow_up_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_finalized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    finalized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    addendum_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    doctor: Mapped["Doctor"] = relationship("Doctor")
    patient: Mapped["Patient"] = relationship("Patient")
    token: Mapped[Optional["Token"]] = relationship("Token")
    appointment: Mapped[Optional["Appointment"]] = relationship("Appointment")
    vitals: Mapped[List["Vital"]] = relationship("Vital", back_populates="consultation")
    diagnoses: Mapped[List["Diagnosis"]] = relationship(
        "Diagnosis", back_populates="consultation", cascade="all, delete-orphan"
    )
    prescription: Mapped[Optional["Prescription"]] = relationship(
        "Prescription", back_populates="consultation", uselist=False, cascade="all, delete-orphan"
    )


class Vital(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Patient triage vital signs recorded before or during a consultation.
    """

    __tablename__ = "vitals"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consultation_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("consultations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recorded_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    systolic_bp: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    diastolic_bp: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pulse_rate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    respiratory_rate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    temperature_f: Mapped[Optional[float]] = mapped_column(Numeric(4, 1), nullable=True)
    spo2_percent: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height_cm: Mapped[Optional[float]] = mapped_column(Numeric(5, 1), nullable=True)
    weight_kg: Mapped[Optional[float]] = mapped_column(Numeric(5, 1), nullable=True)
    bmi: Mapped[Optional[float]] = mapped_column(Numeric(4, 1), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    patient: Mapped["Patient"] = relationship("Patient")
    consultation: Mapped[Optional["Consultation"]] = relationship("Consultation", back_populates="vitals")
    recorded_by: Mapped["User"] = relationship("User")


class Diagnosis(Base, UUIDPrimaryKeyMixin):
    """
    Provisional or confirmed ICD-10 diagnostic condition attached to a consultation.
    """

    __tablename__ = "diagnoses"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consultation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("consultations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    icd10_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    diagnosis_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_provisional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    consultation: Mapped["Consultation"] = relationship("Consultation", back_populates="diagnoses")
    patient: Mapped["Patient"] = relationship("Patient")


class Prescription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Official medical prescription header containing cryptographic integrity verification
    and QR verification code.
    """

    __tablename__ = "prescriptions"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    consultation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("consultations.id", ondelete="RESTRICT"), unique=True, nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    rx_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    digital_signature_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    qr_verification_code: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    pdf_storage_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_finalized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    consultation: Mapped["Consultation"] = relationship("Consultation", back_populates="prescription")
    doctor: Mapped["Doctor"] = relationship("Doctor")
    patient: Mapped["Patient"] = relationship("Patient")
    items: Mapped[List["PrescriptionItem"]] = relationship(
        "PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan"
    )


class PrescriptionItem(Base, UUIDPrimaryKeyMixin):
    """
    Individual medication item line within an issued prescription.
    """

    __tablename__ = "prescription_items"

    prescription_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("prescriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    drug_name: Mapped[str] = mapped_column(String(255), nullable=False)
    form: Mapped[str] = mapped_column(String(50), nullable=False)  # TABLET, CAPSULE, SYRUP, INJECTION, DROPS, OINTMENT
    strength: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. 500 mg, 10 mg
    dose: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # e.g. 1 Tablet, 5 ml, 2 Drops
    frequency: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. 1-0-1, 1-1-1, 0-0-1, SOS
    timing: Mapped[str] = mapped_column(String(50), nullable=False)  # AFTER_MEAL, BEFORE_MEAL, WITH_MEAL
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    prescription: Mapped["Prescription"] = relationship("Prescription", back_populates="items")

