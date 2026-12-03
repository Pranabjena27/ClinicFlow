"""
Waiting Room TV Display Configuration Service
Manages Owner-configured TV profiles (screen codes, layout modes, visible doctors,
clinic announcements, and privacy controls) with full audit logging.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.models.auth import User
from app.models.doctor import Doctor
from app.models.tv_display import TVDisplay
from app.schemas.tv_display import (
    TVDisplayConfigCreate,
    TVDisplayConfigResponse,
    TVDisplayConfigUpdate,
    TVLayoutMode,
)
from app.services.audit import log_audit_event


def _parse_doctor_ids(raw_json: Optional[str]) -> List[str]:
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
        if isinstance(parsed, list):
            return [str(item) for item in parsed if item]
    except Exception:
        pass
    return []


def _to_dto(tv: TVDisplay) -> TVDisplayConfigResponse:
    try:
        mode = TVLayoutMode(tv.layout_mode)
    except ValueError:
        mode = TVLayoutMode.MULTI_COLUMN

    return TVDisplayConfigResponse(
        id=tv.id,
        clinic_id=tv.clinic_id,
        screen_code=tv.screen_code,
        display_name=tv.display_name,
        layout_mode=mode,
        visible_doctor_ids=_parse_doctor_ids(tv.visible_doctor_ids_json),
        announcement_text=tv.announcement_text,
        announcement_enabled=tv.announcement_enabled,
        show_masked_patient_name=tv.show_masked_patient_name,
        is_active=tv.is_active,
        created_at=tv.created_at,
        updated_at=tv.updated_at,
    )


class TVDisplayService:
    """Service layer managing clinic Waiting Room TV screen profiles."""

    @staticmethod
    def _validate_doctor_ids(db: Session, clinic_id: str, doctor_ids: List[str]) -> List[str]:
        """Validates all assigned doctors belong strictly to the clinic."""
        if not doctor_ids:
            return []
        unique_ids = list(dict.fromkeys(doctor_ids))
        valid_count = (
            db.query(Doctor.id)
            .filter(Doctor.clinic_id == clinic_id, Doctor.id.in_(unique_ids))
            .count()
        )
        if valid_count != len(unique_ids):
            raise NotFoundException("Doctor", "One or more selected doctors do not belong to this clinic.")
        return unique_ids

    @classmethod
    def list_tv_displays(cls, db: Session, clinic_id: str, active_only: bool = False) -> List[TVDisplayConfigResponse]:
        query = db.query(TVDisplay).filter(TVDisplay.clinic_id == clinic_id)
        if active_only:
            query = query.filter(TVDisplay.is_active == True)
        items = query.order_by(TVDisplay.created_at.asc()).all()
        return [_to_dto(t) for t in items]

    @classmethod
    def get_by_screen_code(cls, db: Session, clinic_id: str, screen_code: str) -> Optional[TVDisplayConfigResponse]:
        tv = (
            db.query(TVDisplay)
            .filter(
                TVDisplay.clinic_id == clinic_id,
                TVDisplay.screen_code == screen_code.strip().upper(),
                TVDisplay.is_active == True,
            )
            .first()
        )
        return _to_dto(tv) if tv else None

    @classmethod
    def create_tv_display(
        cls,
        db: Session,
        clinic_id: str,
        payload: TVDisplayConfigCreate,
        current_user: User,
    ) -> TVDisplayConfigResponse:
        if current_user.role not in ("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN"):
            raise ForbiddenException("Only Clinic Owners or System Administrators may configure TV screens.")

        code = payload.screen_code.strip().upper()
        existing = (
            db.query(TVDisplay)
            .filter(TVDisplay.clinic_id == clinic_id, TVDisplay.screen_code == code)
            .first()
        )
        if existing:
            raise ConflictException(f"A TV display screen with code '{code}' already exists for this clinic.")

        valid_doc_ids = cls._validate_doctor_ids(db, clinic_id, payload.visible_doctor_ids)

        now_utc = datetime.now(timezone.utc)
        tv = TVDisplay(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            screen_code=code,
            display_name=payload.display_name.strip(),
            layout_mode=payload.layout_mode.value,
            visible_doctor_ids_json=json.dumps(valid_doc_ids),
            announcement_text=payload.announcement_text.strip() if payload.announcement_text else None,
            announcement_enabled=payload.announcement_enabled,
            show_masked_patient_name=payload.show_masked_patient_name,
            is_active=payload.is_active,
            created_at=now_utc,
            updated_at=now_utc,
        )
        db.add(tv)
        db.flush()

        log_audit_event(
            db=db,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=clinic_id,
            action="TV_DISPLAY_CREATED",
            resource_type="tv_display",
            resource_id=tv.id,
            details={"screen_code": code, "layout_mode": tv.layout_mode, "doctor_count": len(valid_doc_ids)},
        )
        db.commit()
        db.refresh(tv)
        return _to_dto(tv)

    @classmethod
    def update_tv_display(
        cls,
        db: Session,
        clinic_id: str,
        display_id: str,
        payload: TVDisplayConfigUpdate,
        current_user: User,
    ) -> TVDisplayConfigResponse:
        if current_user.role not in ("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN"):
            raise ForbiddenException("Only Clinic Owners or System Administrators may update TV screens.")

        tv = db.query(TVDisplay).filter(TVDisplay.id == display_id, TVDisplay.clinic_id == clinic_id).first()
        if not tv:
            raise NotFoundException("TVDisplay", display_id)

        if payload.display_name is not None:
            tv.display_name = payload.display_name.strip()
        if payload.layout_mode is not None:
            tv.layout_mode = payload.layout_mode.value
        if payload.visible_doctor_ids is not None:
            valid_ids = cls._validate_doctor_ids(db, clinic_id, payload.visible_doctor_ids)
            tv.visible_doctor_ids_json = json.dumps(valid_ids)
        if payload.announcement_text is not None:
            tv.announcement_text = payload.announcement_text.strip() or None
        if payload.announcement_enabled is not None:
            tv.announcement_enabled = payload.announcement_enabled
        if payload.show_masked_patient_name is not None:
            tv.show_masked_patient_name = payload.show_masked_patient_name
        if payload.is_active is not None:
            tv.is_active = payload.is_active

        tv.updated_at = datetime.now(timezone.utc)

        log_audit_event(
            db=db,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=clinic_id,
            action="TV_DISPLAY_UPDATED",
            resource_type="tv_display",
            resource_id=tv.id,
            details={"screen_code": tv.screen_code, "layout_mode": tv.layout_mode},
        )
        db.commit()
        db.refresh(tv)
        return _to_dto(tv)

    @classmethod
    def delete_tv_display(
        cls,
        db: Session,
        clinic_id: str,
        display_id: str,
        current_user: User,
    ) -> dict:
        if current_user.role not in ("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN"):
            raise ForbiddenException("Only Clinic Owners or System Administrators may delete TV screens.")

        tv = db.query(TVDisplay).filter(TVDisplay.id == display_id, TVDisplay.clinic_id == clinic_id).first()
        if not tv:
            raise NotFoundException("TVDisplay", display_id)

        code = tv.screen_code
        db.delete(tv)
        log_audit_event(
            db=db,
            user_id=current_user.id,
            user_role=current_user.role,
            clinic_id=clinic_id,
            action="TV_DISPLAY_DELETED",
            resource_type="tv_display",
            resource_id=display_id,
            details={"screen_code": code},
        )
        db.commit()
        return {"deleted": True, "screen_code": code}
