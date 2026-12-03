"""
Appointment Entity Model (Decoupled from live Queue Tokens)
"""

import uuid
from datetime import date, datetime, timezone
from typing import Optional
from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Appointment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Scheduled calendar consultation booking."""

    __tablename__ = "appointments"
    __table_args__ = (
        Index(
            "uq_appointment_active_slot",
            "doctor_id",
            "appointment_date",
            "slot_start_time",
            unique=True,
            postgresql_where=text("status != 'CANCELLED'"),
            sqlite_where=text("status != 'CANCELLED'"),
        ),
    )

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    appointment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    slot_start_time: Mapped[str] = mapped_column(String(8), nullable=False)  # HH:MM:SS
    slot_end_time: Mapped[str] = mapped_column(String(8), nullable=False)    # HH:MM:SS
    source: Mapped[str] = mapped_column(String(50), default="ONLINE", nullable=False)  # ONLINE, WALK_IN, PHONE
    status: Mapped[str] = mapped_column(
        String(50), default="CONFIRMED", nullable=False, index=True
    )  # PENDING, CONFIRMED, CHECKED_IN, CANCELLED, COMPLETED, NO_SHOW
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rescheduled_from_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True
    )
    checked_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    doctor: Mapped["Doctor"] = relationship("Doctor")
    patient: Mapped["Patient"] = relationship("Patient")
    token: Mapped[Optional["Token"]] = relationship("Token", back_populates="appointment", uselist=False)
    rescheduled_from: Mapped[Optional["Appointment"]] = relationship(
        "Appointment", remote_side="Appointment.id", foreign_keys=[rescheduled_from_id]
    )
