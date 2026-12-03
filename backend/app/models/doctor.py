"""
Doctor, Specialty, DoctorSpecialties, DoctorSchedules, and DoctorLeaves Models
"""

import uuid
from datetime import date, datetime, timezone
from typing import List, Optional
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Specialty(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Clinical specialty department (e.g. Cardiology, Pediatrics)."""

    __tablename__ = "specialties"
    __table_args__ = (
        UniqueConstraint("clinic_id", "code", name="uq_specialty_clinic_code"),
    )

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    doctor_specialties: Mapped[List["DoctorSpecialty"]] = relationship(
        "DoctorSpecialty", back_populates="specialty"
    )


class Doctor(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Clinical practitioner profile."""

    __tablename__ = "doctors"
    __table_args__ = (
        UniqueConstraint("clinic_id", "medical_reg_no", name="uq_doctor_clinic_reg_no"),
    )

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False, index=True
    )
    medical_reg_no: Mapped[str] = mapped_column(String(100), nullable=False)
    qualification: Mapped[str] = mapped_column(String(255), nullable=False)
    room_number: Mapped[str] = mapped_column(String(50), nullable=False)
    consultation_fee: Mapped[float] = mapped_column(Numeric(10, 2), default=0.00, nullable=False)
    avg_consult_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="AVAILABLE", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Individual queue settings
    daily_token_limit: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    auto_call_next: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User")
    specialties: Mapped[List["DoctorSpecialty"]] = relationship(
        "DoctorSpecialty", back_populates="doctor", cascade="all, delete-orphan"
    )
    schedules: Mapped[List["DoctorSchedule"]] = relationship(
        "DoctorSchedule", back_populates="doctor", cascade="all, delete-orphan"
    )
    leaves: Mapped[List["DoctorLeave"]] = relationship(
        "DoctorLeave", back_populates="doctor", cascade="all, delete-orphan"
    )

    @property
    def name(self) -> str:
        """Convenience property resolving full name from linked User."""
        return self.user.full_name if self.user else "Doctor"

    @property
    def cabin_number(self) -> str:
        """Alias for room_number."""
        return self.room_number


class DoctorSpecialty(Base, UUIDPrimaryKeyMixin):
    """Maps doctors to their primary and secondary medical specialties."""

    __tablename__ = "doctor_specialties"
    __table_args__ = (
        UniqueConstraint("doctor_id", "specialty_id", name="uq_doctor_specialty"),
    )

    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    specialty_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("specialties.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="specialties")
    specialty: Mapped["Specialty"] = relationship("Specialty", back_populates="doctor_specialties")


class DoctorSchedule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Weekly shift rules and slot limits per doctor."""

    __tablename__ = "doctor_schedules"

    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0=Monday, 6=Sunday
    shift_name: Mapped[str] = mapped_column(String(50), default="Morning", nullable=False)
    start_time: Mapped[str] = mapped_column(String(8), nullable=False)  # HH:MM:SS
    end_time: Mapped[str] = mapped_column(String(8), nullable=False)  # HH:MM:SS
    slot_duration_mins: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    max_online_slots: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    max_walkin_slots: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="schedules")


class DoctorLeave(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Doctor planned holidays, medical leaves, and conference absences."""

    __tablename__ = "doctor_leaves"

    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    leave_type: Mapped[str] = mapped_column(String(50), default="ANNUAL", nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="leaves")
