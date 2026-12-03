"""
Pydantic v2 Schemas for ClinicFlow Owner Dashboard
Covers Operational Reports (Daily/Weekly/Monthly + Export) and Clinic Settings & Staff Management.
Strictly excludes patient PHI (Rule 11 & Rule 2.3).
"""

from datetime import date, datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


ReportPeriod = Literal["DAILY", "WEEKLY", "MONTHLY"]


# ---------------------------------------------------------------------------
# Screen 1: Operational Reports (Zero Patient PII / PHI)
# ---------------------------------------------------------------------------

class ReportStatusCounts(BaseModel):
    total_appointments: int = 0
    online_appointments: int = 0
    walkin_patients: int = 0
    booked_count: int = 0              # PENDING + CONFIRMED (booked, not yet checked in)
    total_checked_in: int = 0          # Physically checked in (CHECKED_IN + COMPLETED or checked_in_at set)
    active_checked_in: int = 0         # Currently in CHECKED_IN / waiting / in-consultation
    completed_consultations: int = 0   # COMPLETED
    pending_patients: int = 0          # PENDING + CONFIRMED + CHECKED_IN (non-terminal)
    cancelled_appointments: int = 0    # CANCELLED
    no_show_patients: int = 0          # NO_SHOW


class DoctorReportRow(BaseModel):
    doctor_id: str
    doctor_name: str
    specialty: str
    room_number: str
    total_appointments: int = 0
    online_appointments: int = 0
    walkin_patients: int = 0
    booked_count: int = 0
    total_checked_in: int = 0
    completed_consultations: int = 0
    pending_patients: int = 0
    cancelled_appointments: int = 0
    no_show_patients: int = 0
    avg_waiting_minutes: float = 0.0
    wait_sample_count: int = 0
    avg_consultation_minutes: float = 0.0
    consultation_sample_count: int = 0


class DailyReportTrendRow(BaseModel):
    report_date: date
    total_appointments: int = 0
    online_appointments: int = 0
    walkin_patients: int = 0
    total_checked_in: int = 0
    completed_consultations: int = 0
    pending_patients: int = 0
    cancelled_appointments: int = 0
    no_show_patients: int = 0


class OwnerOperationalReportResponse(BaseModel):
    clinic_id: str
    clinic_name: str
    period: ReportPeriod
    target_date: date
    start_date: date
    end_date: date
    doctor_id: Optional[str] = None
    generated_at_ist: str
    summary: ReportStatusCounts
    avg_waiting_minutes: float = 0.0
    wait_sample_count: int = 0
    avg_consultation_minutes: float = 0.0
    consultation_sample_count: int = 0
    doctor_breakdown: List[DoctorReportRow] = []
    daily_breakdown: List[DailyReportTrendRow] = []


# ---------------------------------------------------------------------------
# Screen 2: Clinic Profile, Timings & Operational Settings
# ---------------------------------------------------------------------------

VALID_WORKING_DAYS = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"}
VALID_LANGUAGES = {"en", "hi", "or"}
VALID_QUEUE_POLICIES = {
    "SLOT_AND_EMERGENCY",
    "APPOINTMENT_TIME_FIRST",
    "ARRIVAL_TIME_FIRST",
    "FIFO_STRICT",
}
VALID_RETURN_POLICIES = {"NEXT_IN_LINE", "END_OF_QUEUE", "AFTER_TWO_PATIENTS"}


class ClinicProfileResponse(BaseModel):
    clinic_id: str
    name: str
    registration_number: str
    phone: str
    email: str
    address: str
    city: str
    state: str
    pincode: str
    timezone: str
    opening_time: str
    closing_time: str
    working_days: List[str]


class ClinicProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    phone: Optional[str] = Field(default=None, min_length=7, max_length=20)
    email: Optional[EmailStr] = None
    address: Optional[str] = Field(default=None, min_length=3, max_length=500)
    city: Optional[str] = Field(default=None, min_length=2, max_length=100)
    state: Optional[str] = Field(default=None, min_length=2, max_length=100)
    pincode: Optional[str] = Field(default=None, min_length=4, max_length=20)
    opening_time: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    closing_time: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    working_days: Optional[List[str]] = None

    @field_validator("working_days")
    @classmethod
    def validate_working_days(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        normalized = [day.strip().upper() for day in v if day.strip()]
        invalid = [d for d in normalized if d not in VALID_WORKING_DAYS]
        if invalid:
            raise ValueError(f"Invalid working days: {invalid}")
        if not normalized:
            raise ValueError("Clinic must have at least one working day.")
        return normalized


class ClinicSettingsResponse(BaseModel):
    clinic_id: str
    # Queue policies
    daily_walkin_cutoff_time: Optional[str] = "20:00"
    online_appointment_grace_minutes: int = 20
    default_queue_ordering_policy: str = "SLOT_AND_EMERGENCY"
    skipped_patient_return_policy: str = "NEXT_IN_LINE"
    # Appointment limits
    max_advance_booking_days: int = 14
    default_online_slots_per_shift: int = 12
    default_walkin_slots_per_shift: int = 20
    allow_same_day_online_booking: bool = True
    max_appointments_per_patient_per_day: int = 2
    # Language defaults & Waiting room
    default_language: str = "en"
    supported_languages: List[str] = ["en", "hi", "or"]
    enable_audio_chime: bool = True
    audio_languages: List[str] = ["en", "hi", "or"]
    waiting_room_refresh_seconds: int = 15
    waiting_room_show_next_count: int = 3
    waiting_room_mask_patient_names: bool = True
    # Notification preferences
    notify_sms_enabled: bool = True
    notify_whatsapp_enabled: bool = False
    notify_email_enabled: bool = True
    notify_on_appointment_confirm: bool = True
    notify_on_token_issued: bool = True
    notify_near_turn_threshold: int = 3


class ClinicSettingsUpdate(BaseModel):
    daily_walkin_cutoff_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    online_appointment_grace_minutes: Optional[int] = Field(default=None, ge=5, le=120)
    default_queue_ordering_policy: Optional[str] = None
    skipped_patient_return_policy: Optional[str] = None
    max_advance_booking_days: Optional[int] = Field(default=None, ge=1, le=90)
    default_online_slots_per_shift: Optional[int] = Field(default=None, ge=1, le=100)
    default_walkin_slots_per_shift: Optional[int] = Field(default=None, ge=1, le=200)
    allow_same_day_online_booking: Optional[bool] = None
    max_appointments_per_patient_per_day: Optional[int] = Field(default=None, ge=1, le=10)
    default_language: Optional[str] = None
    supported_languages: Optional[List[str]] = None
    enable_audio_chime: Optional[bool] = None
    audio_languages: Optional[List[str]] = None
    waiting_room_refresh_seconds: Optional[int] = Field(default=None, ge=5, le=120)
    waiting_room_show_next_count: Optional[int] = Field(default=None, ge=1, le=10)
    waiting_room_mask_patient_names: Optional[bool] = None
    notify_sms_enabled: Optional[bool] = None
    notify_whatsapp_enabled: Optional[bool] = None
    notify_email_enabled: Optional[bool] = None
    notify_on_appointment_confirm: Optional[bool] = None
    notify_on_token_issued: Optional[bool] = None
    notify_near_turn_threshold: Optional[int] = Field(default=None, ge=1, le=10)

    @field_validator("default_queue_ordering_policy")
    @classmethod
    def validate_queue_policy(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_QUEUE_POLICIES:
            raise ValueError(f"Unsupported queue policy '{v}'")
        return v

    @field_validator("skipped_patient_return_policy")
    @classmethod
    def validate_return_policy(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_RETURN_POLICIES:
            raise ValueError(f"Unsupported return policy '{v}'")
        return v

    @field_validator("default_language")
    @classmethod
    def validate_default_lang(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_LANGUAGES:
            raise ValueError(f"Unsupported language '{v}'. Supported: en, hi, or")
        return v

    @field_validator("supported_languages", "audio_languages")
    @classmethod
    def validate_lang_list(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        cleaned = [lang.strip().lower() for lang in v if lang.strip()]
        invalid = [l for l in cleaned if l not in VALID_LANGUAGES]
        if invalid:
            raise ValueError(f"Unsupported languages: {invalid}")
        if not cleaned:
            raise ValueError("At least one language must remain enabled.")
        return cleaned


class OwnerFullSettingsResponse(BaseModel):
    clinic_profile: ClinicProfileResponse
    settings: ClinicSettingsResponse


# ---------------------------------------------------------------------------
# Staff & Receptionist Account Management
# ---------------------------------------------------------------------------

class StaffAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    clinic_id: str
    full_name: str
    email: Optional[str] = None
    phone: str
    role: str
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class StaffAccountCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    phone: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["RECEPTIONIST", "NURSE", "TV_DISPLAY", "ADMIN"] = "RECEPTIONIST"


class StaffAccountUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, min_length=8, max_length=20)
    is_active: Optional[bool] = None
