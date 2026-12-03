"""
Notification Orchestration & Delivery-Status Tracking Service
Dispatches real-time IN_APP alerts plus optional SMS, EMAIL, and WHATSAPP deliveries
according to clinic preferences and configured provider credentials.
"""

from datetime import date, datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenException, NotFoundException
from app.models.auth import User
from app.models.clinic import Clinic, ClinicSetting
from app.models.doctor import Doctor
from app.models.notification import Notification
from app.models.patient import Patient
from app.schemas.notification import (
    InAppNotificationFeedResponse,
    NotificationDeliveryOverviewResponse,
    NotificationEventType,
    NotificationItemResponse,
    ProviderAvailabilityItem,
)
from app.services.notification_providers import provider_registry


class NotificationService:
    """Service layer managing multi-channel clinic & patient notifications."""

    @classmethod
    def dispatch_event(
        cls,
        db: Session,
        clinic_id: str,
        event_type: NotificationEventType,
        title: str,
        message_body: str,
        patient_id: Optional[str] = None,
        user_id: Optional[str] = None,
        target_role: Optional[str] = None,
        reference_type: Optional[str] = None,
        reference_id: Optional[str] = None,
        recipient_phone: Optional[str] = None,
        recipient_email: Optional[str] = None,
        commit: bool = True,
    ) -> List[Notification]:
        """
        Records an authoritative IN_APP notification (DELIVERED) and evaluates enabled
        external channels (SMS, EMAIL, WHATSAPP). External channels without configured
        API credentials honestly record status='UNAVAILABLE'.
        Never stores diagnoses, clinical notes, or prescription drug names.
        """
        now = datetime.now(timezone.utc)
        patient = db.query(Patient).filter(Patient.id == patient_id).first() if patient_id else None
        phone_val = recipient_phone or (patient.phone if patient else "")
        email_val = recipient_email or (patient.email if patient else "")
        resolved_user_id = user_id or (patient.user_id if patient else None)

        in_app_recipient = resolved_user_id or patient_id or target_role or "CLINIC_STAFF"
        created_rows: List[Notification] = []

        # 1. Always deliver in-app notification
        in_app = Notification(
            clinic_id=clinic_id,
            user_id=resolved_user_id,
            patient_id=patient_id,
            channel="IN_APP",
            notification_type=event_type,
            title=title,
            recipient=str(in_app_recipient)[:100],
            message_body=message_body,
            status="DELIVERED",
            provider_name="clinicflow_in_app",
            reference_type=reference_type,
            reference_id=reference_id,
            target_role=target_role,
            is_read=False,
            sent_at=now,
            delivery_response="Delivered to ClinicFlow In-App Notification Center.",
        )
        db.add(in_app)
        created_rows.append(in_app)

        # 2. Evaluate ClinicSetting external channel preferences
        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        sms_enabled = setting.notify_sms_enabled if setting else True
        whatsapp_enabled = setting.notify_whatsapp_enabled if setting else False
        email_enabled = setting.notify_email_enabled if setting else True

        external_targets: List[tuple[str, bool, str]] = [
            ("SMS", sms_enabled, phone_val),
            ("WHATSAPP", whatsapp_enabled, phone_val),
            ("EMAIL", email_enabled, email_val or ""),
        ]

        for channel_name, is_enabled, target_addr in external_targets:
            if not is_enabled:
                continue
            provider = provider_registry.get(channel_name)
            if provider is None:
                continue

            result = provider.send(recipient=target_addr, title=title, message_body=message_body)
            ext_row = Notification(
                clinic_id=clinic_id,
                user_id=resolved_user_id,
                patient_id=patient_id,
                channel=channel_name,
                notification_type=event_type,
                title=title,
                recipient=(target_addr or "NO_RECIPIENT")[:100],
                message_body=message_body,
                status=result.status,
                provider_name=result.provider_name,
                reference_type=reference_type,
                reference_id=reference_id,
                target_role=target_role,
                is_read=False,
                sent_at=now if result.status in ("SENT", "DELIVERED") else None,
                delivery_response=result.detail,
            )
            db.add(ext_row)
            created_rows.append(ext_row)

        if commit:
            db.commit()
            for row in created_rows:
                db.refresh(row)
        return created_rows

    @classmethod
    def emit_booking_confirmation(
        cls,
        db: Session,
        clinic_id: str,
        appointment_id: str,
        patient_id: str,
        doctor_name: str,
        cabin: str,
        appt_date: date,
        slot_time: str,
        display_token: Optional[str] = None,
        commit: bool = True,
    ) -> List[Notification]:
        clinic = db.query(Clinic).filter(Clinic.id == clinic_id).first()
        clinic_label = clinic.name if clinic else "ClinicFlow"
        token_note = f" (Token {display_token})" if display_token else ""
        msg = (
            f"Appointment confirmed at {clinic_label} with Dr. {doctor_name} (Cabin {cabin}) on "
            f"{appt_date.isoformat()} at {slot_time[:5]} IST{token_note}."
        )
        return cls.dispatch_event(
            db=db,
            clinic_id=clinic_id,
            event_type="BOOKING_CONFIRMATION",
            title="Booking Confirmation",
            message_body=msg,
            patient_id=patient_id,
            target_role="PATIENT",
            reference_type="appointment",
            reference_id=appointment_id,
            commit=commit,
        )

    @classmethod
    def emit_appointment_cancellation(
        cls,
        db: Session,
        clinic_id: str,
        appointment_id: str,
        patient_id: str,
        doctor_name: str,
        appt_date: date,
        reason: str,
    ) -> List[Notification]:
        msg = (
            f"Appointment on {appt_date.isoformat()} with Dr. {doctor_name} has been cancelled. "
            f"Reason: {reason}"
        )
        return cls.dispatch_event(
            db=db,
            clinic_id=clinic_id,
            event_type="APPOINTMENT_CANCELLATION",
            title="Appointment Cancelled",
            message_body=msg,
            patient_id=patient_id,
            target_role="PATIENT",
            reference_type="appointment",
            reference_id=appointment_id,
        )

    @classmethod
    def emit_queue_change(
        cls,
        db: Session,
        clinic_id: str,
        doctor_id: str,
        doctor_name: str,
        summary_text: str,
        patient_id: Optional[str] = None,
        token_id: Optional[str] = None,
    ) -> List[Notification]:
        return cls.dispatch_event(
            db=db,
            clinic_id=clinic_id,
            event_type="QUEUE_CHANGED",
            title=f"Queue Update • Dr. {doctor_name}",
            message_body=summary_text,
            patient_id=patient_id,
            target_role="ALL_STAFF",
            reference_type="token" if token_id else "queue",
            reference_id=token_id or doctor_id,
        )

    @classmethod
    def emit_token_called(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        patient_id: str,
        display_token: str,
        doctor_name: str,
        cabin: str,
    ) -> List[Notification]:
        msg = f"Token {display_token} is now called. Please proceed to Cabin {cabin} (Dr. {doctor_name})."
        return cls.dispatch_event(
            db=db,
            clinic_id=clinic_id,
            event_type="TOKEN_CALLED",
            title=f"Token {display_token} Called",
            message_body=msg,
            patient_id=patient_id,
            target_role="PATIENT",
            reference_type="token",
            reference_id=token_id,
        )

    @classmethod
    def emit_follow_up_reminder(
        cls,
        db: Session,
        clinic_id: str,
        patient_id: str,
        doctor_id: str,
        follow_up_date: date,
        consultation_id: Optional[str] = None,
    ) -> List[Notification]:
        doctor = db.query(Doctor).filter(Doctor.id == doctor_id, Doctor.clinic_id == clinic_id).first()
        if not doctor:
            raise NotFoundException("Doctor", doctor_id)
        patient = db.query(Patient).filter(Patient.id == patient_id, Patient.clinic_id == clinic_id).first()
        if not patient:
            raise NotFoundException("Patient", patient_id)
        clinic = db.query(Clinic).filter(Clinic.id == clinic_id).first()
        clinic_name = clinic.name if clinic else "ClinicFlow"
        # Strictly exclude diagnoses, clinical notes, or prescription drug names!
        msg = (
            f"Follow-up visit reminder at {clinic_name} with Dr. {doctor.name} (Cabin {doctor.room_number}) "
            f"scheduled for {follow_up_date.isoformat()}."
        )
        return cls.dispatch_event(
            db=db,
            clinic_id=clinic_id,
            event_type="FOLLOW_UP_REMINDER",
            title="Follow-Up Visit Reminder",
            message_body=msg,
            patient_id=patient.id,
            target_role="PATIENT",
            reference_type="consultation" if consultation_id else "appointment",
            reference_id=consultation_id or patient.id,
        )

    @classmethod
    def get_in_app_feed(
        cls, db: Session, clinic_id: str, current_user: User, limit: int = 50
    ) -> InAppNotificationFeedResponse:
        if current_user.role == "TV_DISPLAY":
            raise ForbiddenException("Public TV Display accounts cannot access personal notifications.")

        query = db.query(Notification).filter(
            Notification.clinic_id == clinic_id,
            Notification.channel == "IN_APP",
        )
        if current_user.role == "PATIENT":
            patient = db.query(Patient).filter(
                Patient.clinic_id == clinic_id,
                or_(Patient.user_id == current_user.id, Patient.phone == current_user.phone),
            ).first()
            pid = patient.id if patient else "__none__"
            query = query.filter(or_(Notification.user_id == current_user.id, Notification.patient_id == pid))

        rows = query.order_by(Notification.created_at.desc()).limit(limit).all()
        unread_count = sum(1 for r in rows if not r.is_read)
        return InAppNotificationFeedResponse(
            unread_count=unread_count,
            notifications=[NotificationItemResponse.model_validate(r) for r in rows],
        )

    @classmethod
    def mark_as_read(
        cls, db: Session, clinic_id: str, notification_id: str, current_user: User
    ) -> NotificationItemResponse:
        if current_user.role == "TV_DISPLAY":
            raise ForbiddenException("Public TV Display accounts cannot modify notifications.")

        row = db.query(Notification).filter(
            Notification.id == notification_id,
            Notification.clinic_id == clinic_id,
        ).first()
        if not row:
            raise NotFoundException("Notification", notification_id)

        if current_user.role == "PATIENT":
            patient = db.query(Patient).filter(
                Patient.clinic_id == clinic_id,
                or_(Patient.user_id == current_user.id, Patient.phone == current_user.phone),
            ).first()
            allowed = row.user_id == current_user.id or (patient is not None and row.patient_id == patient.id)
            if not allowed:
                raise ForbiddenException("Patients may only mark their own notifications read.")

        row.is_read = True
        row.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
        return NotificationItemResponse.model_validate(row)

    @classmethod
    def mark_all_read(cls, db: Session, clinic_id: str, current_user: User) -> int:
        if current_user.role == "TV_DISPLAY":
            raise ForbiddenException("Public TV Display accounts cannot modify notifications.")

        query = db.query(Notification).filter(
            Notification.clinic_id == clinic_id,
            Notification.channel == "IN_APP",
            Notification.is_read == False,
        )
        if current_user.role == "PATIENT":
            patient = db.query(Patient).filter(
                Patient.clinic_id == clinic_id,
                or_(Patient.user_id == current_user.id, Patient.phone == current_user.phone),
            ).first()
            pid = patient.id if patient else "__none__"
            query = query.filter(or_(Notification.user_id == current_user.id, Notification.patient_id == pid))

        rows = query.all()
        now = datetime.now(timezone.utc)
        for r in rows:
            r.is_read = True
            r.read_at = now
        db.commit()
        return len(rows)

    @classmethod
    def get_delivery_overview(
        cls,
        db: Session,
        clinic_id: str,
        current_user: User,
        channel: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 50,
    ) -> NotificationDeliveryOverviewResponse:
        if current_user.role == "TV_DISPLAY":
            raise ForbiddenException("Public TV Display accounts cannot view notification delivery logs.")

        query = db.query(Notification).filter(Notification.clinic_id == clinic_id)
        if current_user.role == "PATIENT":
            patient = db.query(Patient).filter(
                Patient.clinic_id == clinic_id,
                or_(Patient.user_id == current_user.id, Patient.phone == current_user.phone),
            ).first()
            pid = patient.id if patient else "__none__"
            query = query.filter(or_(Notification.user_id == current_user.id, Notification.patient_id == pid))
        if channel:
            query = query.filter(Notification.channel == channel.upper())
        if status_filter:
            query = query.filter(Notification.status == status_filter.upper())

        rows = query.order_by(Notification.created_at.desc()).limit(limit).all()
        raw_providers = provider_registry.get_availability_status()
        providers_map: Dict[str, ProviderAvailabilityItem] = {
            k: ProviderAvailabilityItem(**v) for k, v in raw_providers.items()
        }
        return NotificationDeliveryOverviewResponse(
            providers=providers_map,
            total_logs=len(rows),
            delivery_logs=[NotificationItemResponse.model_validate(r) for r in rows],
        )
