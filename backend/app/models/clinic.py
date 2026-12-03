"""
Clinic and Clinic Settings Models
"""

import uuid
from typing import Optional
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Clinic(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Primary tenant entity representing the medical facility."""

    __tablename__ = "clinics"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Bhubaneswar")
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="Odisha")
    pincode: Mapped[str] = mapped_column(String(20), nullable=False, default="751001")
    timezone: Mapped[str] = mapped_column(String(50), nullable=False, default="Asia/Kolkata")
    opening_time: Mapped[str] = mapped_column(String(10), nullable=False, default="08:30")
    closing_time: Mapped[str] = mapped_column(String(10), nullable=False, default="20:30")
    working_days_json: Mapped[str] = mapped_column(
        Text, nullable=False, default='["MON","TUE","WED","THU","FRI","SAT"]'
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    settings: Mapped[Optional["ClinicSetting"]] = relationship("ClinicSetting", back_populates="clinic", uselist=False, cascade="all, delete-orphan")


class ClinicSetting(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Operational settings, cutoff times, queue policies, limits, language, waiting room & notifications."""

    __tablename__ = "clinic_settings"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    # Queue policies
    daily_walkin_cutoff_time: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, default="20:00")
    online_appointment_grace_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    default_queue_ordering_policy: Mapped[str] = mapped_column(String(50), nullable=False, default="SLOT_AND_EMERGENCY")
    skipped_patient_return_policy: Mapped[str] = mapped_column(String(50), nullable=False, default="NEXT_IN_LINE")

    # Appointment limits
    max_advance_booking_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    default_online_slots_per_shift: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    default_walkin_slots_per_shift: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    allow_same_day_online_booking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_appointments_per_patient_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=2)

    # Language defaults & waiting room settings
    default_language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    supported_languages: Mapped[str] = mapped_column(String(50), nullable=False, default="en,hi,or")
    enable_audio_chime: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    audio_languages: Mapped[str] = mapped_column(String(50), nullable=False, default="en,hi,or")
    waiting_room_refresh_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    waiting_room_show_next_count: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    waiting_room_mask_patient_names: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Notification preferences
    notify_sms_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_whatsapp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notify_email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_on_appointment_confirm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_on_token_issued: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_near_turn_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    # Relationships
    clinic: Mapped["Clinic"] = relationship("Clinic", back_populates="settings")
