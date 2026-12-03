"""
Waiting Room TV Display Configuration & Live Snapshot API Endpoints
Enforces strict role isolation:
- Configuration CRUD: OWNER / SYSTEM_ADMIN only (TV_DISPLAY gets 403 Forbidden).
- Live Display Snapshot & Read-Only Screen List: Accessible by restricted TV_DISPLAY
  account and clinic staff. Never exposes diagnoses, medical histories, prescriptions,
  phone numbers, or addresses.
"""

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, get_current_user, get_optional_current_user
from app.database.session import get_db
from app.models.auth import User
from app.models.clinic import Clinic
from app.schemas.common import UnifiedResponse
from app.schemas.queue import TVDisplaySnapshot
from app.schemas.tv_display import (
    TVDisplayConfigCreate,
    TVDisplayConfigResponse,
    TVDisplayConfigUpdate,
)
from app.services.queue_service import QueueService
from app.services.tv_display_service import TVDisplayService

router = APIRouter(prefix="/tv-displays", tags=["Waiting Room TV Displays"])


def _resolve_clinic_id(db: Session, current_user: Optional[User], clinic_id: Optional[str] = None) -> str:
    if clinic_id:
        if current_user and current_user.role != "SYSTEM_ADMIN" and current_user.clinic_id != clinic_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-clinic TV display access is forbidden.",
            )
        return clinic_id
    if current_user and current_user.clinic_id:
        return current_user.clinic_id
    clinic = db.query(Clinic).filter(Clinic.is_active == True).first()
    if not clinic:
        raise HTTPException(status_code=404, detail="No active clinic found")
    return clinic.id


@router.get(
    "",
    response_model=UnifiedResponse[List[TVDisplayConfigResponse]],
    summary="List configured TV display screens for clinic",
)
def list_tv_displays(
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        RequireRole("TV_DISPLAY", "OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN", "RECEPTIONIST", "DOCTOR")
    ),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    displays = TVDisplayService.list_tv_displays(db=db, clinic_id=clinic_id, active_only=active_only)
    return UnifiedResponse(success=True, data=displays, message="TV display screens retrieved.")


@router.post(
    "",
    response_model=UnifiedResponse[TVDisplayConfigResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a Waiting Room TV display configuration (Owner/Admin only)",
)
def create_tv_display(
    payload: TVDisplayConfigCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN")),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    created = TVDisplayService.create_tv_display(
        db=db, clinic_id=clinic_id, payload=payload, current_user=current_user
    )
    return UnifiedResponse(success=True, data=created, message="TV display screen configured successfully.")


@router.patch(
    "/{display_id}",
    response_model=UnifiedResponse[TVDisplayConfigResponse],
    summary="Update visible doctors, layout mode, or announcements for a TV screen",
)
def update_tv_display(
    display_id: str,
    payload: TVDisplayConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN")),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    updated = TVDisplayService.update_tv_display(
        db=db, clinic_id=clinic_id, display_id=display_id, payload=payload, current_user=current_user
    )
    return UnifiedResponse(success=True, data=updated, message="TV display configuration updated.")


@router.delete(
    "/{display_id}",
    response_model=UnifiedResponse[dict],
    summary="Remove a TV display configuration",
)
def delete_tv_display(
    display_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN")),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    res = TVDisplayService.delete_tv_display(
        db=db, clinic_id=clinic_id, display_id=display_id, current_user=current_user
    )
    return UnifiedResponse(success=True, data=res, message="TV display configuration deleted.")


@router.get(
    "/live",
    response_model=UnifiedResponse[TVDisplaySnapshot],
    summary="Authoritative Waiting Room TV Snapshot (Zero PII/PHI)",
)
def get_live_tv_snapshot(
    response: Response,
    screen_code: Optional[str] = Query(default=None),
    clinic_id: Optional[str] = Query(default=None),
    target_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        RequireRole("TV_DISPLAY", "OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE")
    ),
):
    """
    Strictly requires an authenticated restricted TV_DISPLAY or clinic staff account.
    Never returns patient phone numbers, addresses, diagnoses, medical histories, or prescriptions.
    """
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    resolved_cid = _resolve_clinic_id(db, current_user, clinic_id)
    snapshot = QueueService.get_tv_display_snapshot(
        db=db, clinic_id=resolved_cid, target_date=target_date, screen_code=screen_code
    )
    return UnifiedResponse(success=True, data=snapshot, message="Waiting room TV snapshot retrieved.")
