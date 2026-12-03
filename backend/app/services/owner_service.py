"""
Owner Service Module
Handles Operational Analytics (Daily, Weekly, Monthly Reports + CSV/JSON Exports),
Clinic Profile & Timings, Clinic Operational Settings, and Receptionist/Staff Accounts.

Zero hardcoded stats: Every count and timing average is calculated from persisted SQL records.
Strict privacy: Never returns clinical notes, diagnoses, prescriptions, or patient identities.
"""

import calendar
import csv
import io
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.security import hash_password
from app.models.appointment import Appointment
from app.models.auth import Role, User, UserRole
from app.models.clinic import Clinic, ClinicSetting
from app.models.doctor import Doctor
from app.models.queue import Token, TokenSequence
from app.schemas.owner import (
    ClinicProfileResponse,
    ClinicProfileUpdate,
    ClinicSettingsResponse,
    ClinicSettingsUpdate,
    DailyReportTrendRow,
    DoctorReportRow,
    OwnerFullSettingsResponse,
    OwnerOperationalReportResponse,
    ReportPeriod,
    ReportStatusCounts,
    StaffAccountCreate,
    StaffAccountResponse,
    StaffAccountUpdate,
)
from app.services.audit import log_audit_event

CLINIC_TZ = ZoneInfo("Asia/Kolkata")


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _doctor_specialty_label(doc: Doctor) -> str:
    if doc.specialties:
        primary = next((s for s in doc.specialties if getattr(s, "is_primary", False)), doc.specialties[0])
        if hasattr(primary, "specialty") and primary.specialty:
            return primary.specialty.name
    return "General Medicine"


def _resolve_period_range(period: ReportPeriod, target_date: date) -> Tuple[date, date]:
    if period == "DAILY":
        return target_date, target_date
    if period == "WEEKLY":
        start_d = target_date - timedelta(days=target_date.weekday())
        return start_d, start_d + timedelta(days=6)
    if period == "MONTHLY":
        last_day = calendar.monthrange(target_date.year, target_date.month)[1]
        return target_date.replace(day=1), target_date.replace(day=last_day)
    raise BadRequestException(f"Invalid report period '{period}'")


class OwnerService:
    """Service layer for ClinicFlow Owner Reports and Settings."""

    # -----------------------------------------------------------------------
    # 1. Operational Reports (Daily / Weekly / Monthly + Doctor Filter)
    # -----------------------------------------------------------------------

    @classmethod
    def generate_operational_report(
        cls,
        db: Session,
        clinic_id: str,
        period: ReportPeriod = "DAILY",
        target_date: Optional[date] = None,
        doctor_id: Optional[str] = None,
    ) -> OwnerOperationalReportResponse:
        clinic = db.query(Clinic).filter(Clinic.id == clinic_id).first()
        if not clinic:
            raise NotFoundException("Clinic", clinic_id)

        resolved_date = target_date or datetime.now(CLINIC_TZ).date()
        start_date, end_date = _resolve_period_range(period, resolved_date)

        # Fetch clinic doctors (filtered if doctor_id requested)
        doc_query = db.query(Doctor).filter(Doctor.clinic_id == clinic_id)
        if doctor_id:
            doc_query = doc_query.filter(Doctor.id == doctor_id)
        doctors = doc_query.order_by(Doctor.room_number.asc()).all()
        if doctor_id and not doctors:
            raise NotFoundException("Doctor", doctor_id)

        # Fetch appointments in [start_date, end_date]
        appt_query = db.query(Appointment).filter(
            Appointment.clinic_id == clinic_id,
            Appointment.appointment_date >= start_date,
            Appointment.appointment_date <= end_date,
        )
        if doctor_id:
            appt_query = appt_query.filter(Appointment.doctor_id == doctor_id)
        appointments: List[Appointment] = appt_query.all()

        # Fetch queue tokens in [start_date, end_date] for timing & unlinked walk-in verification
        tok_query = (
            db.query(Token, TokenSequence.sequence_date)
            .join(TokenSequence, Token.token_sequence_id == TokenSequence.id)
            .filter(
                Token.clinic_id == clinic_id,
                TokenSequence.sequence_date >= start_date,
                TokenSequence.sequence_date <= end_date,
            )
        )
        if doctor_id:
            tok_query = tok_query.filter(Token.doctor_id == doctor_id)
        token_rows = tok_query.all()

        tokens_by_appt_id: Dict[str, Token] = {}
        unlinked_tokens: List[Tuple[Token, date]] = []
        for tok, seq_date in token_rows:
            if tok.appointment_id:
                tokens_by_appt_id[tok.appointment_id] = tok
            else:
                unlinked_tokens.append((tok, seq_date))

        # Per-doctor aggregation structures
        doc_acc: Dict[str, Dict[str, object]] = {}
        for doc in doctors:
            doc_acc[doc.id] = {
                "doctor": doc,
                "total": 0,
                "online": 0,
                "walkin": 0,
                "booked": 0,
                "checked_in": 0,
                "active_checked_in": 0,
                "completed": 0,
                "pending": 0,
                "cancelled": 0,
                "no_show": 0,
                "wait_mins": [],
                "consult_mins": [],
            }

        # Daily aggregation structures (every date in [start_date, end_date])
        daily_acc: Dict[date, Dict[str, int]] = {}
        cursor = start_date
        while cursor <= end_date:
            daily_acc[cursor] = {
                "total": 0,
                "online": 0,
                "walkin": 0,
                "checked_in": 0,
                "completed": 0,
                "pending": 0,
                "cancelled": 0,
                "no_show": 0,
            }
            cursor += timedelta(days=1)

        total_summary = {
            "total": 0,
            "online": 0,
            "walkin": 0,
            "booked": 0,
            "checked_in": 0,
            "active_checked_in": 0,
            "completed": 0,
            "pending": 0,
            "cancelled": 0,
            "no_show": 0,
        }
        all_wait_mins: List[float] = []
        all_consult_mins: List[float] = []

        def _record_timings(tok: Optional[Token], doc_bucket: Optional[Dict[str, object]]) -> None:
            if not tok:
                return
            checked_in_ts = _to_utc(tok.checked_in_at)
            wait_end_ts = _to_utc(tok.called_at or tok.consultation_start_at)
            if checked_in_ts and wait_end_ts:
                wait_minutes = max(0.0, (wait_end_ts - checked_in_ts).total_seconds() / 60.0)
                all_wait_mins.append(wait_minutes)
                if doc_bucket is not None:
                    doc_bucket["wait_mins"].append(wait_minutes)  # type: ignore[union-attr]

            c_start = _to_utc(tok.consultation_start_at)
            c_end = _to_utc(tok.consultation_end_at)
            if c_start and c_end:
                consult_minutes = max(0.0, (c_end - c_start).total_seconds() / 60.0)
                all_consult_mins.append(consult_minutes)
                if doc_bucket is not None:
                    doc_bucket["consult_mins"].append(consult_minutes)  # type: ignore[union-attr]

        for appt in appointments:
            status_val = appt.status
            source_val = appt.source
            linked_tok = tokens_by_appt_id.get(appt.id)

            is_online = source_val == "ONLINE"
            is_walkin = source_val == "WALK_IN"
            is_booked_only = status_val in ("PENDING", "CONFIRMED")
            is_active_checked_in = status_val == "CHECKED_IN"
            is_completed = status_val == "COMPLETED"
            is_cancelled = status_val == "CANCELLED"
            is_no_show = status_val == "NO_SHOW"
            is_checked_in_ever = (
                is_active_checked_in
                or is_completed
                or appt.checked_in_at is not None
                or (linked_tok is not None and linked_tok.checked_in_at is not None)
            )
            is_pending = status_val in ("PENDING", "CONFIRMED", "CHECKED_IN")

            total_summary["total"] += 1
            if is_online:
                total_summary["online"] += 1
            if is_walkin:
                total_summary["walkin"] += 1
            if is_booked_only:
                total_summary["booked"] += 1
            if is_checked_in_ever:
                total_summary["checked_in"] += 1
            if is_active_checked_in:
                total_summary["active_checked_in"] += 1
            if is_completed:
                total_summary["completed"] += 1
            if is_pending:
                total_summary["pending"] += 1
            if is_cancelled:
                total_summary["cancelled"] += 1
            if is_no_show:
                total_summary["no_show"] += 1

            d_bucket = daily_acc.get(appt.appointment_date)
            if d_bucket is not None:
                d_bucket["total"] += 1
                if is_online:
                    d_bucket["online"] += 1
                if is_walkin:
                    d_bucket["walkin"] += 1
                if is_checked_in_ever:
                    d_bucket["checked_in"] += 1
                if is_completed:
                    d_bucket["completed"] += 1
                if is_pending:
                    d_bucket["pending"] += 1
                if is_cancelled:
                    d_bucket["cancelled"] += 1
                if is_no_show:
                    d_bucket["no_show"] += 1

            doc_bucket = doc_acc.get(appt.doctor_id)
            if doc_bucket is not None:
                doc_bucket["total"] = int(doc_bucket["total"]) + 1  # type: ignore[arg-type]
                if is_online:
                    doc_bucket["online"] = int(doc_bucket["online"]) + 1  # type: ignore[arg-type]
                if is_walkin:
                    doc_bucket["walkin"] = int(doc_bucket["walkin"]) + 1  # type: ignore[arg-type]
                if is_booked_only:
                    doc_bucket["booked"] = int(doc_bucket["booked"]) + 1  # type: ignore[arg-type]
                if is_checked_in_ever:
                    doc_bucket["checked_in"] = int(doc_bucket["checked_in"]) + 1  # type: ignore[arg-type]
                if is_active_checked_in:
                    doc_bucket["active_checked_in"] = int(doc_bucket["active_checked_in"]) + 1  # type: ignore[arg-type]
                if is_completed:
                    doc_bucket["completed"] = int(doc_bucket["completed"]) + 1  # type: ignore[arg-type]
                if is_pending:
                    doc_bucket["pending"] = int(doc_bucket["pending"]) + 1  # type: ignore[arg-type]
                if is_cancelled:
                    doc_bucket["cancelled"] = int(doc_bucket["cancelled"]) + 1  # type: ignore[arg-type]
                if is_no_show:
                    doc_bucket["no_show"] = int(doc_bucket["no_show"]) + 1  # type: ignore[arg-type]

            _record_timings(linked_tok, doc_bucket)

        # Include any standalone tokens created directly without an Appointment row
        for tok, seq_date in unlinked_tokens:
            doc_bucket = doc_acc.get(tok.doctor_id)
            if tok.source in ("WALK_IN", "EMERGENCY"):
                total_summary["walkin"] += 1
                if doc_bucket:
                    doc_bucket["walkin"] = int(doc_bucket["walkin"]) + 1  # type: ignore[arg-type]
                if seq_date in daily_acc:
                    daily_acc[seq_date]["walkin"] += 1
            if tok.checked_in_at is not None:
                total_summary["checked_in"] += 1
                if doc_bucket:
                    doc_bucket["checked_in"] = int(doc_bucket["checked_in"]) + 1  # type: ignore[arg-type]
                if seq_date in daily_acc:
                    daily_acc[seq_date]["checked_in"] += 1
            if tok.status == "COMPLETED":
                total_summary["completed"] += 1
                if doc_bucket:
                    doc_bucket["completed"] = int(doc_bucket["completed"]) + 1  # type: ignore[arg-type]
                if seq_date in daily_acc:
                    daily_acc[seq_date]["completed"] += 1
            elif tok.status in ("WAITING", "CALLED", "IN_CONSULTATION", "ON_HOLD", "SKIPPED"):
                total_summary["pending"] += 1
                if doc_bucket:
                    doc_bucket["pending"] = int(doc_bucket["pending"]) + 1  # type: ignore[arg-type]
                if seq_date in daily_acc:
                    daily_acc[seq_date]["pending"] += 1
            _record_timings(tok, doc_bucket)

        doctor_rows: List[DoctorReportRow] = []
        for doc_id, bucket in doc_acc.items():
            doc_obj: Doctor = bucket["doctor"]  # type: ignore[assignment]
            w_list: List[float] = bucket["wait_mins"]  # type: ignore[assignment]
            c_list: List[float] = bucket["consult_mins"]  # type: ignore[assignment]
            doctor_rows.append(
                DoctorReportRow(
                    doctor_id=doc_id,
                    doctor_name=doc_obj.name,
                    specialty=_doctor_specialty_label(doc_obj),
                    room_number=doc_obj.room_number,
                    total_appointments=int(bucket["total"]),  # type: ignore[arg-type]
                    online_appointments=int(bucket["online"]),  # type: ignore[arg-type]
                    walkin_patients=int(bucket["walkin"]),  # type: ignore[arg-type]
                    booked_count=int(bucket["booked"]),  # type: ignore[arg-type]
                    total_checked_in=int(bucket["checked_in"]),  # type: ignore[arg-type]
                    completed_consultations=int(bucket["completed"]),  # type: ignore[arg-type]
                    pending_patients=int(bucket["pending"]),  # type: ignore[arg-type]
                    cancelled_appointments=int(bucket["cancelled"]),  # type: ignore[arg-type]
                    no_show_patients=int(bucket["no_show"]),  # type: ignore[arg-type]
                    avg_waiting_minutes=round(sum(w_list) / len(w_list), 1) if w_list else 0.0,
                    wait_sample_count=len(w_list),
                    avg_consultation_minutes=round(sum(c_list) / len(c_list), 1) if c_list else 0.0,
                    consultation_sample_count=len(c_list),
                )
            )

        daily_rows = [
            DailyReportTrendRow(
                report_date=d_key,
                total_appointments=vals["total"],
                online_appointments=vals["online"],
                walkin_patients=vals["walkin"],
                total_checked_in=vals["checked_in"],
                completed_consultations=vals["completed"],
                pending_patients=vals["pending"],
                cancelled_appointments=vals["cancelled"],
                no_show_patients=vals["no_show"],
            )
            for d_key, vals in sorted(daily_acc.items(), key=lambda x: x[0])
        ]

        return OwnerOperationalReportResponse(
            clinic_id=clinic.id,
            clinic_name=clinic.name,
            period=period,
            target_date=resolved_date,
            start_date=start_date,
            end_date=end_date,
            doctor_id=doctor_id,
            generated_at_ist=datetime.now(CLINIC_TZ).isoformat(),
            summary=ReportStatusCounts(
                total_appointments=total_summary["total"],
                online_appointments=total_summary["online"],
                walkin_patients=total_summary["walkin"],
                booked_count=total_summary["booked"],
                total_checked_in=total_summary["checked_in"],
                active_checked_in=total_summary["active_checked_in"],
                completed_consultations=total_summary["completed"],
                pending_patients=total_summary["pending"],
                cancelled_appointments=total_summary["cancelled"],
                no_show_patients=total_summary["no_show"],
            ),
            avg_waiting_minutes=round(sum(all_wait_mins) / len(all_wait_mins), 1) if all_wait_mins else 0.0,
            wait_sample_count=len(all_wait_mins),
            avg_consultation_minutes=round(sum(all_consult_mins) / len(all_consult_mins), 1) if all_consult_mins else 0.0,
            consultation_sample_count=len(all_consult_mins),
            doctor_breakdown=doctor_rows,
            daily_breakdown=daily_rows,
        )

    @staticmethod
    def _safe_csv_cell(value: object) -> object:
        """Prevents CSV/DDE formula injection when reports are opened in spreadsheets."""
        if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
            return f"'{value}"
        return value

    @classmethod
    def export_report_csv(cls, report: OwnerOperationalReportResponse) -> str:
        """Serializes operational management report to CSV with zero patient PII/PHI and formula neutralization."""
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ClinicFlow Operational Management Report (Aggregate - Zero PHI)"])
        writer.writerow(["Clinic", cls._safe_csv_cell(report.clinic_name)])
        writer.writerow(["Period", report.period, "Start Date", report.start_date.isoformat(), "End Date", report.end_date.isoformat()])
        writer.writerow(["Generated (Asia/Kolkata)", report.generated_at_ist])
        writer.writerow([])
        writer.writerow([
            "Total Appointments",
            "Online Appointments",
            "Walk-In Patients",
            "Booked (Awaiting Check-In)",
            "Total Checked-In",
            "Completed Consultations",
            "Pending Patients",
            "Cancelled Appointments",
            "No-Show Patients",
            "Avg Waiting (min)",
            "Avg Consultation (min)",
        ])
        s = report.summary
        writer.writerow([
            s.total_appointments,
            s.online_appointments,
            s.walkin_patients,
            s.booked_count,
            s.total_checked_in,
            s.completed_consultations,
            s.pending_patients,
            s.cancelled_appointments,
            s.no_show_patients,
            report.avg_waiting_minutes,
            report.avg_consultation_minutes,
        ])
        writer.writerow([])
        writer.writerow(["Doctor-Wise Operational Breakdown"])
        writer.writerow([
            "Doctor Name",
            "Specialty",
            "Cabin",
            "Total",
            "Online",
            "Walk-In",
            "Booked",
            "Checked-In",
            "Completed",
            "Pending",
            "Cancelled",
            "No-Show",
            "Avg Wait (min)",
            "Avg Consult (min)",
        ])
        for row in report.doctor_breakdown:
            writer.writerow([
                cls._safe_csv_cell(row.doctor_name),
                cls._safe_csv_cell(row.specialty),
                cls._safe_csv_cell(row.room_number),
                row.total_appointments,
                row.online_appointments,
                row.walkin_patients,
                row.booked_count,
                row.total_checked_in,
                row.completed_consultations,
                row.pending_patients,
                row.cancelled_appointments,
                row.no_show_patients,
                row.avg_waiting_minutes,
                row.avg_consultation_minutes,
            ])
        return buf.getvalue()

    # -----------------------------------------------------------------------
    # 2. Clinic Profile & Operational Settings
    # -----------------------------------------------------------------------

    @classmethod
    def _ensure_clinic_settings(cls, db: Session, clinic_id: str) -> ClinicSetting:
        setting = db.query(ClinicSetting).filter(ClinicSetting.clinic_id == clinic_id).first()
        if not setting:
            setting = ClinicSetting(clinic_id=clinic_id)
            db.add(setting)
            db.commit()
            db.refresh(setting)
        return setting

    @classmethod
    def _build_clinic_profile_response(cls, clinic: Clinic) -> ClinicProfileResponse:
        try:
            days = json.loads(clinic.working_days_json or '["MON","TUE","WED","THU","FRI","SAT"]')
            if not isinstance(days, list):
                days = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
        except (TypeError, ValueError):
            days = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]

        return ClinicProfileResponse(
            clinic_id=clinic.id,
            name=clinic.name,
            registration_number=clinic.registration_number,
            phone=clinic.phone,
            email=clinic.email,
            address=clinic.address,
            city=clinic.city,
            state=clinic.state,
            pincode=clinic.pincode,
            timezone=clinic.timezone,
            opening_time=clinic.opening_time,
            closing_time=clinic.closing_time,
            working_days=days,
        )

    @classmethod
    def _build_settings_response(cls, setting: ClinicSetting) -> ClinicSettingsResponse:
        supported = [s.strip() for s in (setting.supported_languages or "en,hi,or").split(",") if s.strip()]
        audio_langs = [s.strip() for s in (setting.audio_languages or "en,hi,or").split(",") if s.strip()]
        return ClinicSettingsResponse(
            clinic_id=setting.clinic_id,
            daily_walkin_cutoff_time=setting.daily_walkin_cutoff_time,
            online_appointment_grace_minutes=setting.online_appointment_grace_minutes,
            default_queue_ordering_policy=setting.default_queue_ordering_policy,
            skipped_patient_return_policy=setting.skipped_patient_return_policy,
            max_advance_booking_days=setting.max_advance_booking_days,
            default_online_slots_per_shift=setting.default_online_slots_per_shift,
            default_walkin_slots_per_shift=setting.default_walkin_slots_per_shift,
            allow_same_day_online_booking=setting.allow_same_day_online_booking,
            max_appointments_per_patient_per_day=setting.max_appointments_per_patient_per_day,
            default_language=setting.default_language,
            supported_languages=supported,
            enable_audio_chime=setting.enable_audio_chime,
            audio_languages=audio_langs,
            waiting_room_refresh_seconds=setting.waiting_room_refresh_seconds,
            waiting_room_show_next_count=setting.waiting_room_show_next_count,
            waiting_room_mask_patient_names=setting.waiting_room_mask_patient_names,
            notify_sms_enabled=setting.notify_sms_enabled,
            notify_whatsapp_enabled=setting.notify_whatsapp_enabled,
            notify_email_enabled=setting.notify_email_enabled,
            notify_on_appointment_confirm=setting.notify_on_appointment_confirm,
            notify_on_token_issued=setting.notify_on_token_issued,
            notify_near_turn_threshold=setting.notify_near_turn_threshold,
        )

    @classmethod
    def get_full_settings(cls, db: Session, clinic_id: str) -> OwnerFullSettingsResponse:
        clinic = db.query(Clinic).filter(Clinic.id == clinic_id).first()
        if not clinic:
            raise NotFoundException("Clinic", clinic_id)
        setting = cls._ensure_clinic_settings(db, clinic_id)
        return OwnerFullSettingsResponse(
            clinic_profile=cls._build_clinic_profile_response(clinic),
            settings=cls._build_settings_response(setting),
        )

    @classmethod
    def update_clinic_profile(
        cls,
        db: Session,
        clinic_id: str,
        payload: ClinicProfileUpdate,
        current_user: User,
        client_ip: str = "127.0.0.1",
    ) -> ClinicProfileResponse:
        clinic = db.query(Clinic).filter(Clinic.id == clinic_id).first()
        if not clinic:
            raise NotFoundException("Clinic", clinic_id)

        update_data = payload.model_dump(exclude_unset=True)
        for field_name in ("name", "phone", "email", "address", "city", "state", "pincode", "opening_time", "closing_time"):
            if field_name in update_data and update_data[field_name] is not None:
                setattr(clinic, field_name, update_data[field_name])

        if "working_days" in update_data and update_data["working_days"] is not None:
            clinic.working_days_json = json.dumps(update_data["working_days"])

        if clinic.opening_time >= clinic.closing_time:
            raise BadRequestException("Clinic closing_time must be after opening_time.")

        log_audit_event(
            db,
            action="CLINIC_PROFILE_UPDATED",
            resource_type="Clinic",
            resource_id=clinic.id,
            user_id=current_user.id,
            user_role=current_user.role,
            client_ip=client_ip,
            clinic_id=clinic_id,
            details=update_data,
        )
        db.commit()
        db.refresh(clinic)
        return cls._build_clinic_profile_response(clinic)

    @classmethod
    def update_clinic_settings(
        cls,
        db: Session,
        clinic_id: str,
        payload: ClinicSettingsUpdate,
        current_user: User,
        client_ip: str = "127.0.0.1",
    ) -> ClinicSettingsResponse:
        setting = cls._ensure_clinic_settings(db, clinic_id)
        update_data = payload.model_dump(exclude_unset=True)

        for field_name, val in update_data.items():
            if val is None:
                continue
            if field_name in ("supported_languages", "audio_languages"):
                setattr(setting, field_name, ",".join(val))
            else:
                setattr(setting, field_name, val)

        log_audit_event(
            db,
            action="CLINIC_SETTINGS_UPDATED",
            resource_type="ClinicSetting",
            resource_id=setting.id,
            user_id=current_user.id,
            user_role=current_user.role,
            client_ip=client_ip,
            clinic_id=clinic_id,
            details=update_data,
        )
        db.commit()
        db.refresh(setting)
        return cls._build_settings_response(setting)

    # -----------------------------------------------------------------------
    # 3. Staff & Receptionist Accounts Management
    # -----------------------------------------------------------------------

    @classmethod
    def list_staff_accounts(
        cls, db: Session, clinic_id: str, role_filter: Optional[str] = None
    ) -> List[StaffAccountResponse]:
        query = db.query(User).filter(
            User.clinic_id == clinic_id,
            User.role.in_(["RECEPTIONIST", "NURSE", "TV_DISPLAY", "ADMIN", "OWNER"]),
        )
        if role_filter:
            query = query.filter(User.role == role_filter.upper())
        users = query.order_by(User.created_at.desc()).all()
        return [StaffAccountResponse.model_validate(u) for u in users]

    @classmethod
    def create_staff_account(
        cls,
        db: Session,
        clinic_id: str,
        payload: StaffAccountCreate,
        current_user: User,
        client_ip: str = "127.0.0.1",
    ) -> StaffAccountResponse:
        existing_phone = db.query(User).filter(User.phone == payload.phone).first()
        if existing_phone:
            raise ConflictException(f"An account with phone '{payload.phone}' already exists.")
        if payload.email:
            existing_email = db.query(User).filter(User.email == payload.email.lower()).first()
            if existing_email:
                raise ConflictException(f"An account with email '{payload.email}' already exists.")

        user = User(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            full_name=payload.full_name.strip(),
            email=payload.email.lower() if payload.email else None,
            phone=payload.phone.strip(),
            hashed_password=hash_password(payload.password),
            role=payload.role,
            is_active=True,
        )
        db.add(user)
        db.flush()

        role_obj = db.query(Role).filter(Role.name == payload.role).first()
        if role_obj:
            db.add(
                UserRole(
                    id=str(uuid.uuid4()),
                    user_id=user.id,
                    role_id=role_obj.id,
                    clinic_id=clinic_id,
                )
            )

        log_audit_event(
            db,
            action="STAFF_ACCOUNT_CREATED",
            resource_type="User",
            resource_id=user.id,
            user_id=current_user.id,
            user_role=current_user.role,
            client_ip=client_ip,
            clinic_id=clinic_id,
            details={"staff_role": payload.role, "full_name": user.full_name},
        )
        db.commit()
        db.refresh(user)
        return StaffAccountResponse.model_validate(user)

    @classmethod
    def update_staff_account(
        cls,
        db: Session,
        clinic_id: str,
        user_id: str,
        payload: StaffAccountUpdate,
        current_user: User,
        client_ip: str = "127.0.0.1",
    ) -> StaffAccountResponse:
        target = db.query(User).filter(User.id == user_id, User.clinic_id == clinic_id).first()
        if not target:
            raise NotFoundException("Staff User", user_id)

        if target.id == current_user.id and payload.is_active is False:
            raise ConflictException("Owners cannot deactivate their own active account.")

        update_data = payload.model_dump(exclude_unset=True)
        if "phone" in update_data and update_data["phone"]:
            dup = db.query(User).filter(User.phone == update_data["phone"], User.id != user_id).first()
            if dup:
                raise ConflictException(f"Phone '{update_data['phone']}' is already in use.")
            target.phone = update_data["phone"].strip()
        if "email" in update_data:
            new_email = update_data["email"].lower() if update_data["email"] else None
            if new_email:
                dup = db.query(User).filter(User.email == new_email, User.id != user_id).first()
                if dup:
                    raise ConflictException(f"Email '{new_email}' is already in use.")
            target.email = new_email
        if "full_name" in update_data and update_data["full_name"]:
            target.full_name = update_data["full_name"].strip()
        if "is_active" in update_data and update_data["is_active"] is not None:
            target.is_active = update_data["is_active"]

        log_audit_event(
            db,
            action="STAFF_ACCOUNT_UPDATED",
            resource_type="User",
            resource_id=target.id,
            user_id=current_user.id,
            user_role=current_user.role,
            client_ip=client_ip,
            clinic_id=clinic_id,
            details=update_data,
        )
        db.commit()
        db.refresh(target)
        return StaffAccountResponse.model_validate(target)
