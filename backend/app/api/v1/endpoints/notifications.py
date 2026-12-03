"""
Notification & External Delivery Status API Endpoints
"""

from typing import Dict, Optional
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, get_current_user, validate_csrf
from app.core.exceptions import ForbiddenException
from app.database.session import get_db
from app.models.auth import User
from app.schemas.common import UnifiedResponse
from app.schemas.notification import (
    FollowUpReminderCreate,
    InAppNotificationFeedResponse,
    NotificationDeliveryOverviewResponse,
    NotificationItemResponse,
    ProviderAvailabilityItem,
)
from app.services.notification_providers import provider_registry
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications & Delivery Tracking"])


@router.get(
    "/in-app",
    response_model=UnifiedResponse[InAppNotificationFeedResponse],
    summary="Retrieve in-app notifications and unread count",
)
def get_in_app_notifications(
    response: Response,
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    feed = NotificationService.get_in_app_feed(
        db=db, clinic_id=current_user.clinic_id, current_user=current_user, limit=limit
    )
    return UnifiedResponse(success=True, data=feed, message="In-app notifications retrieved.")


@router.patch(
    "/{notification_id}/read",
    response_model=UnifiedResponse[NotificationItemResponse],
    summary="Mark a single in-app notification as read",
)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _csrf: bool = Depends(validate_csrf),
):
    updated = NotificationService.mark_as_read(
        db=db, clinic_id=current_user.clinic_id, notification_id=notification_id, current_user=current_user
    )
    return UnifiedResponse(success=True, data=updated, message="Notification marked as read.")


@router.post(
    "/mark-all-read",
    response_model=UnifiedResponse[dict],
    summary="Mark all unread in-app notifications as read",
)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _csrf: bool = Depends(validate_csrf),
):
    count = NotificationService.mark_all_read(
        db=db, clinic_id=current_user.clinic_id, current_user=current_user
    )
    return UnifiedResponse(success=True, data={"marked_count": count}, message="All notifications marked read.")


@router.get(
    "/providers",
    response_model=UnifiedResponse[Dict[str, ProviderAvailabilityItem]],
    summary="Check SMS, Email, and WhatsApp external provider availability",
)
def get_provider_status(
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "TV_DISPLAY":
        raise ForbiddenException("Public TV Display accounts cannot inspect notification providers.")
    raw = provider_registry.get_availability_status()
    providers = {k: ProviderAvailabilityItem(**v) for k, v in raw.items()}
    return UnifiedResponse(success=True, data=providers, message="Notification provider status retrieved.")


@router.get(
    "/delivery-logs",
    response_model=UnifiedResponse[NotificationDeliveryOverviewResponse],
    summary="Retrieve multi-channel notification delivery status tracking logs",
)
def get_delivery_logs(
    response: Response,
    channel: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    overview = NotificationService.get_delivery_overview(
        db=db,
        clinic_id=current_user.clinic_id,
        current_user=current_user,
        channel=channel,
        status_filter=status_filter,
        limit=limit,
    )
    return UnifiedResponse(success=True, data=overview, message="Delivery status logs retrieved.")


@router.post(
    "/follow-up-reminder",
    response_model=UnifiedResponse[dict],
    summary="Dispatch a privacy-safe follow-up visit reminder",
)
def send_follow_up_reminder(
    payload: FollowUpReminderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        RequireRole("DOCTOR", "RECEPTIONIST", "OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN")
    ),
    _csrf: bool = Depends(validate_csrf),
):
    rows = NotificationService.emit_follow_up_reminder(
        db=db,
        clinic_id=current_user.clinic_id,
        patient_id=payload.patient_id,
        doctor_id=payload.doctor_id,
        follow_up_date=payload.follow_up_date,
        consultation_id=payload.consultation_id,
    )
    return UnifiedResponse(
        success=True,
        data={
            "notification_count": len(rows),
            "statuses": [{"channel": r.channel, "status": r.status, "detail": r.delivery_response} for r in rows],
        },
        message="Follow-up reminder processed.",
    )
