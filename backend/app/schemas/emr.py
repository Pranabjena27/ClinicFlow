"""
EMR & Clinical Consultation Schemas
Pydantic v2 schemas for Consultations, Vitals, Diagnoses, and Prescriptions.
Enforces PEP 8, Python typing, and zero untyped dictionaries.
"""

from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


# -----------------------------------------------------------------------------
# 1. VITALS SCHEMAS
# -----------------------------------------------------------------------------

class VitalBase(BaseModel):
    systolic_bp: Optional[int] = Field(None, ge=40, le=300, description="Systolic Blood Pressure (mmHg)")
    diastolic_bp: Optional[int] = Field(None, ge=30, le=200, description="Diastolic Blood Pressure (mmHg)")
    pulse_rate: Optional[int] = Field(None, ge=30, le=250, description="Pulse / Heart Rate (bpm)")
    respiratory_rate: Optional[int] = Field(None, ge=8, le=60, description="Respiratory Rate (breaths/min)")
    temperature_f: Optional[float] = Field(None, ge=90.0, le=110.0, description="Body Temperature (°F)")
    spo2_percent: Optional[int] = Field(None, ge=50, le=100, description="Oxygen Saturation (% SpO2)")
    height_cm: Optional[float] = Field(None, ge=30.0, le=260.0, description="Height in cm")
    weight_kg: Optional[float] = Field(None, ge=1.0, le=300.0, description="Weight in kg")


class VitalCreate(VitalBase):
    patient_id: Optional[str] = None


class VitalResponse(VitalBase):
    id: str
    clinic_id: str
    patient_id: str
    consultation_id: Optional[str] = None
    recorded_by_user_id: str
    bmi: Optional[float] = None
    recorded_at: datetime

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 2. DIAGNOSIS SCHEMAS
# -----------------------------------------------------------------------------

class DiagnosisCreate(BaseModel):
    diagnosis_name: str = Field(..., min_length=2, max_length=255, description="Diagnostic condition name")
    icd10_code: Optional[str] = Field(None, max_length=20, description="Optional standard ICD-10 code")
    is_provisional: bool = Field(False, description="True for provisional, False for confirmed diagnosis")
    notes: Optional[str] = Field(None, description="Clinical diagnostic notes or rationale")


class DiagnosisResponse(BaseModel):
    id: str
    consultation_id: str
    patient_id: str
    diagnosis_name: str
    icd10_code: Optional[str] = None
    is_provisional: bool
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 3. PRESCRIPTION ITEM & PRESCRIPTION SCHEMAS
# -----------------------------------------------------------------------------

class PrescriptionItemCreate(BaseModel):
    drug_name: str = Field(..., min_length=1, max_length=255, description="Medication or formulation name")
    form: str = Field("TABLET", max_length=50, description="TABLET, CAPSULE, SYRUP, INJECTION, DROPS, OINTMENT, INHALER")
    strength: str = Field(..., min_length=1, max_length=50, description="e.g. 500 mg, 10 mg, 5 ml")
    dose: Optional[str] = Field("1 unit", max_length=50, description="Exact dose per administration e.g. 1 Tablet, 5 ml, 2 Drops")
    frequency: str = Field("1-0-1", max_length=50, description="e.g. 1-0-1, 1-1-1, 0-0-1, Once Daily, SOS")
    timing: str = Field("AFTER_MEAL", max_length=50, description="AFTER_MEAL, BEFORE_MEAL, WITH_MEAL")
    duration_days: int = Field(5, ge=1, le=365, description="Duration in days")
    instructions: Optional[str] = Field(None, description="Specific patient instructions")
    total_quantity: Optional[int] = Field(None, ge=1, description="Calculated or prescribed total count")


class PrescriptionItemResponse(BaseModel):
    id: str
    prescription_id: str
    drug_name: str
    form: str
    strength: str
    dose: Optional[str] = None
    frequency: str
    timing: str
    duration_days: int
    instructions: Optional[str] = None
    total_quantity: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PrescriptionCreate(BaseModel):
    consultation_id: str
    items: List[PrescriptionItemCreate] = Field(default_factory=list)


class PrescriptionResponse(BaseModel):
    id: str
    clinic_id: str
    consultation_id: str
    doctor_id: str
    doctor_name: Optional[str] = None
    doctor_reg_no: Optional[str] = None
    patient_id: str
    patient_name: Optional[str] = None
    patient_uhid: Optional[str] = None
    rx_number: str
    digital_signature_hash: str
    qr_verification_code: str
    is_finalized: bool
    created_at: datetime
    items: List[PrescriptionItemResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 4. CONSULTATION SCHEMAS
# -----------------------------------------------------------------------------

class ConsultationCreate(BaseModel):
    patient_id: str
    token_id: Optional[str] = None
    appointment_id: Optional[str] = None
    doctor_id: Optional[str] = None
    chief_complaint: str = Field(..., min_length=2, description="Primary presenting symptoms and complaint with duration")
    clinical_notes: Optional[str] = Field(None, description="Physical examination and clinical observations")
    past_medical_history: Optional[str] = Field(None, description="Relevant medical, surgical, or chronic history")
    investigations_ordered: Optional[str] = Field(None, description="Lab tests or imaging ordered")
    treatment_plan: Optional[str] = Field(None, description="Doctor-entered treatment plan")
    advice_instructions: Optional[str] = Field(None, description="Follow-up instructions, lifestyle advice, precautions")
    follow_up_date: Optional[date] = Field(None, description="Recommended next visit date")
    vitals: Optional[VitalCreate] = None
    diagnoses: List[DiagnosisCreate] = Field(default_factory=list)
    prescription_items: List[PrescriptionItemCreate] = Field(default_factory=list)


class ConsultationFinalize(ConsultationCreate):
    """Payload explicitly finalizing the consultation record."""
    pass


class ConsultationAddendumCreate(BaseModel):
    addendum_notes: str = Field(..., min_length=3, description="Timestamped amendment text appended by doctor")


class ConsultationResponse(BaseModel):
    id: str
    clinic_id: str
    doctor_id: str
    doctor_name: Optional[str] = None
    doctor_qualification: Optional[str] = None
    doctor_reg_no: Optional[str] = None
    doctor_specialty: Optional[str] = None
    patient_id: str
    patient_name: Optional[str] = None
    patient_uhid: Optional[str] = None
    patient_age: Optional[int] = None
    patient_gender: Optional[str] = None
    token_id: Optional[str] = None
    display_token: Optional[str] = None
    appointment_id: Optional[str] = None
    chief_complaint: str
    clinical_notes: Optional[str] = None
    past_medical_history: Optional[str] = None
    investigations_ordered: Optional[str] = None
    treatment_plan: Optional[str] = None
    advice_instructions: Optional[str] = None
    follow_up_date: Optional[date] = None
    is_finalized: bool
    finalized_at: Optional[datetime] = None
    addendum_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    vitals: List[VitalResponse] = Field(default_factory=list)
    diagnoses: List[DiagnosisResponse] = Field(default_factory=list)
    prescription: Optional[PrescriptionResponse] = None

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 5. PATIENT MEDICAL SUMMARY & DOCTOR COMPLETED
# -----------------------------------------------------------------------------

class PatientMedicalHistoryResponse(BaseModel):
    patient_id: str
    uhid: str
    full_name: str
    age_years: Optional[int] = None
    gender: str
    phone: str
    blood_group: Optional[str] = None
    known_allergies: Optional[str] = None
    past_consultations: List[ConsultationResponse] = Field(default_factory=list)
    past_prescriptions: List[PrescriptionResponse] = Field(default_factory=list)
    recent_vitals: List[VitalResponse] = Field(default_factory=list)


class DoctorCompletedConsultationItem(BaseModel):
    consultation_id: str
    token_id: Optional[str] = None
    display_token: Optional[str] = None
    patient_id: str
    patient_uhid: str
    patient_name: str
    chief_complaint: str
    finalized_at: datetime
    has_prescription: bool
    rx_number: Optional[str] = None
