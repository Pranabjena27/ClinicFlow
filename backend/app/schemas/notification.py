"""
Pydantic v2 Schemas for ClinicFlow Notification Infrastructure
Covers:
- In-App notifications & unread state
- External provider availability status (SMS, EMAIL, WHATSAPP)
- Delivery-status tracking logs (DELIVERED, SENT, UNAVAILABLE, FAILED, PENDING)
- Follow-up reminder dispatch
"""

from datetime import date, datetime
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


NotificationEventType = Literal[
    "BOOKING_CONFIRMATION",
    "APPOINTMENT_CANCELLATION",
    "QUEUE_CHANGED",
    "TOKEN_CALLED",
    "FOLLOW_UP_REMINDER",
]

NotificationChannel = Literal["IN_APP", "SMS", "EMAIL", "WHATSAPP"]


class NotificationItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    clinic_id: str
    user_id: Optional[str] = None
    patient_id: Optional[str] = None
    channel: str
    notification_type: str
    title: str
    recipient: str
    message_body: str
    status: str
    provider_name: Optional[str] = None
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None
    target_role: Optional[str] = None
    is_read: bool = False
    read_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    delivery_response: Optional[str] = None
    created_at: datetime


class InAppNotificationFeedResponse(BaseModel):
    unread_count: int = 0
    notifications: List[NotificationItemResponse] = []


class ProviderAvailabilityItem(BaseModel):
    channel: str
    configured: bool
    provider_name: str
    status: Literal["AVAILABLE", "UNAVAILABLE"]
    message: str


class NotificationDeliveryOverviewResponse(BaseModel):
    providers: Dict[str, ProviderAvailabilityItem]
    total_logs: int
    delivery_logs: List[NotificationItemResponse] = []


class FollowUpReminderCreate(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=36)
    doctor_id: str = Field(..., min_length=1, max_length=36)
    follow_up_date: date
    consultation_id: Optional[str] = Field(default=None, max_length=36)
