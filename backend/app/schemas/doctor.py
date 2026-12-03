"""
Doctor, Specialty, Schedule, and Leave Schemas
Strictly typed Pydantic v2 schemas for all Doctor & Specialty operations.
"""

from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


# -----------------------------------------------------------------------------
# 1. Specialty Schemas
# -----------------------------------------------------------------------------
class SpecialtyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=20, description="Short unique code e.g. CRD")
    description: Optional[str] = None
    is_active: bool = True


class SpecialtyUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    code: Optional[str] = Field(None, min_length=2, max_length=20)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class SpecialtyResponse(BaseModel):
    id: str
    clinic_id: str
    name: str
    code: str
    description: Optional[str] = None
    is_active: bool
    doctor_count: int = 0


# -----------------------------------------------------------------------------
# 2. Doctor Specialty Assignment Schemas
# -----------------------------------------------------------------------------
class DoctorSpecialtyAssign(BaseModel):
    specialty_id: str
    is_primary: bool = False


class DoctorSpecialtyResponse(BaseModel):
    specialty_id: str
    name: str
    code: str
    is_primary: bool


# -----------------------------------------------------------------------------
# 3. Doctor Schedule Schemas
# -----------------------------------------------------------------------------
class DoctorScheduleCreate(BaseModel):
    day_of_week: int = Field(..., ge=0, le=6, description="0=Monday, 6=Sunday")
    shift_name: str = Field(default="Morning Shift", max_length=50)
    start_time: str = Field(..., description="Format HH:MM or HH:MM:SS")
    end_time: str = Field(..., description="Format HH:MM or HH:MM:SS")
    slot_duration_mins: int = Field(default=15, ge=5, le=120)
    max_online_slots: int = Field(default=15, ge=0)
    max_walkin_slots: int = Field(default=25, ge=0)
    is_active: bool = True


class DoctorScheduleUpdate(BaseModel):
    day_of_week: Optional[int] = Field(None, ge=0, le=6)
    shift_name: Optional[str] = Field(None, max_length=50)
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    slot_duration_mins: Optional[int] = Field(None, ge=5, le=120)
    max_online_slots: Optional[int] = Field(None, ge=0)
    max_walkin_slots: Optional[int] = Field(None, ge=0)
    is_active: Optional[bool] = None


class DoctorScheduleResponse(BaseModel):
    id: str
    doctor_id: str
    day_of_week: int
    day_name: str
    shift_name: str
    start_time: str
    end_time: str
    slot_duration_mins: int
    max_online_slots: int
    max_walkin_slots: int
    is_active: bool


# -----------------------------------------------------------------------------
# 4. Doctor Leave & Holiday Schemas
# -----------------------------------------------------------------------------
class DoctorLeaveCreate(BaseModel):
    start_date: date
    end_date: date
    reason: str = Field(..., min_length=2, max_length=255)
    leave_type: str = Field(default="ANNUAL", description="ANNUAL, CASUAL, SICK, CONFERENCE")


class DoctorLeaveResponse(BaseModel):
    id: str
    doctor_id: str
    clinic_id: str
    start_date: date
    end_date: date
    reason: str
    leave_type: str
    is_approved: bool
    created_at: datetime


# -----------------------------------------------------------------------------
# 5. Doctor Queue Settings Schema
# -----------------------------------------------------------------------------
class DoctorQueueSettingsUpdate(BaseModel):
    daily_token_limit: Optional[int] = Field(None, ge=1, le=200)
    auto_call_next: Optional[bool] = None
    buffer_minutes: Optional[int] = Field(None, ge=0, le=60)


# -----------------------------------------------------------------------------
# 6. Doctor Master Profile Schemas
# -----------------------------------------------------------------------------
class DoctorCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    email: Optional[EmailStr] = None
    phone: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=6, max_length=128)
    medical_reg_no: str = Field(..., min_length=3, max_length=100)
    qualification: str = Field(..., min_length=2, max_length=255)
    room_number: str = Field(..., min_length=1, max_length=50)
    consultation_fee: float = Field(default=0.00, ge=0.0)
    avg_consult_minutes: int = Field(default=15, ge=5, le=120)
    primary_specialty_id: str
    secondary_specialty_ids: List[str] = []
    daily_token_limit: int = Field(default=50, ge=1)
    auto_call_next: bool = False
    buffer_minutes: int = Field(default=0, ge=0)
    initial_schedules: Optional[List[DoctorScheduleCreate]] = None


class DoctorUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=255)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    qualification: Optional[str] = Field(None, min_length=2, max_length=255)
    room_number: Optional[str] = Field(None, min_length=1, max_length=50)
    consultation_fee: Optional[float] = Field(None, ge=0.0)
    avg_consult_minutes: Optional[int] = Field(None, ge=5, le=120)
    status: Optional[str] = Field(None, description="AVAILABLE, ON_BREAK, OFF_DUTY, IN_CONSULTATION")
    is_active: Optional[bool] = None
    daily_token_limit: Optional[int] = Field(None, ge=1)
    auto_call_next: Optional[bool] = None
    buffer_minutes: Optional[int] = Field(None, ge=0)


class DoctorDetailResponse(BaseModel):
    id: str
    user_id: str
    full_name: str
    email: Optional[str] = None
    phone: str
    medical_reg_no: str
    qualification: str
    room_number: str
    consultation_fee: float
    avg_consult_minutes: int
    status: str
    is_active: bool
    daily_token_limit: int
    auto_call_next: bool
    buffer_minutes: int
    specialties: List[DoctorSpecialtyResponse]
    schedules: List[DoctorScheduleResponse]
    upcoming_leaves: List[DoctorLeaveResponse]
    is_on_leave: bool = False


class DoctorSummaryResponse(BaseModel):
    id: str
    full_name: str
    qualification: str
    room_number: str
    consultation_fee: float
    avg_consult_minutes: int
    status: str
    is_active: bool
    is_available: bool
    primary_specialty: Optional[DoctorSpecialtyResponse] = None
    specialties: List[DoctorSpecialtyResponse] = []
    active_working_days: List[str] = []
    leave_notice: Optional[str] = None


# -----------------------------------------------------------------------------
# 7. Slot Generation & Availability Schemas
# -----------------------------------------------------------------------------
class TimeSlotItem(BaseModel):
    slot_start_time: str
    slot_end_time: str
    display_time: str
    shift_name: str
    is_available: bool
    unavailability_reason: Optional[str] = None


class DoctorAvailableSlotsResponse(BaseModel):
    doctor_id: str
    doctor_name: str
    date: date
    day_name: str
    is_on_leave: bool
    leave_reason: Optional[str] = None
    total_slots: int
    available_slots: int
    slots: List[TimeSlotItem]

