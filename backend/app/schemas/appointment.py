"""
Appointment Schemas (Pydantic v2)
Strict validation for online and receptionist appointment scheduling,
rescheduling, cancellation, and check-in.
"""

from datetime import date, datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


AppointmentStatusType = Literal["PENDING", "CONFIRMED", "CHECKED_IN", "CANCELLED", "COMPLETED", "NO_SHOW"]
AppointmentSourceType = Literal["ONLINE", "WALK_IN", "PHONE"]


class AppointmentCreate(BaseModel):
    """Payload to schedule a new appointment."""
    doctor_id: str = Field(..., description="Target doctor UUID")
    patient_id: Optional[str] = Field(None, description="Existing patient UUID. If omitted, patient fields must be provided")
    appointment_date: date = Field(..., description="Appointment date (YYYY-MM-DD)")
    slot_start_time: str = Field(..., description="Slot start time (HH:MM or HH:MM:SS)")
    slot_end_time: str = Field(..., description="Slot end time (HH:MM or HH:MM:SS)")
    source: AppointmentSourceType = Field(default="ONLINE", description="Booking intake channel")
    reason: Optional[str] = Field(None, max_length=500, description="Chief medical complaint or purpose of visit")

    # Walk-in / Self-register patient information when patient_id is not yet known
    patient_name: Optional[str] = Field(None, max_length=255, description="Full patient name")
    patient_phone: Optional[str] = Field(None, min_length=10, max_length=20, description="Patient contact number")
    patient_gender: Optional[str] = Field(None, description="Patient gender (MALE, FEMALE, OTHER)")
    patient_age: Optional[int] = Field(None, ge=0, le=130, description="Age in years")
    patient_email: Optional[str] = Field(None, description="Optional email address")
    patient_address: Optional[str] = Field(None, description="Optional address")

    @field_validator("slot_start_time", "slot_end_time")
    @classmethod
    def normalize_time(cls, v: str) -> str:
        parts = v.strip().split(":")
        if len(parts) == 2:
            return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:00"
        elif len(parts) == 3:
            return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:{parts[2].zfill(2)}"
        raise ValueError("Time must be in HH:MM or HH:MM:SS format")


class AppointmentReschedule(BaseModel):
    """Payload to reschedule an existing appointment to a new date and time slot."""
    new_appointment_date: date = Field(..., description="New target date (YYYY-MM-DD)")
    new_slot_start_time: str = Field(..., description="New slot start time (HH:MM or HH:MM:SS)")
    new_slot_end_time: str = Field(..., description="New slot end time (HH:MM or HH:MM:SS)")
    reschedule_reason: str = Field(..., min_length=3, max_length=500, description="Documented reason for rescheduling")

    @field_validator("new_slot_start_time", "new_slot_end_time")
    @classmethod
    def normalize_time(cls, v: str) -> str:
        parts = v.strip().split(":")
        if len(parts) == 2:
            return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:00"
        elif len(parts) == 3:
            return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:{parts[2].zfill(2)}"
        raise ValueError("Time must be in HH:MM or HH:MM:SS format")


class AppointmentCancel(BaseModel):
    """Payload to cancel an appointment."""
    cancellation_reason: str = Field(..., min_length=3, max_length=500, description="Documented cancellation reason")


class AppointmentCheckIn(BaseModel):
    """Payload for front-desk reception check-in upon physical arrival."""
    is_priority: bool = Field(default=False, description="Whether this arrival qualifies as emergency/senior priority")
    priority_reason: Optional[str] = Field(None, max_length=255, description="Clinical or triage reason if priority is set")


class AppointmentResponse(BaseModel):
    """Detailed response for an appointment."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    clinic_id: str
    doctor_id: str
    doctor_name: str
    doctor_specialty: str
    doctor_room_number: Optional[str] = None
    consultation_fee: float
    patient_id: str
    patient_uhid: str
    patient_name: str
    patient_phone: str
    appointment_date: date
    slot_start_time: str
    slot_end_time: str
    source: str
    status: str
    reason: Optional[str] = None
    cancellation_reason: Optional[str] = None
    rescheduled_from_id: Optional[str] = None
    checked_in_at: Optional[datetime] = None
    token_id: Optional[str] = None
    token_number: Optional[int] = None
    display_token: Optional[str] = None
    token_status: Optional[str] = None
    is_arrived: bool = False
    created_at: datetime
    updated_at: datetime


class AppointmentSummaryResponse(BaseModel):
    """KPI summary of today's appointment bookings."""
    target_date: date
    total_appointments: int
    confirmed: int
    checked_in: int
    pending: int
    completed: int
    cancelled: int
    no_show: int

