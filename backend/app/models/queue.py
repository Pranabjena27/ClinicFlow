"""
Queue Management Models: TokenSequence, Token, and QueueEvent
"""

import uuid
from datetime import date, datetime, timezone
from typing import List, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TokenSequence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Authoritative daily queue counter partition per doctor.
    Supports row-level pessimistic locking (`SELECT ... FOR UPDATE`) during token issuance.
    """

    __tablename__ = "token_sequences"
    __table_args__ = (
        UniqueConstraint("doctor_id", "sequence_date", name="uq_token_sequence_doctor_date"),
    )

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sequence_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    current_serving_token: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_assigned_token: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    paused_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    paused_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    doctor: Mapped["Doctor"] = relationship("Doctor")
    tokens: Mapped[List["Token"]] = relationship(
        "Token", back_populates="sequence", cascade="all, delete-orphan", order_by="Token.token_number"
    )


class Token(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Real-time physical waiting queue token entity.
    Online bookings reserve a token (is_arrived=False, status='RESERVED') until physical check-in.
    """

    __tablename__ = "tokens"
    __table_args__ = (
        UniqueConstraint("token_sequence_id", "token_number", name="uq_token_sequence_number"),
    )

    token_sequence_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("token_sequences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    appointment_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    token_number: Mapped[int] = mapped_column(Integer, nullable=False)
    display_token: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(50), default="WALK_IN", nullable=False)  # ONLINE, WALK_IN, EMERGENCY
    is_arrived: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), default="WAITING", nullable=False, index=True
    )  # RESERVED, WAITING, CALLED, IN_CONSULTATION, ON_HOLD, COMPLETED, NO_SHOW, CANCELLED
    is_priority: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    priority_set_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    checked_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    called_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consultation_start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consultation_end_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    call_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    returned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    skip_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    estimated_wait_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    sequence: Mapped["TokenSequence"] = relationship("TokenSequence", back_populates="tokens")
    doctor: Mapped["Doctor"] = relationship("Doctor")
    patient: Mapped["Patient"] = relationship("Patient")
    appointment: Mapped[Optional["Appointment"]] = relationship("Appointment", back_populates="token")
    events: Mapped[List["QueueEvent"]] = relationship(
        "QueueEvent", back_populates="token", cascade="all, delete-orphan", order_by="QueueEvent.created_at"
    )


class QueueEvent(Base, UUIDPrimaryKeyMixin):
    """
    Real-time audit log recording every queue state transition and call event.
    """

    __tablename__ = "queue_events"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    new_status: Mapped[str] = mapped_column(String(50), nullable=False)
    triggered_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    token: Mapped["Token"] = relationship("Token", back_populates="events")

