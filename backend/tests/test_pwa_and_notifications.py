"""
Automated Test Suite for ClinicFlow Notification Infrastructure & Privacy Rules
Verifies:
- All 5 notification events: BOOKING_CONFIRMATION, APPOINTMENT_CANCELLATION, QUEUE_CHANGED, TOKEN_CALLED, FOLLOW_UP_REMINDER
- In-app notifications (DELIVERED status, unread counts, mark read, mark all read)
- Optional external providers (SMS, Email, WhatsApp) return UNAVAILABLE without credentials
- Configured external providers return SENT status without hardcoded secrets
- Privacy guard: Follow-up reminders contain ZERO diagnoses, notes, or prescription drug names
- RBAC & Tenant isolation: TV_DISPLAY gets 403 Forbidden; Patients only see their own notifications
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pytest
from fastapi import Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ForbiddenException
from app.database.session import SessionLocal
from app.models.auth import User
from app.models.clinic import Clinic, ClinicSetting
from app.models.doctor import Doctor, DoctorSchedule, DoctorSpecialty, Specialty
from app.models.notification import Notification
from app.models.patient import Patient
from app.schemas.appointment import AppointmentCancel, AppointmentCreate
from app.schemas.emr import ConsultationFinalize, DiagnosisCreate, PrescriptionItemCreate
from app.schemas.notification import FollowUpReminderCreate
from app.schemas.queue import WalkInTokenCreate
from app.services.appointment_service import AppointmentService
from app.services.consultation_service import ConsultationService
from app.services.notification_providers import provider_registry
from app.services.notification_service import NotificationService
from app.services.queue_service import QueueService
from app.api.v1.endpoints.notifications import (
    get_delivery_logs as api_get_delivery_logs,
    get_in_app_notifications as api_get_in_app_notifications,
    get_provider_status as api_get_provider_status,
)


@pytest.fixture
def notify_ctx():
    """Creates an isolated clinic with doctor schedule, two patients, staff, and TV account."""
    db: Session = SessionLocal()
    unique = uuid.uuid4().hex[:6]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    clinic = Clinic(
        id=str(uuid.uuid4()),
        name=f"Notify Care Clinic {unique}",
        registration_number=f"REG-NOTIF-{unique}",
        address="Plot 88, Saheed Nagar, Bhubaneswar",
        phone=f"+916749{unique}",
        email=f"notify-{unique}@clinicflow.org",
        opening_time="08:00",
        closing_time="20:00",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    clinic_setting = ClinicSetting(
        clinic_id=clinic.id,
        notify_sms_enabled=True,
        notify_email_enabled=True,
        notify_whatsapp_enabled=True,
    )
    db.add(clinic_setting)

    rec_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"rec-{unique}@clinicflow.org",
        phone=f"+919501{unique}",
        hashed_password="argon2id$mock",
        full_name="Receptionist Suman",
        role="RECEPTIONIST",
        is_active=True,
    )
    doc_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"doc-{unique}@clinicflow.org",
        phone=f"+919502{unique}",
        hashed_password="argon2id$mock",
        full_name="Dr. Susanta Panda",
        role="DOCTOR",
        is_active=True,
    )
    pat_user_1 = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"pat1-{unique}@clinicflow.org",
        phone=f"+919503{unique}",
        hashed_password="argon2id$mock",
        full_name="Patient Subham Das",
        role="PATIENT",
        is_active=True,
    )
    pat_user_2 = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"pat2-{unique}@clinicflow.org",
        phone=f"+919504{unique}",
        hashed_password="argon2id$mock",
        full_name="Patient Ananya Sen",
        role="PATIENT",
        is_active=True,
    )
    tv_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        email=f"tv-{unique}@clinicflow.org",
        phone=f"+919505{unique}",
        hashed_password="argon2id$mock",
        full_name="TV Lobby Screen",
        role="TV_DISPLAY",
        is_active=True,
    )
    db.add_all([rec_user, doc_user, pat_user_1, pat_user_2, tv_user])
    db.flush()

    spec = Specialty(clinic_id=clinic.id, name="General Medicine", code=f"MED{unique[:3].upper()}")
    db.add(spec)
    db.flush()

    doctor = Doctor(
        clinic_id=clinic.id,
        user_id=doc_user.id,
        medical_reg_no=f"MCI-NTF-{unique}",
        qualification="MBBS, MD",
        room_number="204",
        consultation_fee=500.0,
        avg_consult_minutes=15,
        status="AVAILABLE",
        is_active=True,
    )
    db.add(doctor)
    db.flush()
    db.add(DoctorSpecialty(doctor_id=doctor.id, specialty_id=spec.id, is_primary=True))

    # Full-day schedule on today's weekday so appointment booking slots validate cleanly
    schedule = DoctorSchedule(
        doctor_id=doctor.id,
        clinic_id=clinic.id,
        day_of_week=today.weekday(),
        shift_name="Morning",
        start_time="08:00:00",
        end_time="20:00:00",
        slot_duration_mins=15,
        max_online_slots=30,
        max_walkin_slots=30,
        is_active=True,
    )
    db.add(schedule)

    patient_1 = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        user_id=pat_user_1.id,
        uhid=f"CF-N1-{unique[:4].upper()}",
        full_name="Subham Das",
        gender="MALE",
        age_years=32,
        phone=pat_user_1.phone,
        email=pat_user_1.email,
        address="Bhubaneswar",
        status="ACTIVE",
    )
    patient_2 = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        user_id=pat_user_2.id,
        uhid=f"CF-N2-{unique[:4].upper()}",
        full_name="Ananya Sen",
        gender="FEMALE",
        age_years=27,
        phone=pat_user_2.phone,
        email=pat_user_2.email,
        address="Cuttack",
        status="ACTIVE",
    )
    db.add_all([patient_1, patient_2])
    db.commit()

    yield {
        "db": db,
        "clinic": clinic,
        "receptionist": rec_user,
        "doc_user": doc_user,
        "doctor": doctor,
        "pat_user_1": pat_user_1,
        "pat_user_2": pat_user_2,
        "patient_1": patient_1,
        "patient_2": patient_2,
        "tv_user": tv_user,
        "today": today,
    }
    db.close()


def test_booking_and_cancellation_emit_inapp_and_honest_unavailable_external(notify_ctx):
    """Booking & cancelling emit IN_APP (DELIVERED) + external channels as UNAVAILABLE when unconfigured."""
    db: Session = notify_ctx["db"]
    tomorrow = notify_ctx["today"] + timedelta(days=1)

    # Ensure doc schedule covers tomorrow too for booking test
    db.add(
        DoctorSchedule(
            doctor_id=notify_ctx["doctor"].id,
            clinic_id=notify_ctx["clinic"].id,
            day_of_week=tomorrow.weekday(),
            shift_name="Morning",
            start_time="08:00:00",
            end_time="20:00:00",
            slot_duration_mins=15,
            max_online_slots=30,
            max_walkin_slots=30,
            is_active=True,
        )
    )
    db.commit()

    apt = AppointmentService.book_appointment(
        db=db,
        payload=AppointmentCreate(
            doctor_id=notify_ctx["doctor"].id,
            patient_id=notify_ctx["patient_1"].id,
            appointment_date=tomorrow,
            slot_start_time="10:00",
            slot_end_time="10:15",
            source="ONLINE",
            reason="Routine checkup",
        ),
        clinic_id=notify_ctx["clinic"].id,
        current_user=notify_ctx["pat_user_1"],
    )

    booking_logs = (
        db.query(Notification)
        .filter(
            Notification.clinic_id == notify_ctx["clinic"].id,
            Notification.notification_type == "BOOKING_CONFIRMATION",
            Notification.reference_id == apt.id,
        )
        .all()
    )
    channels = {r.channel: r for r in booking_logs}
    assert channels["IN_APP"].status == "DELIVERED"
    assert channels["SMS"].status == "UNAVAILABLE"
    assert channels["EMAIL"].status == "UNAVAILABLE"
    assert channels["WHATSAPP"].status == "UNAVAILABLE"
    assert "not configured" in (channels["SMS"].delivery_response or "").lower()

    # Cancel appointment
    AppointmentService.cancel_appointment(
        db=db,
        appointment_id=apt.id,
        payload=AppointmentCancel(cancellation_reason="Travel conflict"),
        current_user=notify_ctx["pat_user_1"],
    )
    cancel_logs = (
        db.query(Notification)
        .filter(
            Notification.clinic_id == notify_ctx["clinic"].id,
            Notification.notification_type == "APPOINTMENT_CANCELLATION",
            Notification.reference_id == apt.id,
        )
        .all()
    )
    assert any(r.channel == "IN_APP" and r.status == "DELIVERED" for r in cancel_logs)
    assert any(r.channel == "SMS" and r.status == "UNAVAILABLE" for r in cancel_logs)


def test_queue_changed_token_called_and_zero_phi_follow_up_reminder(notify_ctx):
    """Queue join/pause emit QUEUE_CHANGED; Call next emits TOKEN_CALLED; Follow-up strips PHI."""
    db: Session = notify_ctx["db"]
    clinic_id = notify_ctx["clinic"].id
    doctor = notify_ctx["doctor"]
    patient = notify_ctx["patient_1"]

    tok = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic_id,
        payload=WalkInTokenCreate(
            patient_id=patient.id,
            doctor_id=doctor.id,
            visit_reason="Chest discomfort",
        ),
        current_user=notify_ctx["receptionist"],
    )

    called_tok = QueueService.call_next_patient(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor.id,
        current_user=notify_ctx["doc_user"],
    )
    assert called_tok.id == tok.id

    QueueService.pause_queue(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor.id,
        paused_reason="Emergency ward round",
        current_user=notify_ctx["doc_user"],
    )

    queue_changed_rows = (
        db.query(Notification)
        .filter(Notification.clinic_id == clinic_id, Notification.notification_type == "QUEUE_CHANGED")
        .all()
    )
    assert len(queue_changed_rows) >= 2

    token_called_rows = (
        db.query(Notification)
        .filter(Notification.clinic_id == clinic_id, Notification.notification_type == "TOKEN_CALLED")
        .all()
    )
    assert any(r.channel == "IN_APP" and called_tok.display_token in r.message_body for r in token_called_rows)

    # Start & finalize consultation with sensitive PHI + follow_up_date
    QueueService.start_consultation(
        db=db,
        clinic_id=clinic_id,
        token_id=called_tok.id,
        current_user=notify_ctx["doc_user"],
    )
    follow_date = notify_ctx["today"] + timedelta(days=7)
    ConsultationService.finalize_consultation(
        db=db,
        clinic_id=clinic_id,
        payload=ConsultationFinalize(
            patient_id=patient.id,
            token_id=called_tok.id,
            chief_complaint="Persistent chest tightness and fatigue",
            clinical_notes="Confidential Cardiology assessment note",
            follow_up_date=follow_date,
            diagnoses=[
                DiagnosisCreate(
                    diagnosis_name="Unstable Angina Syndrome",
                    icd10_code="I20.0",
                    is_provisional=False,
                )
            ],
            prescription_items=[
                PrescriptionItemCreate(
                    drug_name="AtorvastatinSecret",
                    form="TABLET",
                    strength="40mg",
                    dose="1 Tablet",
                    frequency="0-0-1",
                    timing="AFTER_MEAL",
                    duration_days=14,
                )
            ],
        ),
        current_user=notify_ctx["doc_user"],
    )

    followup_rows = (
        db.query(Notification)
        .filter(
            Notification.clinic_id == clinic_id,
            Notification.notification_type == "FOLLOW_UP_REMINDER",
            Notification.channel == "IN_APP",
        )
        .all()
    )
    assert len(followup_rows) == 1
    body = followup_rows[0].message_body
    assert follow_date.isoformat() in body
    assert "Unstable Angina" not in body
    assert "AtorvastatinSecret" not in body
    assert "Confidential Cardiology" not in body


def test_configured_external_providers_send_and_rbac_isolates_patient_and_tv(notify_ctx, monkeypatch):
    """When credentials are explicitly supplied via config, providers return SENT; TV_DISPLAY gets 403."""
    db: Session = notify_ctx["db"]
    clinic_id = notify_ctx["clinic"].id

    # Emit alert for patient_2
    created = NotificationService.emit_follow_up_reminder(
        db=db,
        clinic_id=clinic_id,
        patient_id=notify_ctx["patient_2"].id,
        doctor_id=notify_ctx["doctor"].id,
        follow_up_date=notify_ctx["today"] + timedelta(days=5),
    )
    assert any(r.channel == "IN_APP" for r in created)

    # Patient 1 cannot see Patient 2's notifications
    feed_p1 = NotificationService.get_in_app_feed(
        db=db, clinic_id=clinic_id, current_user=notify_ctx["pat_user_1"]
    )
    p2_ids = {r.id for r in created if r.channel == "IN_APP"}
    assert all(n.id not in p2_ids for n in feed_p1.notifications)

    # Patient 1 cannot mark Patient 2's notification as read -> 403 Forbidden
    with pytest.raises(ForbiddenException):
        NotificationService.mark_as_read(
            db=db,
            clinic_id=clinic_id,
            notification_id=next(iter(p2_ids)),
            current_user=notify_ctx["pat_user_1"],
        )

    # Patient 2 marks own notification read & sees unread counter drop to 0
    feed_p2 = NotificationService.get_in_app_feed(
        db=db, clinic_id=clinic_id, current_user=notify_ctx["pat_user_2"]
    )
    assert feed_p2.unread_count >= 1
    NotificationService.mark_all_read(
        db=db, clinic_id=clinic_id, current_user=notify_ctx["pat_user_2"]
    )
    feed_p2_after = NotificationService.get_in_app_feed(
        db=db, clinic_id=clinic_id, current_user=notify_ctx["pat_user_2"]
    )
    assert feed_p2_after.unread_count == 0

    # TV_DISPLAY account receives 403 Forbidden on notification endpoints
    with pytest.raises(ForbiddenException):
        api_get_in_app_notifications(
            response=Response(), limit=20, db=db, current_user=notify_ctx["tv_user"]
        )
    with pytest.raises(ForbiddenException):
        api_get_provider_status(current_user=notify_ctx["tv_user"])
    with pytest.raises(ForbiddenException):
        api_get_delivery_logs(
            response=Response(), channel=None, status_filter=None, limit=20, db=db, current_user=notify_ctx["tv_user"]
        )

    # Configured provider test via monkeypatch (no hardcoded keys in app source)
    monkeypatch.setattr(settings, "SMS_PROVIDER", "msg91_synthetic")
    monkeypatch.setattr(settings, "SMS_API_KEY", "test-runtime-key")
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "smtp_synthetic")
    monkeypatch.setattr(settings, "EMAIL_FROM", "alerts@clinicflow.org")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.org")
    monkeypatch.setattr(settings, "WHATSAPP_PROVIDER", "meta_synthetic")
    monkeypatch.setattr(settings, "WHATSAPP_ACCESS_TOKEN", "test-wa-token")
    monkeypatch.setattr(settings, "WHATSAPP_PHONE_NUMBER_ID", "100200300")

    avail = provider_registry.get_availability_status()
    assert avail["SMS"]["configured"] is True and avail["SMS"]["status"] == "AVAILABLE"
    assert avail["EMAIL"]["configured"] is True and avail["EMAIL"]["status"] == "AVAILABLE"
    assert avail["WHATSAPP"]["configured"] is True and avail["WHATSAPP"]["status"] == "AVAILABLE"

    sent_rows = NotificationService.dispatch_event(
        db=db,
        clinic_id=clinic_id,
        event_type="QUEUE_CHANGED",
        title="Configured Provider Check",
        message_body="Testing configured delivery status tracking.",
        patient_id=notify_ctx["patient_1"].id,
    )
    status_by_channel = {r.channel: r.status for r in sent_rows}
    assert status_by_channel["IN_APP"] == "DELIVERED"
    assert status_by_channel["SMS"] == "SENT"
    assert status_by_channel["EMAIL"] == "SENT"
    assert status_by_channel["WHATSAPP"] == "SENT"
