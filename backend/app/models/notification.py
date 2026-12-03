"""
Notification Entity Model: In-App & External Multi-Channel Delivery Tracking (IN_APP, SMS, WHATSAPP, EMAIL)
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Notification(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Tracks in-app alerts and external notifications dispatched to patients and clinic staff.
    Never stores sensitive clinical notes, diagnoses, or prescriptions.
    """

    __tablename__ = "notifications"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    patient_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    channel: Mapped[str] = mapped_column(String(50), nullable=False)  # IN_APP, SMS, WHATSAPP, EMAIL
    notification_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # BOOKING_CONFIRMATION, APPOINTMENT_CANCELLATION, QUEUE_CHANGED, TOKEN_CALLED, FOLLOW_UP_REMINDER
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="ClinicFlow Notification")
    recipient: Mapped[str] = mapped_column(String(100), nullable=False)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), default="PENDING", nullable=False, index=True
    )  # PENDING, DELIVERED, SENT, UNAVAILABLE, FAILED, READ
    provider_name: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    reference_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    target_role: Mapped[Optional[str]] = mapped_column(String(30), nullable=True, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User")
    patient: Mapped[Optional["Patient"]] = relationship("Patient")
