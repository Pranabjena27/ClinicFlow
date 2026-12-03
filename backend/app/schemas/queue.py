"""
Queue Management Pydantic v2 Schemas
Strictly typed data contracts for token generation, queue operations, and TV display.
"""

from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class TokenStatus(str, Enum):
    RESERVED = "RESERVED"
    BOOKED = "BOOKED"
    CHECKED_IN = "CHECKED_IN"
    WAITING = "WAITING"
    CALLED = "CALLED"
    IN_CONSULTATION = "IN_CONSULTATION"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"
    ON_HOLD = "ON_HOLD"


class TokenSource(str, Enum):
    ONLINE = "ONLINE"
    WALK_IN = "WALK_IN"
    EMERGENCY = "EMERGENCY"


class QueueOrderingPolicy(str, Enum):
    APPOINTMENT_TIME_FIRST = "APPOINTMENT_TIME_FIRST"
    CHECKED_IN_FIFO = "CHECKED_IN_FIFO"
    TOKEN_NUMBER_SEQUENCE = "TOKEN_NUMBER_SEQUENCE"


class SkippedReturnPolicy(str, Enum):
    NEXT_IN_LINE = "NEXT_IN_LINE"
    AFTER_2_PATIENTS = "AFTER_2_PATIENTS"
    END_OF_QUEUE = "END_OF_QUEUE"
    MANUAL = "MANUAL"


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class WalkInTokenCreate(BaseModel):
    """Payload to register a walk-in patient directly into today's doctor queue."""
    patient_id: str = Field(..., description="UUID of registered patient")
    doctor_id: str = Field(..., description="UUID of consulting doctor")
    is_priority: bool = Field(default=False, description="Emergency or senior citizen flag")
    priority_reason: Optional[str] = Field(default=None, max_length=255, description="Mandatory reason if is_priority=True")
    visit_reason: Optional[str] = Field(default=None, max_length=500, description="Chief clinical complaint")


class TokenPriorityUpdate(BaseModel):
    """Payload to update priority status with mandatory clinical justification."""
    is_priority: bool = Field(..., description="True to bump to priority, False to normalize")
    priority_reason: str = Field(..., min_length=3, max_length=255, description="Audit reason for priority modification")


class TokenSkipRequest(BaseModel):
    """Payload when a patient does not respond to call."""
    reason: Optional[str] = Field(default="No response to cabin call chime", max_length=255)


class TokenReturnRequest(BaseModel):
    """Payload when a skipped patient reports back to the front desk or cabin."""
    policy_override: Optional[SkippedReturnPolicy] = Field(
        default=None, description="Optional override of default clinic return policy"
    )
    notes: Optional[str] = Field(default=None, max_length=255)


class TokenHoldRequest(BaseModel):
    """Payload when patient is sent for diagnostic lab tests or imaging."""
    hold_reason: str = Field(..., min_length=3, max_length=255, description="Diagnostic test or review reason")


class TokenCancelRequest(BaseModel):
    """Payload to cancel an active or reserved queue token."""
    cancellation_reason: str = Field(..., min_length=3, max_length=255, description="Mandatory reason for cancellation")


class QueuePauseRequest(BaseModel):
    """Payload to pause a doctor's active queue."""
    paused_reason: str = Field(..., min_length=3, max_length=255, description="e.g. Doctor procedure, break, or emergency")


class QueuePolicyUpdate(BaseModel):
    """Payload to configure clinic queue ordering and skipped return policies."""
    default_queue_ordering_policy: Optional[QueueOrderingPolicy] = None
    skipped_patient_return_policy: Optional[SkippedReturnPolicy] = None


# ---------------------------------------------------------------------------
# Response Schemas
# ---------------------------------------------------------------------------

class QueueTokenResponse(BaseModel):
    """Detailed token model for Doctor Portal and Reception Desk."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    token_sequence_id: str
    clinic_id: str
    doctor_id: str
    doctor_name: str
    doctor_specialty: Optional[str] = None
    room_number: Optional[str] = None
    patient_id: str
    patient_name: str
    patient_uhid: str
    patient_phone: str
    appointment_id: Optional[str] = None
    scheduled_slot_time: Optional[str] = None
    token_number: int
    display_token: str
    source: str
    is_arrived: bool
    status: str
    is_priority: bool
    priority_reason: Optional[str] = None
    call_count: int = 0
    checked_in_at: Optional[datetime] = None
    called_at: Optional[datetime] = None
    consultation_start_at: Optional[datetime] = None
    consultation_end_at: Optional[datetime] = None
    skipped_at: Optional[datetime] = None
    skip_reason: Optional[str] = None
    returned_at: Optional[datetime] = None
    estimated_wait_minutes: int = 0
    created_at: datetime


TokenResponse = QueueTokenResponse


class TVDisplayTokenItem(BaseModel):
    """Public token representation with strict PHI masking (Rule 11)."""
    model_config = ConfigDict(from_attributes=True)

    token_number: int
    display_token: str
    patient_name_masked: Optional[str] = None  # e.g., "P*** K***" or None when masked initials disabled
    status: str
    is_priority: bool
    call_count: int


class TVDisplayDoctorQueue(BaseModel):
    """Single doctor queue partition for public TV split-grid display."""
    doctor_id: str
    doctor_name: str
    specialty: str
    room_number: str
    status: str  # AVAILABLE, IN_CONSULTATION, ON_BREAK, OFF_DUTY
    is_paused: bool
    paused_reason: Optional[str] = None
    current_serving: Optional[TVDisplayTokenItem] = None
    waiting_count: int
    next_tokens: List[TVDisplayTokenItem]
    skipped_tokens: List[TVDisplayTokenItem]


class TVDisplaySnapshot(BaseModel):
    """Authoritative TV display payload delivered upon connection and broadcast."""
    clinic_id: str
    clinic_name: str
    sequence_date: str
    timestamp: datetime
    screen_code: Optional[str] = None
    display_name: Optional[str] = None
    layout_mode: str = "MULTI_COLUMN"
    announcement_text: Optional[str] = None
    announcement_enabled: bool = False
    show_masked_patient_name: bool = True
    queues: List[TVDisplayDoctorQueue]
    last_called_token: Optional[Dict[str, Any]] = None


class DoctorQueueSnapshot(BaseModel):
    """Comprehensive real-time queue view for a specific doctor's cabin desk."""
    doctor_id: str
    doctor_name: str
    cabin_number: str
    sequence_date: str
    is_paused: bool
    paused_reason: Optional[str] = None
    ordering_policy: str
    current_serving: Optional[TokenResponse] = None
    waiting_queue: List[TokenResponse]
    on_hold_queue: List[TokenResponse]
    skipped_queue: List[TokenResponse]
    completed_count: int
    total_assigned_tokens: int


class QueuePolicyResponse(BaseModel):
    """Configured queue policies for the clinic."""
    clinic_id: str
    default_queue_ordering_policy: str
    skipped_patient_return_policy: str
    available_ordering_policies: List[str]
    available_return_policies: List[str]


class AnnouncementPayload(BaseModel):
    """Trilingual speech strings for TV chime and audio announcement."""
    en: str
    hi: str
    or_: str = Field(alias="or")


class QueueWebSocketMessage(BaseModel):
    """Standard typed envelope for WebSocket events (Rule 2.5)."""
    event: str
    clinic_id: str
    timestamp: datetime
    data: Dict[str, Any]


class PatientLiveQueueItem(BaseModel):
    """Privacy-safe live queue tracker entry strictly for the authenticated patient's own tokens."""
    token_id: str
    appointment_id: Optional[str] = None
    doctor_id: str
    doctor_name: str
    doctor_specialty: Optional[str] = None
    cabin_number: str
    display_token: str
    token_number: int
    token_status: str
    appointment_status: Optional[str] = None
    scheduled_slot_time: Optional[str] = None
    is_priority: bool = False
    is_arrived: bool = False
    current_serving_token: Optional[str] = None
    patients_ahead: int = 0
    estimated_wait_minutes: int = 0
    is_queue_paused: bool = False
    paused_reason: Optional[str] = None
    sequence_date: date


class WebSocketTicketRequest(BaseModel):
    """Request schema to obtain a short-lived single-use WebSocket ticket."""
    clinic_id: Optional[str] = Field(default=None, max_length=64)
    channel: str = Field(default="tv", pattern="^(tv|doctor|reception|patient|all)$")


class WebSocketTicketResponse(BaseModel):
    """Opaque single-use WebSocket upgrade ticket response (never contains JWTs)."""
    ticket: str
    expires_in_seconds: int
