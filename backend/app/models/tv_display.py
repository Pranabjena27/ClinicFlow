"""
Waiting Room TV Display Configuration Model
Enables Clinic Owners to configure multiple lobby TV screens with custom
doctor visibility filters, layout modes (SINGLE_DOCTOR, TWO_DOCTORS, MULTI_COLUMN),
privacy controls, and clinic announcements.
"""

from typing import Optional
from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TVDisplay(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-screen Waiting Room TV configuration scoped to a clinic."""

    __tablename__ = "tv_displays"
    __table_args__ = (
        UniqueConstraint("clinic_id", "screen_code", name="uq_tv_display_clinic_screen_code"),
    )

    clinic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    screen_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    layout_mode: Mapped[str] = mapped_column(
        String(30), nullable=False, default="MULTI_COLUMN"
    )  # SINGLE_DOCTOR, TWO_DOCTORS, MULTI_COLUMN
    visible_doctor_ids_json: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )  # JSON array of doctor IDs; null/empty means show all active doctors
    announcement_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    announcement_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    show_masked_patient_name: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Relationships
    clinic: Mapped["Clinic"] = relationship("Clinic")
