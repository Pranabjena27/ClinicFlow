"""
ClinicFlow Authoritative Queue Management & Token Generation Engine
Strictly adheres to:
- Rule 10: Atomic SQL transactions.
- Rule 11: PHI masking on public interfaces (TV display / patient tracker).
- Rule 13: Separate doctor-specific queues.
- Rule 14: Zero duplicate active tokens; row-level locking (SELECT ... FOR UPDATE).
- Rule 15: Full audit logging and queue events.
- Rule 18: Asia/Kolkata clinic-local operations.
"""

import asyncio
import threading
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.appointment import Appointment
from app.models.clinic import Clinic, ClinicSetting
from app.models.doctor import Doctor, DoctorLeave, DoctorSchedule
from app.models.patient import Patient
from app.models.queue import QueueEvent, Token, TokenSequence
from app.models.user import User
from app.schemas.queue import (
    DoctorQueueSnapshot,
    PatientLiveQueueItem,
    QueueOrderingPolicy,
    QueuePolicyResponse,
    QueuePolicyUpdate,
    QueueTokenResponse,
    SkippedReturnPolicy,
    TokenStatus,
    TVDisplayDoctorQueue,
    TVDisplaySnapshot,
    TVDisplayTokenItem,
    WalkInTokenCreate,
)
from app.services.audit import log_audit_event
from app.websocket.manager import ws_manager

CLINIC_TIMEZONE = ZoneInfo("Asia/Kolkata")
_sqlite_lock = threading.Lock()


def mask_patient_name(name: str) -> str:
    """Masks patient name for public display, e.g. 'Subhashree Mohapatra' -> 'S*** M***' (Rule 11)."""
    parts = name.strip().split()
    if not parts:
        return "P***"
    masked_parts = []
    for p in parts:
        if len(p) <= 2:
            masked_parts.append(p[0] + "*")
        else:
            masked_parts.append(p[0] + "***")
    return " ".join(masked_parts)


def _safe_broadcast(clinic_id: str, channel: str, message: dict) -> None:
    """Safely dispatches WebSocket broadcasts from both async loops and sync threadpool routes."""
    coro = ws_manager.broadcast_to_clinic(clinic_id=clinic_id, message=message, target_channel=channel)
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(coro)
    except RuntimeError:
        if ws_manager.main_loop and ws_manager.main_loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, ws_manager.main_loop)
        else:
            coro.close()


class QueueService:
    """Authoritative Queue Management and Token Generation Service."""

    @staticmethod
    def _get_today() -> date:
        """Returns clinic-local today's date (Asia/Kolkata)."""
        return datetime.now(timezone.utc).astimezone(CLINIC_TIMEZONE).date()

    @staticmethod
    def _get_now() -> datetime:
        """Returns current UTC timestamp."""
        return datetime.now(timezone.utc)

    @classmethod
    def get_or_create_sequence(
        cls,
        db: Session,
        doctor_id: str,
        clinic_id: str,
        sequence_date: Optional[date] = None,
        for_update: bool = False,
    ) -> TokenSequence:
        """
        Retrieves or creates the authoritative TokenSequence for a doctor on a specific date.
        Uses row-level locking (FOR UPDATE) when for_update=True to eliminate counter race conditions.
        """
        target_date = sequence_date or cls._get_today()

        query = db.query(TokenSequence).filter(
            TokenSequence.doctor_id == doctor_id,
            TokenSequence.sequence_date == target_date,
        )
        if for_update and db.bind and db.bind.dialect.name != "sqlite":
            query = query.with_for_update()

        sequence = query.first()

        if not sequence:
            try:
                sequence = TokenSequence(
                    clinic_id=clinic_id,
                    doctor_id=doctor_id,
                    sequence_date=target_date,
                    current_serving_token=None,
                    last_assigned_token=0,
                    is_active=True,
                    is_paused=False,
                )
                db.add(sequence)
                db.flush()
            except Exception:
                db.rollback()
                sequence = db.query(TokenSequence).filter(
                    TokenSequence.doctor_id == doctor_id,
                    TokenSequence.sequence_date == target_date,
                ).first()

        return sequence

    @classmethod
    def generate_display_token(cls, doctor: Doctor, token_number: int) -> str:
        """
        Formats public human-readable token string, e.g. CRD-001, ORT-002, DR101-003.
        """
        prefix = "TK"
        if hasattr(doctor, "specialties") and doctor.specialties:
            primary = next((s for s in doctor.specialties if getattr(s, "is_primary", False)), doctor.specialties[0])
            if hasattr(primary, "specialty") and primary.specialty and getattr(primary.specialty, "code", None):
                prefix = primary.specialty.code.upper()
            elif hasattr(primary, "code") and primary.code:
                prefix = primary.code.upper()
        if prefix == "TK":
            cabin = getattr(doctor, "room_number", None) or getattr(doctor, "cabin_number", None)
            if cabin:
                prefix = f"DR{cabin}"

        return f"{prefix}-{token_number:03d}"

    @classmethod
    def issue_walkin_token(
        cls,
        db: Session,
        clinic_id: str,
        payload: WalkInTokenCreate,
        current_user: Optional[User] = None,
    ) -> Token:
        """
        Full Walk-in Registration Workflow (Rule 14 & prompt Walk-in rule):
        1. Validates patient and doctor.
        2. Verifies doctor availability (not on leave, not paused).
        3. Creates appointment record (source='WALK_IN', status='CHECKED_IN').
        4. Atomically locks TokenSequence (FOR UPDATE) and increments monotonically.
        5. Issues Token (is_arrived=True, status='WAITING', checked_in_at=NOW()).
        6. Logs QueueEvent and Audit Log.
        7. Broadcasts WebSocket event.
        """
        today = cls._get_today()
        now = cls._get_now()

        # 1. Validate Patient
        patient = db.query(Patient).filter(Patient.id == payload.patient_id, Patient.clinic_id == clinic_id).first()
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient record not found")

        # 2. Validate Doctor
        doctor = db.query(Doctor).filter(Doctor.id == payload.doctor_id, Doctor.clinic_id == clinic_id).first()
        if not doctor or not doctor.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor is currently inactive or not found")

        # Verify doctor is not on approved leave today
        leave = db.query(DoctorLeave).filter(
            DoctorLeave.doctor_id == doctor.id,
            DoctorLeave.start_date <= today,
            DoctorLeave.end_date >= today,
            DoctorLeave.is_approved == True,
        ).first()
        if leave:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Dr. {doctor.name} is on scheduled leave today. Cannot issue walk-in token.",
            )

        # 3. Lock TokenSequence row for update
        is_sqlite = bool(db.bind and db.bind.dialect.name == "sqlite")
        if is_sqlite:
            _sqlite_lock.acquire()
        try:
            sequence = cls.get_or_create_sequence(
                db, doctor_id=doctor.id, clinic_id=clinic_id, sequence_date=today, for_update=True
            )

            if sequence.is_paused:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Dr. {doctor.name}'s queue is currently paused: {sequence.paused_reason or 'Doctor unavailable'}",
                )

            # Check daily token limit if configured
            if doctor.daily_token_limit > 0 and sequence.last_assigned_token >= doctor.daily_token_limit:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Dr. {doctor.name} has reached the daily limit of {doctor.daily_token_limit} tokens for today.",
                )

            # Monotonically increment token counter
            sequence.last_assigned_token += 1
            new_token_number = sequence.last_assigned_token
            display_token = cls.generate_display_token(doctor, new_token_number)

            # 4. Create Appointment record for Walk-in
            # Ensure unique slot_start_time per doctor & date (partial slot unique index).
            # We anchor walk-in slot times to 06:00:00 + new_token_number seconds, which guarantees
            # mathematically unique, collision-free slot keys even under extreme multi-threaded concurrency.
            base_slot_dt = datetime.combine(today, time(6, 0, 0)) + timedelta(seconds=new_token_number)
            current_time_str = base_slot_dt.strftime("%H:%M:%S")
            end_time_str = (base_slot_dt + timedelta(minutes=getattr(doctor, "avg_consult_minutes", 15))).strftime("%H:%M:%S")

            walkin_appointment = Appointment(
                clinic_id=clinic_id,
                doctor_id=doctor.id,
                patient_id=patient.id,
                appointment_date=today,
                slot_start_time=current_time_str,
                slot_end_time=end_time_str,
                source="WALK_IN",
                status="CHECKED_IN",
                reason=payload.visit_reason or "Walk-in consultation",
                checked_in_at=now,
            )
            db.add(walkin_appointment)
            db.flush()

            # 5. Create Token record
            new_token = Token(
                token_sequence_id=sequence.id,
                clinic_id=clinic_id,
                doctor_id=doctor.id,
                patient_id=patient.id,
                appointment_id=walkin_appointment.id,
                token_number=new_token_number,
                display_token=display_token,
                source="WALK_IN" if not payload.is_priority else "EMERGENCY",
                is_arrived=True,
                status=TokenStatus.WAITING.value,
                is_priority=payload.is_priority,
                priority_reason=payload.priority_reason if payload.is_priority else None,
                priority_set_by=current_user.id if (payload.is_priority and current_user) else None,
                checked_in_at=now,
                call_count=0,
                estimated_wait_minutes=sequence.last_assigned_token * getattr(doctor, "avg_consult_minutes", 15),
            )
            db.add(new_token)
            db.flush()

            # 6. Record QueueEvent
            event = QueueEvent(
                clinic_id=clinic_id,
                token_id=new_token.id,
                previous_status=None,
                new_status=TokenStatus.WAITING.value,
                triggered_by_user_id=current_user.id if current_user else None,
                event_reason="Walk-in registration at desk",
                created_at=now,
            )
            db.add(event)

            # 7. Audit log
            log_audit_event(
                db=db,
                user_id=current_user.id if current_user else None,
                user_role=getattr(current_user, "role", "RECEPTIONIST") if current_user else "RECEPTIONIST",
                clinic_id=clinic_id,
                action="TOKEN_GENERATED",
                resource_type="token",
                resource_id=new_token.id,
                details={
                    "token_number": new_token_number,
                    "display_token": display_token,
                    "doctor_id": doctor.id,
                    "patient_id": patient.id,
                    "is_priority": payload.is_priority,
                },
            )

            db.commit()
            db.refresh(new_token)
        finally:
            if is_sqlite:
                _sqlite_lock.release()

        # 8. Broadcast WebSocket event
        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_GENERATED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "doctor_id": doctor.id,
                    "doctor_name": doctor.name,
                    "token_number": new_token.token_number,
                    "display_token": new_token.display_token,
                    "patient_name_masked": mask_patient_name(patient.full_name),
                    "status": new_token.status,
                    "is_priority": new_token.is_priority,
                },
            },
        )

        try:
            from app.services.notification_service import NotificationService

            NotificationService.emit_queue_change(
                db=db,
                clinic_id=clinic_id,
                doctor_id=doctor.id,
                doctor_name=doctor.name,
                summary_text=f"Walk-in token {new_token.display_token} joined Dr. {doctor.name}'s queue.",
                patient_id=patient.id,
                token_id=new_token.id,
            )
        except Exception:
            db.rollback()

        return new_token

    @classmethod
    def call_next_patient(
        cls,
        db: Session,
        clinic_id: str,
        doctor_id: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """
        Advances the doctor's queue:
        - Verifies queue is not paused.
        - Verifies cabin is not currently occupied in consultation.
        - If previously CALLED patient was not marked, auto-skips them.
        - Fetches next eligible patient in WAITING status based on clinic ordering policy.
        - Transitions token to CALLED, increments call_count, updates sequence current_serving_token.
        - Emits trilingual speech announcement broadcast.
        """
        today = cls._get_today()
        now = cls._get_now()

        # Lock sequence row
        sequence = cls.get_or_create_sequence(db, doctor_id=doctor_id, clinic_id=clinic_id, sequence_date=today, for_update=True)
        if sequence.is_paused:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Queue is paused: {sequence.paused_reason or 'Doctor unavailable'}",
            )

        # Check doctor
        doctor = db.query(Doctor).filter(Doctor.id == doctor_id, Doctor.clinic_id == clinic_id).first()
        if not doctor:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

        # Check if another patient is currently IN_CONSULTATION
        active_consult = db.query(Token).filter(
            Token.token_sequence_id == sequence.id,
            Token.status == TokenStatus.IN_CONSULTATION.value,
        ).first()
        if active_consult:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Doctor cabin is currently in consultation with a patient. Please complete or hold the active patient first.",
            )

        # If a token is already CALLED, skip it before calling the next one
        curr_called = db.query(Token).filter(
            Token.token_sequence_id == sequence.id,
            Token.status == TokenStatus.CALLED.value,
        ).all()
        for c in curr_called:
            c.status = TokenStatus.SKIPPED.value
            c.skipped_at = now
            c.skip_reason = "Doctor advanced to next patient"
            db.add(QueueEvent(
                clinic_id=clinic_id,
                token_id=c.id,
                previous_status=TokenStatus.CALLED.value,
                new_status=TokenStatus.SKIPPED.value,
                triggered_by_user_id=current_user.id if current_user else None,
                event_reason="Auto-skipped on calling next patient",
                created_at=now,
            ))

        # Get ordering policy
        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        policy = setting.default_queue_ordering_policy if setting else QueueOrderingPolicy.APPOINTMENT_TIME_FIRST.value

        # Fetch WAITING tokens with policy ordering
        waiting_tokens = db.query(Token).filter(
            Token.token_sequence_id == sequence.id,
            Token.status == TokenStatus.WAITING.value,
            Token.is_arrived == True,
        ).all()

        if not waiting_tokens:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No waiting patients in queue for Dr. {doctor.name}.",
            )

        # Sort waiting according to policy
        sorted_waiting = cls._sort_waiting_tokens(waiting_tokens, policy)
        next_token = sorted_waiting[0]

        # Transition next_token to CALLED
        next_token.status = TokenStatus.CALLED.value
        next_token.call_count += 1
        next_token.called_at = now
        sequence.current_serving_token = next_token.token_number

        # Update doctor status to AVAILABLE
        doctor.status = "AVAILABLE"

        # Record QueueEvent
        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=next_token.id,
            previous_status=TokenStatus.WAITING.value,
            new_status=TokenStatus.CALLED.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason="Doctor called next patient",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="TOKEN_CALLED",
            resource_type="token",
            resource_id=next_token.id,
            details={
                "token_number": next_token.token_number,
                "display_token": next_token.display_token,
                "doctor_id": doctor.id,
                "call_count": next_token.call_count,
            },
        )

        db.commit()
        db.refresh(next_token)

        # Trilingual audio speech announcement strings (Rule 17)
        cabin = doctor.cabin_number or "101"
        announcements = {
            "en": f"Token number {next_token.display_token}, please proceed to Cabin {cabin}, Dr. {doctor.name}",
            "hi": f"टोकन संख्या {next_token.display_token}, कृपया केबिन {cabin}, डॉक्टर {doctor.name} के पास जाएं",
            "or": f"ଟୋକନ ନମ୍ବର {next_token.display_token}, ଦୟାକରି କ୍ୟାବିନ {cabin}, ଡାକ୍ତର {doctor.name}ଙ୍କ ପାଖକୁ ଯାଆନ୍ତୁ",
        }

        # Broadcast WebSocket event
        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_CALLED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": next_token.id,
                    "token_number": next_token.token_number,
                    "display_token": next_token.display_token,
                    "doctor_id": doctor.id,
                    "doctor_name": doctor.name,
                    "room_number": cabin,
                    "patient_name_masked": mask_patient_name(next_token.patient.full_name),
                    "call_count": next_token.call_count,
                    "announcements": announcements,
                    "chime": True,
                },
            },
        )

        try:
            from app.services.notification_service import NotificationService

            NotificationService.emit_token_called(
                db=db,
                clinic_id=clinic_id,
                token_id=next_token.id,
                patient_id=next_token.patient_id,
                display_token=next_token.display_token,
                doctor_name=doctor.name,
                cabin=cabin,
            )
        except Exception:
            db.rollback()

        return next_token

    @classmethod
    def recall_patient(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """Re-calls a patient currently in CALLED status; increments call_count and broadcasts chime."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status != TokenStatus.CALLED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot recall token with status '{token.status}'. Token must be in 'CALLED' status.",
            )

        token.call_count += 1
        token.called_at = now

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=TokenStatus.CALLED.value,
            new_status=TokenStatus.CALLED.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason=f"Recall #{token.call_count}",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="TOKEN_RECALLED",
            resource_type="token",
            resource_id=token.id,
            details={"call_count": token.call_count},
        )

        db.commit()
        db.refresh(token)

        cabin = token.doctor.cabin_number or "101"
        announcements = {
            "en": f"Reminder: Token number {token.display_token}, please proceed to Cabin {cabin}, Dr. {token.doctor.name}",
            "hi": f"स्मरण: टोकन संख्या {token.display_token}, कृपया केबिन {cabin}, डॉक्टर {token.doctor.name} के पास जाएं",
            "or": f"ମନେପକାଇବା: ଟୋକନ ନମ୍ବର {token.display_token}, ଦୟାକରି କ୍ୟାବିନ {cabin}, ଡାକ୍ତର {token.doctor.name}ଙ୍କ ପାଖକୁ ଯାଆନ୍ତୁ",
        }

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_RECALLED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "doctor_id": token.doctor_id,
                    "doctor_name": token.doctor.name,
                    "room_number": cabin,
                    "patient_name_masked": mask_patient_name(token.patient.full_name),
                    "call_count": token.call_count,
                    "announcements": announcements,
                    "chime": True,
                },
            },
        )

        return token

    @classmethod
    def start_consultation(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """Transitions token from CALLED to IN_CONSULTATION."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status not in (TokenStatus.CALLED.value, TokenStatus.WAITING.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot start consultation for token with status '{token.status}'.",
            )

        prev_status = token.status
        token.status = TokenStatus.IN_CONSULTATION.value
        token.consultation_start_at = now
        token.doctor.status = "IN_CONSULTATION"

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=prev_status,
            new_status=TokenStatus.IN_CONSULTATION.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason="Patient entered cabin for consultation",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="CONSULTATION_STARTED",
            resource_type="token",
            resource_id=token.id,
            details={"doctor_id": token.doctor_id, "token_number": token.token_number},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_STATUS_CHANGED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "old_status": prev_status,
                    "new_status": token.status,
                },
            },
        )

        return token

    @classmethod
    def skip_patient(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        reason: Optional[str] = None,
        current_user: Optional[User] = None,
    ) -> Token:
        """Transitions token to SKIPPED when patient does not respond."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status not in (TokenStatus.CALLED.value, TokenStatus.WAITING.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot skip token with status '{token.status}'.",
            )

        prev_status = token.status
        token.status = TokenStatus.SKIPPED.value
        token.skipped_at = now
        token.skip_reason = reason or "Patient absent when called"

        if token.sequence and token.sequence.current_serving_token == token.token_number:
            token.sequence.current_serving_token = None

        token.doctor.status = "AVAILABLE"

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=prev_status,
            new_status=TokenStatus.SKIPPED.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason=token.skip_reason,
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="TOKEN_SKIPPED",
            resource_type="token",
            resource_id=token.id,
            details={"skip_reason": token.skip_reason},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_SKIPPED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "status": token.status,
                },
            },
        )

        return token

    @classmethod
    def return_skipped_patient(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        policy_override: Optional[str] = None,
        current_user: Optional[User] = None,
    ) -> Token:
        """Returns a SKIPPED patient to WAITING based on clinic return policy."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status != TokenStatus.SKIPPED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot return token with status '{token.status}'. Token must be 'SKIPPED'.",
            )

        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        policy = policy_override or (setting.skipped_patient_return_policy if setting else SkippedReturnPolicy.NEXT_IN_LINE.value)

        token.status = TokenStatus.WAITING.value
        token.returned_at = now

        if policy == SkippedReturnPolicy.NEXT_IN_LINE.value:
            token.is_priority = True
            token.priority_reason = "Returned skipped patient (Next In Line policy)"
        elif policy == SkippedReturnPolicy.END_OF_QUEUE.value:
            token.checked_in_at = now
            token.is_priority = False

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=TokenStatus.SKIPPED.value,
            new_status=TokenStatus.WAITING.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason=f"Returned to queue via policy: {policy}",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "RECEPTIONIST") if current_user else "RECEPTIONIST",
            clinic_id=clinic_id,
            action="TOKEN_RETURNED",
            resource_type="token",
            resource_id=token.id,
            details={"policy_applied": policy},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_RETURNED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "status": token.status,
                    "is_priority": token.is_priority,
                },
            },
        )

        return token

    @classmethod
    def hold_patient(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        hold_reason: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """Puts an IN_CONSULTATION patient on hold for diagnostic investigations."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status != TokenStatus.IN_CONSULTATION.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot put on hold token with status '{token.status}'. Token must be 'IN_CONSULTATION'.",
            )

        token.status = TokenStatus.ON_HOLD.value
        token.priority_reason = f"On Hold: {hold_reason}"

        if token.sequence and token.sequence.current_serving_token == token.token_number:
            token.sequence.current_serving_token = None

        token.doctor.status = "AVAILABLE"

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=TokenStatus.IN_CONSULTATION.value,
            new_status=TokenStatus.ON_HOLD.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason=hold_reason,
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="TOKEN_PUT_ON_HOLD",
            resource_type="token",
            resource_id=token.id,
            details={"hold_reason": hold_reason},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_ON_HOLD",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "status": token.status,
                },
            },
        )

        return token

    @classmethod
    def complete_consultation(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """Completes consultation session and frees cabin."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status not in (TokenStatus.IN_CONSULTATION.value, TokenStatus.CALLED.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot complete token with status '{token.status}'.",
            )

        prev_status = token.status
        token.status = TokenStatus.COMPLETED.value
        token.consultation_end_at = now

        if token.sequence and token.sequence.current_serving_token == token.token_number:
            token.sequence.current_serving_token = None

        token.doctor.status = "AVAILABLE"

        if token.appointment:
            token.appointment.status = "COMPLETED"

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=prev_status,
            new_status=TokenStatus.COMPLETED.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason="Consultation concluded successfully",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="CONSULTATION_COMPLETED",
            resource_type="token",
            resource_id=token.id,
            details={"token_number": token.token_number},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_COMPLETED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "status": token.status,
                },
            },
        )

        return token

    @classmethod
    def mark_no_show(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """Marks patient as NO_SHOW."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        prev_status = token.status
        token.status = TokenStatus.NO_SHOW.value

        if token.sequence and token.sequence.current_serving_token == token.token_number:
            token.sequence.current_serving_token = None

        if token.doctor.status == "IN_CONSULTATION":
            token.doctor.status = "AVAILABLE"

        if token.appointment:
            token.appointment.status = "NO_SHOW"

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=prev_status,
            new_status=TokenStatus.NO_SHOW.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason="Patient marked no-show",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "RECEPTIONIST") if current_user else "RECEPTIONIST",
            clinic_id=clinic_id,
            action="TOKEN_NO_SHOW",
            resource_type="token",
            resource_id=token.id,
            details={"previous_status": prev_status},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_NO_SHOW",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "status": token.status,
                },
            },
        )

        return token

    @classmethod
    def cancel_token(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        cancellation_reason: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """
        Cancels a token. Never reuses token numbers; sequence counter remains intact (Rule 14).
        """
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        if token.status in (TokenStatus.COMPLETED.value, TokenStatus.CANCELLED.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel token with status '{token.status}'.",
            )

        prev_status = token.status
        token.status = TokenStatus.CANCELLED.value

        if token.sequence and token.sequence.current_serving_token == token.token_number:
            token.sequence.current_serving_token = None

        if token.appointment:
            token.appointment.status = "CANCELLED"
            token.appointment.cancellation_reason = cancellation_reason

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=prev_status,
            new_status=TokenStatus.CANCELLED.value,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason=cancellation_reason,
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "RECEPTIONIST") if current_user else "RECEPTIONIST",
            clinic_id=clinic_id,
            action="TOKEN_CANCELLED",
            resource_type="token",
            resource_id=token.id,
            details={"cancellation_reason": cancellation_reason, "token_number": token.token_number},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_CANCELLED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "status": token.status,
                },
            },
        )

        return token

    @classmethod
    def set_token_priority(
        cls,
        db: Session,
        clinic_id: str,
        token_id: str,
        is_priority: bool,
        priority_reason: str,
        current_user: Optional[User] = None,
    ) -> Token:
        """Bumps emergency or senior citizen priority with mandatory audit reason."""
        now = cls._get_now()
        token = db.query(Token).filter(Token.id == token_id, Token.clinic_id == clinic_id).first()
        if not token:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

        token.is_priority = is_priority
        token.priority_reason = priority_reason
        token.priority_set_by = current_user.id if current_user else None

        db.add(QueueEvent(
            clinic_id=clinic_id,
            token_id=token.id,
            previous_status=token.status,
            new_status=token.status,
            triggered_by_user_id=current_user.id if current_user else None,
            event_reason=f"Priority updated: is_priority={is_priority}, reason={priority_reason}",
            created_at=now,
        ))

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "STAFF") if current_user else "STAFF",
            clinic_id=clinic_id,
            action="TOKEN_PRIORITY_CHANGED",
            resource_type="token",
            resource_id=token.id,
            details={"is_priority": is_priority, "priority_reason": priority_reason},
        )

        db.commit()
        db.refresh(token)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "TOKEN_PRIORITY_CHANGED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {
                    "token_id": token.id,
                    "doctor_id": token.doctor_id,
                    "token_number": token.token_number,
                    "display_token": token.display_token,
                    "is_priority": token.is_priority,
                },
            },
        )

        return token

    @classmethod
    def pause_queue(
        cls,
        db: Session,
        clinic_id: str,
        doctor_id: str,
        paused_reason: str,
        current_user: Optional[User] = None,
    ) -> TokenSequence:
        """Pauses doctor's active daily queue."""
        today = cls._get_today()
        now = cls._get_now()

        sequence = cls.get_or_create_sequence(db, doctor_id=doctor_id, clinic_id=clinic_id, sequence_date=today, for_update=True)
        sequence.is_paused = True
        sequence.paused_reason = paused_reason
        sequence.paused_at = now

        doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if doctor:
            doctor.status = "ON_BREAK"

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="QUEUE_PAUSED",
            resource_type="queue",
            resource_id=sequence.id,
            details={"doctor_id": doctor_id, "paused_reason": paused_reason},
        )

        db.commit()
        db.refresh(sequence)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "QUEUE_PAUSED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {"doctor_id": doctor_id, "paused_reason": paused_reason},
            },
        )

        try:
            from app.services.notification_service import NotificationService

            NotificationService.emit_queue_change(
                db=db,
                clinic_id=clinic_id,
                doctor_id=doctor_id,
                doctor_name=doctor.name if doctor else "Doctor",
                summary_text=f"Queue temporarily paused ({paused_reason}).",
            )
        except Exception:
            db.rollback()

        return sequence

    @classmethod
    def resume_queue(
        cls,
        db: Session,
        clinic_id: str,
        doctor_id: str,
        current_user: Optional[User] = None,
    ) -> TokenSequence:
        """Resumes doctor's paused daily queue."""
        today = cls._get_today()
        now = cls._get_now()

        sequence = cls.get_or_create_sequence(db, doctor_id=doctor_id, clinic_id=clinic_id, sequence_date=today, for_update=True)
        sequence.is_paused = False
        sequence.paused_reason = None
        sequence.paused_at = None

        doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if doctor:
            doctor.status = "AVAILABLE"

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "DOCTOR") if current_user else "DOCTOR",
            clinic_id=clinic_id,
            action="QUEUE_RESUMED",
            resource_type="queue",
            resource_id=sequence.id,
            details={"doctor_id": doctor_id},
        )

        db.commit()
        db.refresh(sequence)

        _safe_broadcast(
            clinic_id=clinic_id,
            channel="tv",
            message={
                "event": "QUEUE_RESUMED",
                "clinic_id": clinic_id,
                "timestamp": now.isoformat(),
                "data": {"doctor_id": doctor_id},
            },
        )

        return sequence

    @classmethod
    def get_doctor_queue_snapshot(
        cls,
        db: Session,
        clinic_id: str,
        doctor_id: str,
        target_date: Optional[date] = None,
    ) -> DoctorQueueSnapshot:
        """
        Retrieves the complete authoritative queue view for a specific doctor cabin desk.
        """
        queue_date = target_date or cls._get_today()

        doctor = db.query(Doctor).filter(Doctor.id == doctor_id, Doctor.clinic_id == clinic_id).first()
        if not doctor:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

        sequence = (
            db.query(TokenSequence)
            .filter(
                TokenSequence.doctor_id == doctor_id,
                TokenSequence.sequence_date == queue_date,
            )
            .first()
        )

        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        policy = setting.default_queue_ordering_policy if setting else QueueOrderingPolicy.APPOINTMENT_TIME_FIRST.value

        if not sequence:
            return DoctorQueueSnapshot(
                doctor_id=doctor.id,
                doctor_name=doctor.name,
                cabin_number=doctor.cabin_number or "101",
                sequence_date=queue_date.isoformat(),
                is_paused=False,
                paused_reason=None,
                ordering_policy=policy,
                current_serving=None,
                waiting_queue=[],
                on_hold_queue=[],
                skipped_queue=[],
                completed_count=0,
                total_assigned_tokens=0,
            )

        all_tokens = (
            db.query(Token)
            .filter(Token.token_sequence_id == sequence.id)
            .order_by(Token.token_number.asc())
            .all()
        )

        current_serving = None
        waiting_tokens = []
        on_hold_tokens = []
        skipped_tokens = []
        completed_count = 0

        for t in all_tokens:
            if t.status in (TokenStatus.CALLED.value, TokenStatus.IN_CONSULTATION.value):
                if current_serving is None or t.status == TokenStatus.IN_CONSULTATION.value:
                    current_serving = cls._to_token_response(t)
            elif t.status == TokenStatus.WAITING.value and t.is_arrived:
                waiting_tokens.append(t)
            elif t.status == TokenStatus.ON_HOLD.value:
                on_hold_tokens.append(cls._to_token_response(t))
            elif t.status == TokenStatus.SKIPPED.value:
                skipped_tokens.append(cls._to_token_response(t))
            elif t.status == TokenStatus.COMPLETED.value:
                completed_count += 1

        sorted_waiting = cls._sort_waiting_tokens(waiting_tokens, policy)

        return DoctorQueueSnapshot(
            doctor_id=doctor.id,
            doctor_name=doctor.name,
            cabin_number=doctor.cabin_number or "101",
            sequence_date=queue_date.isoformat(),
            is_paused=sequence.is_paused,
            paused_reason=sequence.paused_reason,
            ordering_policy=policy,
            current_serving=current_serving,
            waiting_queue=[cls._to_token_response(t) for t in sorted_waiting],
            on_hold_queue=on_hold_tokens,
            skipped_queue=skipped_tokens,
            completed_count=completed_count,
            total_assigned_tokens=sequence.last_assigned_token,
        )

    @classmethod
    def get_tv_display_snapshot(
        cls,
        db: Session,
        clinic_id: str,
        target_date: Optional[date] = None,
        screen_code: Optional[str] = None,
    ) -> TVDisplaySnapshot:
        """
        Authoritative TV display snapshot with strict PHI masking (Rule 11).
        Supports Owner-configured per-screen doctor filtering, layout modes,
        and clinic announcements. Never exposes phone numbers, addresses,
        diagnoses, medical histories, or prescriptions.
        """
        import json
        from app.models.tv_display import TVDisplay

        queue_date = target_date or cls._get_today()
        now = cls._get_now()

        clinic = db.query(Clinic).filter(Clinic.id == clinic_id).first()
        clinic_name = clinic.name if clinic else "ClinicFlow Medical Center"

        # Load screen configuration if specified (or default active screen)
        tv_config: Optional[TVDisplay] = None
        if screen_code:
            tv_config = (
                db.query(TVDisplay)
                .filter(
                    TVDisplay.clinic_id == clinic_id,
                    TVDisplay.screen_code == screen_code.strip().upper(),
                    TVDisplay.is_active == True,
                )
                .first()
            )
        else:
            tv_config = (
                db.query(TVDisplay)
                .filter(TVDisplay.clinic_id == clinic_id, TVDisplay.is_active == True)
                .order_by(TVDisplay.created_at.asc())
                .first()
            )

        visible_doc_ids: List[str] = []
        if tv_config and tv_config.visible_doctor_ids_json:
            try:
                parsed = json.loads(tv_config.visible_doctor_ids_json)
                if isinstance(parsed, list):
                    visible_doc_ids = [str(x) for x in parsed if x]
            except Exception:
                visible_doc_ids = []

        show_masked_names = tv_config.show_masked_patient_name if tv_config else True
        layout_mode = tv_config.layout_mode if tv_config else "MULTI_COLUMN"
        announcement_text = tv_config.announcement_text if tv_config else None
        announcement_enabled = tv_config.announcement_enabled if tv_config else False

        doc_query = db.query(Doctor).filter(Doctor.clinic_id == clinic_id, Doctor.is_active == True)
        if visible_doc_ids:
            doc_query = doc_query.filter(Doctor.id.in_(visible_doc_ids))
        doctors = doc_query.order_by(Doctor.room_number.asc()).all()

        # Preserve configured doctor ordering when visible_doc_ids is specified
        if visible_doc_ids:
            order_map = {doc_id: idx for idx, doc_id in enumerate(visible_doc_ids)}
            doctors.sort(key=lambda doc: order_map.get(doc.id, 9999))

        doctor_queues: List[TVDisplayDoctorQueue] = []

        for d in doctors:
            seq = (
                db.query(TokenSequence)
                .filter(
                    TokenSequence.doctor_id == d.id,
                    TokenSequence.clinic_id == clinic_id,
                    TokenSequence.sequence_date == queue_date,
                )
                .first()
            )

            tokens = (
                (
                    db.query(Token)
                    .filter(Token.token_sequence_id == seq.id)
                    .order_by(Token.token_number.asc())
                    .all()
                )
                if seq
                else []
            )

            current_serving_item: Optional[TVDisplayTokenItem] = None
            waiting_items: List[Token] = []
            skipped_items: List[TVDisplayTokenItem] = []

            for t in tokens:
                masked_val = mask_patient_name(t.patient.full_name) if show_masked_names else None
                if t.status in (TokenStatus.CALLED.value, TokenStatus.IN_CONSULTATION.value):
                    if current_serving_item is None or t.status == TokenStatus.IN_CONSULTATION.value:
                        current_serving_item = TVDisplayTokenItem(
                            token_number=t.token_number,
                            display_token=t.display_token,
                            patient_name_masked=masked_val,
                            status=t.status,
                            is_priority=t.is_priority,
                            call_count=t.call_count,
                        )
                elif t.status == TokenStatus.WAITING.value and t.is_arrived:
                    waiting_items.append(t)
                elif t.status == TokenStatus.SKIPPED.value:
                    skipped_items.append(TVDisplayTokenItem(
                        token_number=t.token_number,
                        display_token=t.display_token,
                        patient_name_masked=masked_val,
                        status=t.status,
                        is_priority=t.is_priority,
                        call_count=t.call_count,
                    ))

            sorted_waiting = cls._sort_waiting_tokens(waiting_items, QueueOrderingPolicy.APPOINTMENT_TIME_FIRST.value)
            next_display_items = [
                TVDisplayTokenItem(
                    token_number=w.token_number,
                    display_token=w.display_token,
                    patient_name_masked=mask_patient_name(w.patient.full_name) if show_masked_names else None,
                    status=w.status,
                    is_priority=w.is_priority,
                    call_count=w.call_count,
                )
                for w in sorted_waiting[:3]
            ]

            spec_name = "General Medicine"
            if d.specialties:
                primary_spec = next((s for s in d.specialties if getattr(s, "is_primary", False)), d.specialties[0])
                if hasattr(primary_spec, "specialty") and primary_spec.specialty:
                    spec_name = primary_spec.specialty.name
                elif hasattr(primary_spec, "name"):
                    spec_name = primary_spec.name

            doctor_queues.append(
                TVDisplayDoctorQueue(
                    doctor_id=d.id,
                    doctor_name=d.name,
                    specialty=spec_name,
                    room_number=d.cabin_number or "101",
                    status=d.status,
                    is_paused=seq.is_paused if seq else False,
                    paused_reason=seq.paused_reason if seq else None,
                    current_serving=current_serving_item,
                    waiting_count=len(waiting_items),
                    next_tokens=next_display_items,
                    skipped_tokens=skipped_items[:3],
                )
            )

        return TVDisplaySnapshot(
            clinic_id=clinic_id,
            clinic_name=clinic_name,
            sequence_date=queue_date.isoformat(),
            timestamp=now,
            screen_code=tv_config.screen_code if tv_config else None,
            display_name=tv_config.display_name if tv_config else None,
            layout_mode=layout_mode,
            announcement_text=announcement_text,
            announcement_enabled=announcement_enabled,
            show_masked_patient_name=show_masked_names,
            queues=doctor_queues,
        )

    @classmethod
    def get_queue_policy(cls, db: Session, clinic_id: str) -> QueuePolicyResponse:
        """Retrieves clinic queue ordering and return policies."""
        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()

        return QueuePolicyResponse(
            clinic_id=clinic_id,
            default_queue_ordering_policy=setting.default_queue_ordering_policy if setting else QueueOrderingPolicy.APPOINTMENT_TIME_FIRST.value,
            skipped_patient_return_policy=getattr(setting, "skipped_patient_return_policy", SkippedReturnPolicy.NEXT_IN_LINE.value),
            available_ordering_policies=[p.value for p in QueueOrderingPolicy],
            available_return_policies=[r.value for r in SkippedReturnPolicy],
        )

    @classmethod
    def update_queue_policy(
        cls,
        db: Session,
        clinic_id: str,
        payload: QueuePolicyUpdate,
        current_user: Optional[User] = None,
    ) -> QueuePolicyResponse:
        """Updates clinic queue ordering and return policies."""
        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        if not setting:
            setting = ClinicSetting(clinic_id=clinic_id)
            db.add(setting)

        if payload.default_queue_ordering_policy:
            setting.default_queue_ordering_policy = payload.default_queue_ordering_policy.value
        if payload.skipped_patient_return_policy:
            setting.skipped_patient_return_policy = payload.skipped_patient_return_policy.value

        log_audit_event(
            db=db,
            user_id=current_user.id if current_user else None,
            user_role=getattr(current_user, "role", "OWNER") if current_user else "OWNER",
            clinic_id=clinic_id,
            action="QUEUE_POLICY_UPDATED",
            resource_type="clinic_settings",
            resource_id=setting.id,
            details={
                "ordering_policy": setting.default_queue_ordering_policy,
                "return_policy": setting.skipped_patient_return_policy,
            },
        )

        db.commit()
        db.refresh(setting)

        return cls.get_queue_policy(db, clinic_id)

    @staticmethod
    def _sort_waiting_tokens(tokens: List[Token], policy: str) -> List[Token]:
        """In-memory sort for waiting tokens according to policy."""
        if policy == QueueOrderingPolicy.CHECKED_IN_FIFO.value:
            return sorted(
                tokens,
                key=lambda t: (not t.is_priority, t.checked_in_at or datetime.max.replace(tzinfo=timezone.utc), t.token_number),
            )
        elif policy == QueueOrderingPolicy.TOKEN_NUMBER_SEQUENCE.value:
            return sorted(
                tokens,
                key=lambda t: (not t.is_priority, t.token_number),
            )
        else:
            # APPOINTMENT_TIME_FIRST
            return sorted(
                tokens,
                key=lambda t: (
                    not t.is_priority,
                    t.appointment.slot_start_time if (t.appointment and t.appointment.slot_start_time) else "99:99",
                    t.checked_in_at or datetime.max.replace(tzinfo=timezone.utc),
                    t.token_number,
                ),
            )

    @staticmethod
    def _to_token_response(t: Token) -> QueueTokenResponse:
        """Converts SQLAlchemy Token entity to typed QueueTokenResponse schema."""
        doctor_specialty = None
        if hasattr(t.doctor, "specialties") and t.doctor.specialties:
            primary = next((s for s in t.doctor.specialties if getattr(s, "is_primary", False)), t.doctor.specialties[0])
            if hasattr(primary, "specialty") and primary.specialty and getattr(primary.specialty, "name", None):
                doctor_specialty = primary.specialty.name
            elif hasattr(primary, "name") and primary.name:
                doctor_specialty = primary.name

        slot_time = None
        if t.appointment and hasattr(t.appointment, "slot_start_time"):
            slot_time = f"{t.appointment.slot_start_time[:5]} - {t.appointment.slot_end_time[:5]}"

        return QueueTokenResponse(
            id=t.id,
            token_sequence_id=t.token_sequence_id,
            clinic_id=t.clinic_id,
            doctor_id=t.doctor_id,
            doctor_name=t.doctor.name,
            doctor_specialty=doctor_specialty,
            room_number=t.doctor.cabin_number or "101",
            patient_id=t.patient_id,
            patient_name=t.patient.full_name,
            patient_uhid=t.patient.uhid,
            patient_phone=t.patient.phone,
            appointment_id=t.appointment_id,
            scheduled_slot_time=slot_time,
            token_number=t.token_number,
            display_token=t.display_token,
            source=t.source,
            is_arrived=t.is_arrived,
            status=t.status,
            is_priority=t.is_priority,
            priority_reason=t.priority_reason,
            call_count=t.call_count,
            checked_in_at=t.checked_in_at,
            called_at=t.called_at,
            consultation_start_at=t.consultation_start_at,
            consultation_end_at=t.consultation_end_at,
            skipped_at=t.skipped_at,
            skip_reason=t.skip_reason,
            returned_at=t.returned_at,
            estimated_wait_minutes=t.estimated_wait_minutes,
            created_at=t.created_at,
        )

    @classmethod
    def get_patient_live_queue_status(
        cls, db: Session, clinic_id: str, current_user: User
    ) -> List[PatientLiveQueueItem]:
        """
        Privacy-safe live queue tracker scoped strictly to the authenticated patient's
        own tokens/appointments for today (Rule 11). Never exposes other patients' PII/PHI.
        """
        today = cls._get_today()
        patient = (
            db.query(Patient)
            .filter(
                Patient.clinic_id == clinic_id,
                or_(Patient.user_id == current_user.id, Patient.phone == current_user.phone),
            )
            .first()
        )
        if not patient:
            return []

        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        policy = (
            setting.default_queue_ordering_policy
            if setting and setting.default_queue_ordering_policy
            else QueueOrderingPolicy.APPOINTMENT_TIME_FIRST.value
        )

        own_tokens = (
            db.query(Token)
            .join(TokenSequence, Token.token_sequence_id == TokenSequence.id)
            .filter(
                Token.clinic_id == clinic_id,
                Token.patient_id == patient.id,
                TokenSequence.sequence_date == today,
                Token.status.notin_(["CANCELLED"]),
            )
            .order_by(Token.created_at.desc())
            .all()
        )

        items: List[PatientLiveQueueItem] = []
        for tok in own_tokens:
            doc = tok.doctor
            seq = tok.sequence
            doctor_specialty: Optional[str] = None
            if doc and hasattr(doc, "specialties") and doc.specialties:
                primary = next((s for s in doc.specialties if getattr(s, "is_primary", False)), doc.specialties[0])
                if hasattr(primary, "specialty") and primary.specialty:
                    doctor_specialty = primary.specialty.name

            doc_tokens = (
                db.query(Token)
                .filter(Token.token_sequence_id == tok.token_sequence_id)
                .all()
            )
            serving = next((t for t in doc_tokens if t.status == "IN_CONSULTATION"), None) or next(
                (t for t in doc_tokens if t.status == "CALLED"), None
            )
            waiting_sorted = cls._sort_waiting_tokens(
                [t for t in doc_tokens if t.status == "WAITING"], policy
            )

            patients_ahead = 0
            if tok.status == "WAITING":
                for idx, wt in enumerate(waiting_sorted):
                    if wt.id == tok.id:
                        patients_ahead = idx
                        break
                else:
                    patients_ahead = len(waiting_sorted)
            elif tok.status == "RESERVED":
                patients_ahead = len(waiting_sorted)

            avg_mins = getattr(doc, "avg_consult_minutes", 15) if doc else 15
            est_wait = 0 if tok.status in ("CALLED", "IN_CONSULTATION", "COMPLETED", "NO_SHOW") else patients_ahead * avg_mins

            slot_str: Optional[str] = None
            apt_status: Optional[str] = None
            if tok.appointment:
                apt_status = tok.appointment.status
                slot_str = f"{tok.appointment.slot_start_time[:5]} - {tok.appointment.slot_end_time[:5]}"

            items.append(
                PatientLiveQueueItem(
                    token_id=tok.id,
                    appointment_id=tok.appointment_id,
                    doctor_id=tok.doctor_id,
                    doctor_name=doc.name if doc else "Doctor",
                    doctor_specialty=doctor_specialty,
                    cabin_number=doc.room_number if doc else "101",
                    display_token=tok.display_token,
                    token_number=tok.token_number,
                    token_status=tok.status,
                    appointment_status=apt_status,
                    scheduled_slot_time=slot_str,
                    is_priority=tok.is_priority,
                    is_arrived=tok.is_arrived,
                    current_serving_token=serving.display_token if serving else None,
                    patients_ahead=patients_ahead,
                    estimated_wait_minutes=est_wait,
                    is_queue_paused=seq.is_paused if seq else False,
                    paused_reason=seq.paused_reason if seq else None,
                    sequence_date=today,
                )
            )

        return items
