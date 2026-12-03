"""
Billing and Payment Transaction Model
"""

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Payment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Financial transaction record for patient consultation fees, registrations, and procedures.
    """

    __tablename__ = "payments"

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    appointment_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    token_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("tokens.id", ondelete="SET NULL"), nullable=True, index=True
    )
    receipt_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(50), nullable=False)  # CASH, UPI, CARD, NETBANKING
    status: Mapped[str] = mapped_column(
        String(50), default="COMPLETED", nullable=False, index=True
    )  # PENDING, COMPLETED, REFUNDED, FAILED
    transaction_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    collected_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    patient: Mapped["Patient"] = relationship("Patient")
    collector: Mapped["User"] = relationship("User")

