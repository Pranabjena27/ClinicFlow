"""
Patient Management Pydantic v2 Schemas
Strictly typed schemas for patient registration, MPI search, profiles,
record correction history, duplicate detection, and consultation histories.
"""

from datetime import date, datetime
from typing import Any, List, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


# -----------------------------------------------------------------------------
# 1. Patient Registration & Update Schemas
# -----------------------------------------------------------------------------
class PatientCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255, description="Full legal name of patient")
    gender: str = Field(..., description="MALE, FEMALE, or OTHER")
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = Field(None, ge=0, le=130)
    phone: str = Field(..., min_length=10, max_length=20, description="Contact phone number")
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = Field(None, max_length=100)
    emergency_contact_phone: Optional[str] = Field(None, max_length=20)
    blood_group: Optional[str] = Field(None, max_length=10, description="e.g. A+, O-, B+")
    known_allergies: Optional[str] = None
    consent_granted: bool = Field(default=True, description="Digital consent for general treatment")

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v


class PatientUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=255)
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = Field(None, ge=0, le=130)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = Field(None, max_length=100)
    emergency_contact_phone: Optional[str] = Field(None, max_length=20)
    blood_group: Optional[str] = Field(None, max_length=10)
    known_allergies: Optional[str] = None
    status: Optional[str] = Field(None, description="ACTIVE, INACTIVE, SUSPENDED")

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v
    correction_reason: Optional[str] = Field(
        None, min_length=3, max_length=255, description="Auditable reason for modifying patient master record"
    )


# -----------------------------------------------------------------------------
# 2. Patient Profile & Summary Responses
# -----------------------------------------------------------------------------
class PatientSummaryResponse(BaseModel):
    id: str
    uhid: str
    full_name: str
    gender: str
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = None
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    status: str
    created_at: datetime


class PatientDetailResponse(BaseModel):
    id: str
    clinic_id: str
    uhid: str
    user_id: Optional[str] = None
    full_name: str
    gender: str
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = None
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    blood_group: Optional[str] = None
    known_allergies: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime


# -----------------------------------------------------------------------------
# 3. Record Correction History Schema
# -----------------------------------------------------------------------------
class PatientCorrectionResponse(BaseModel):
    id: str
    patient_id: str
    changed_by_user_id: str
    changed_by_name: str
    field_name: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime


# -----------------------------------------------------------------------------
# 4. Duplicate Detection Schemas
# -----------------------------------------------------------------------------
class DuplicateCheckRequest(BaseModel):
    phone: str
    full_name: str
    date_of_birth: Optional[date] = None


class PotentialDuplicateItem(BaseModel):
    patient_id: str
    uhid: str
    full_name: str
    phone: str
    gender: str
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = None
    match_level: str  # EXACT_MATCH, SAME_PHONE_DIFFERENT_NAME, SAME_NAME_AND_DOB
    match_reason: str


class DuplicateCheckResponse(BaseModel):
    is_duplicate_suspected: bool
    potential_duplicates: List[PotentialDuplicateItem]


# -----------------------------------------------------------------------------
# 5. Patient Clinical & Appointment History Schemas
# -----------------------------------------------------------------------------
class PatientAppointmentHistoryItem(BaseModel):
    id: str
    appointment_date: date
    slot_start_time: str
    slot_end_time: str
    doctor_id: str
    doctor_name: str
    specialty_name: str
    source: str
    status: str
    reason: Optional[str] = None


class PatientConsultationHistoryItem(BaseModel):
    id: str
    consultation_date: datetime
    doctor_id: str
    doctor_name: str
    specialty_name: str
    chief_complaint: str
    diagnosis_summary: Optional[str] = None
    prescription_id: Optional[str] = None
    is_finalized: bool

