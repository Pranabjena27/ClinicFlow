"""
Queue Management & Real-Time Token Generation API Endpoints
Implements REST and WebSocket interfaces adhering to Rules 2.4, 2.5, 9, 11, 13, 14, and 15.
"""

from datetime import date, datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_current_user, require_roles, validate_csrf
from app.core.config import settings
from app.core.exceptions import ForbiddenException
from app.core.security import decode_token
from app.database.session import get_db, SessionLocal
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.queue import Token
from app.models.user import User
from app.schemas.common import UnifiedResponse
from app.schemas.queue import (
    DoctorQueueSnapshot,
    PatientLiveQueueItem,
    QueuePauseRequest,
    QueuePolicyResponse,
    QueuePolicyUpdate,
    QueueTokenResponse,
    TokenCancelRequest,
    TokenHoldRequest,
    TokenPriorityUpdate,
    TokenReturnRequest,
    TokenSkipRequest,
    TVDisplaySnapshot,
    WalkInTokenCreate,
    WebSocketTicketRequest,
    WebSocketTicketResponse,
)
from app.services.queue_service import QueueService
from app.websocket.manager import ws_manager
from app.websocket.tickets import ws_ticket_store

router = APIRouter(prefix="/queues", tags=["Queue Management Engine"])


def _resolve_clinic_id(db: Session, current_user: Optional[User] = None, clinic_id_param: Optional[str] = None) -> str:
    """Helper to resolve clinic_id strictly within authenticated user's clinic boundary."""
    if clinic_id_param:
        if current_user and current_user.role != "SYSTEM_ADMIN" and current_user.clinic_id != clinic_id_param:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-clinic queue access is forbidden.",
            )
        return clinic_id_param
    if current_user and getattr(current_user, "clinic_id", None):
        return current_user.clinic_id
    clinic = db.query(Clinic).filter(Clinic.is_active == True).first()
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active clinic registered.")
    return clinic.id


def _verify_doctor_queue_access(db: Session, doctor_id: str, current_user: User) -> None:
    """
    Enforces strict doctor queue & clinic isolation:
    A doctor may only view and operate their own queue unless explicitly authorized
    as Clinic Owner, System Admin, Nurse, or Receptionist within the same clinic.
    """
    if current_user.role in ("PATIENT", "TV_DISPLAY"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Patients and public TV displays cannot access internal doctor queues.",
        )
    doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if doc and current_user.role != "SYSTEM_ADMIN" and doc.clinic_id != current_user.clinic_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-clinic doctor queue access is forbidden.",
        )
    if current_user.role == "DOCTOR":
        if not doc or doc.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctors may only view or manage their own queue unless explicitly authorized.",
            )


def _verify_token_queue_access(db: Session, token_id: str, current_user: User) -> None:
    """Ensures staff/doctors only operate on tokens belonging to their clinic & permitted doctor queue."""
    tok = db.query(Token).filter(Token.id == token_id).first()
    if not tok:
        return
    if current_user.role != "SYSTEM_ADMIN" and tok.clinic_id != current_user.clinic_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-clinic queue token access is forbidden.",
        )
    if current_user.role == "DOCTOR":
        _verify_doctor_queue_access(db, tok.doctor_id, current_user)


# ---------------------------------------------------------------------------
# 1. Token Issuance & Walk-In
# ---------------------------------------------------------------------------

@router.post(
    "/token/walk-in",
    response_model=UnifiedResponse[QueueTokenResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Issue walk-in token with row-level counter locking",
)
def issue_walkin_token(
    payload: WalkInTokenCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["RECEPTIONIST", "DOCTOR", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    """
    Registers a walk-in patient directly into today's doctor queue:
    - Atomically increments doctor's monotonic sequence via SELECT ... FOR UPDATE.
    - Creates Appointment record (source=WALK_IN, status=CHECKED_IN).
    - Issues Token (is_arrived=True, status=WAITING).
    - Broadcasts real-time WebSocket event.
    """
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.issue_walkin_token(
        db=db,
        clinic_id=clinic_id,
        payload=payload,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Walk-in token #{token.display_token} successfully generated and checked into queue.",
    )


# ---------------------------------------------------------------------------
# 2. Queue Calling & Patient Flow Operations
# ---------------------------------------------------------------------------

@router.post(
    "/doctor/{doctor_id}/call-next",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Call next waiting patient according to queue ordering policy",
)
def call_next_patient(
    doctor_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    """
    Advances doctor's queue:
    - Picks next waiting patient ordered by policy (Emergency priority -> Slot time / FIFO).
    - Transitions token to CALLED and increments call count.
    - Emits trilingual speech announcement broadcast.
    """
    _verify_doctor_queue_access(db, doctor_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.call_next_patient(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor_id,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Token #{token.display_token} called to cabin.",
    )


@router.post(
    "/token/{token_id}/recall",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Re-call patient currently in CALLED status",
)
def recall_patient(
    token_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_token_queue_access(db, token_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.recall_patient(db=db, clinic_id=clinic_id, token_id=token_id, current_user=current_user)
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Reminder announcement broadcast for Token #{token.display_token} (Call #{token.call_count}).",
    )


@router.post(
    "/token/{token_id}/start",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Start clinical consultation session (IN_CONSULTATION)",
)
def start_consultation(
    token_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_token_queue_access(db, token_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.start_consultation(db=db, clinic_id=clinic_id, token_id=token_id, current_user=current_user)
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Consultation session active for Token #{token.display_token}.",
    )


@router.post(
    "/token/{token_id}/skip",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Skip unresponsive patient",
)
def skip_patient(
    token_id: str,
    payload: TokenSkipRequest = TokenSkipRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_token_queue_access(db, token_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.skip_patient(
        db=db,
        clinic_id=clinic_id,
        token_id=token_id,
        reason=payload.reason,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Token #{token.display_token} skipped.",
    )


@router.post(
    "/token/{token_id}/return",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Return skipped patient to waiting queue based on clinic policy",
)
def return_skipped_patient(
    token_id: str,
    payload: TokenReturnRequest = TokenReturnRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.return_skipped_patient(
        db=db,
        clinic_id=clinic_id,
        token_id=token_id,
        policy_override=payload.policy_override.value if payload.policy_override else None,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Skipped Token #{token.display_token} returned to active waiting queue.",
    )


@router.post(
    "/token/{token_id}/hold",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Put patient on hold for diagnostic lab/imaging investigations",
)
def hold_patient(
    token_id: str,
    payload: TokenHoldRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_token_queue_access(db, token_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.hold_patient(
        db=db,
        clinic_id=clinic_id,
        token_id=token_id,
        hold_reason=payload.hold_reason,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Token #{token.display_token} put on hold: {payload.hold_reason}",
    )


@router.post(
    "/token/{token_id}/complete",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Conclude consultation session and free cabin",
)
def complete_consultation(
    token_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_token_queue_access(db, token_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.complete_consultation(db=db, clinic_id=clinic_id, token_id=token_id, current_user=current_user)
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Consultation completed for Token #{token.display_token}. Cabin is now ready.",
    )


@router.post(
    "/token/{token_id}/no-show",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Mark patient as NO_SHOW",
)
def mark_no_show(
    token_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.mark_no_show(db=db, clinic_id=clinic_id, token_id=token_id, current_user=current_user)
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Token #{token.display_token} marked as NO-SHOW.",
    )


@router.post(
    "/token/{token_id}/cancel",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Cancel active or reserved queue token (number is never reused)",
)
def cancel_token(
    token_id: str,
    payload: TokenCancelRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.cancel_token(
        db=db,
        clinic_id=clinic_id,
        token_id=token_id,
        cancellation_reason=payload.cancellation_reason,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Token #{token.display_token} cancelled.",
    )


@router.post(
    "/token/{token_id}/priority",
    response_model=UnifiedResponse[QueueTokenResponse],
    summary="Set emergency or senior citizen priority with mandatory audit reason",
)
def set_token_priority(
    token_id: str,
    payload: TokenPriorityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["RECEPTIONIST", "DOCTOR", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    token = QueueService.set_token_priority(
        db=db,
        clinic_id=clinic_id,
        token_id=token_id,
        is_priority=payload.is_priority,
        priority_reason=payload.priority_reason,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data=QueueService._to_token_response(token),
        message=f"Priority updated for Token #{token.display_token}.",
    )


# ---------------------------------------------------------------------------
# 3. Queue Pause & Resume Operations
# ---------------------------------------------------------------------------

@router.post(
    "/doctor/{doctor_id}/pause",
    response_model=UnifiedResponse[dict],
    summary="Pause doctor's active daily queue",
)
def pause_queue(
    doctor_id: str,
    payload: QueuePauseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_doctor_queue_access(db, doctor_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    seq = QueueService.pause_queue(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor_id,
        paused_reason=payload.paused_reason,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data={"is_paused": seq.is_paused, "paused_reason": seq.paused_reason},
        message="Doctor queue paused successfully.",
    )


@router.post(
    "/doctor/{doctor_id}/resume",
    response_model=UnifiedResponse[dict],
    summary="Resume doctor's paused daily queue",
)
def resume_queue(
    doctor_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["DOCTOR", "RECEPTIONIST", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    _verify_doctor_queue_access(db, doctor_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    seq = QueueService.resume_queue(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor_id,
        current_user=current_user,
    )
    return UnifiedResponse(
        success=True,
        data={"is_paused": seq.is_paused},
        message="Doctor queue resumed successfully.",
    )


# ---------------------------------------------------------------------------
# 4. Snapshots & State Views
# ---------------------------------------------------------------------------

@router.get(
    "/my-status",
    response_model=UnifiedResponse[List[PatientLiveQueueItem]],
    summary="Patient-scoped live queue status tracker (Rule 11 zero-PHI)",
)
def get_my_queue_status(
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["PATIENT", "OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN"])),
):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    clinic_id = _resolve_clinic_id(db, current_user)
    items = QueueService.get_patient_live_queue_status(
        db=db, clinic_id=clinic_id, current_user=current_user
    )
    return UnifiedResponse(
        success=True,
        data=items,
        message="Live queue status retrieved.",
    )


@router.get(
    "/doctor/{doctor_id}",
    response_model=UnifiedResponse[DoctorQueueSnapshot],
    summary="Authoritative queue snapshot for specific doctor cabin desk",
)
def get_doctor_queue(
    doctor_id: str,
    date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _verify_doctor_queue_access(db, doctor_id, current_user)
    clinic_id = _resolve_clinic_id(db, current_user)
    snapshot = QueueService.get_doctor_queue_snapshot(
        db=db,
        clinic_id=clinic_id,
        doctor_id=doctor_id,
        target_date=date,
    )
    return UnifiedResponse(success=True, data=snapshot, message="Doctor queue retrieved.")


@router.get(
    "/today",
    response_model=UnifiedResponse[TVDisplaySnapshot],
    summary="Authoritative multi-doctor split-grid queue snapshot with PHI masking",
)
@router.get(
    "/tv-display",
    response_model=UnifiedResponse[TVDisplaySnapshot],
    summary="Waiting room TV display snapshot with strict PHI masking (Rule 11)",
)
def get_tv_display(
    clinic_id: Optional[str] = None,
    date: Optional[date] = None,
    screen_code: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(["TV_DISPLAY", "OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE"])
    ),
):
    resolved_cid = _resolve_clinic_id(db, current_user, clinic_id)
    snapshot = QueueService.get_tv_display_snapshot(
        db=db, clinic_id=resolved_cid, target_date=date, screen_code=screen_code
    )
    return UnifiedResponse(success=True, data=snapshot, message="Authoritative TV display snapshot retrieved.")


# ---------------------------------------------------------------------------
# 5. Clinic Queue Policy Management
# ---------------------------------------------------------------------------

@router.get(
    "/policy",
    response_model=UnifiedResponse[QueuePolicyResponse],
    summary="Retrieve clinic queue ordering and return policies",
)
def get_queue_policy(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    policy = QueueService.get_queue_policy(db=db, clinic_id=clinic_id)
    return UnifiedResponse(success=True, data=policy, message="Queue policy retrieved.")


@router.patch(
    "/policy",
    response_model=UnifiedResponse[QueuePolicyResponse],
    summary="Configure clinic queue ordering and return policies",
)
def update_queue_policy(
    payload: QueuePolicyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN", "OWNER"])),
):
    clinic_id = _resolve_clinic_id(db, current_user)
    updated = QueueService.update_queue_policy(
        db=db,
        clinic_id=clinic_id,
        payload=payload,
        current_user=current_user,
    )
    return UnifiedResponse(success=True, data=updated, message="Queue policies updated successfully.")


# ---------------------------------------------------------------------------
# 6. Real-Time WebSocket Channel
# ---------------------------------------------------------------------------

_WS_CHANNEL_ROLES = {
    "tv": {"TV_DISPLAY", "DOCTOR", "RECEPTIONIST", "NURSE", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN"},
    "doctor": {"DOCTOR", "NURSE", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN"},
    "reception": {"RECEPTIONIST", "DOCTOR", "NURSE", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN"},
    "all": {"DOCTOR", "RECEPTIONIST", "NURSE", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN"},
    "patient": {"PATIENT", "RECEPTIONIST", "DOCTOR", "NURSE", "OWNER", "CLINIC_OWNER", "SYSTEM_ADMIN", "ADMIN"},
}


@router.post("/ws-ticket", response_model=UnifiedResponse[WebSocketTicketResponse])
def issue_websocket_ticket(
    payload: WebSocketTicketRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _csrf: bool = Depends(validate_csrf),
):
    """
    Issues a short-lived (30s), single-use opaque WebSocket handshake ticket bound
    to the authenticated active user, clinic tenant, and permitted channel.
    """
    allowed_roles = _WS_CHANNEL_ROLES.get(payload.channel)
    if not allowed_roles or current_user.role not in allowed_roles:
        raise ForbiddenException(
            f"Role '{current_user.role}' is not permitted on WebSocket channel '{payload.channel}'."
        )

    requested_clinic_id = (payload.clinic_id or "").strip()
    if requested_clinic_id and requested_clinic_id != "default":
        if current_user.role != "SYSTEM_ADMIN" and requested_clinic_id != current_user.clinic_id:
            raise ForbiddenException("Cross-clinic WebSocket ticket request forbidden.")
        resolved_clinic_id = requested_clinic_id
    else:
        resolved_clinic_id = current_user.clinic_id

    ticket = ws_ticket_store.issue(
        user_id=current_user.id,
        clinic_id=resolved_clinic_id,
        role=current_user.role,
        channel=payload.channel,
    )
    return UnifiedResponse(
        success=True,
        message="Single-use WebSocket ticket issued.",
        data=WebSocketTicketResponse(
            ticket=ticket,
            expires_in_seconds=ws_ticket_store.ttl_seconds,
        ),
    )


@router.websocket("/ws")
async def queue_websocket_endpoint(
    websocket: WebSocket,
    clinic_id: Optional[str] = None,
    channel: str = "tv",
    screen_code: Optional[str] = None,
    ticket: Optional[str] = None,
):
    """
    Authenticated & Role-Authorized WebSocket channel (Rule 2.5 & Security Audit):
    - Authenticates via single-use opaque WebSocket ticket OR valid HttpOnly access_token cookie / Bearer token.
    - Re-verifies current active DB user status, role permissions, Origin, and clinic isolation (1008).
    - Immediately transmits complete authoritative non-PHI QUEUE_SNAPSHOT.
    """
    origin = (websocket.headers.get("origin") or "").strip().rstrip("/")
    if origin and settings.ENVIRONMENT.lower() in ("staging", "production"):
        allowed_origins = {o.strip().rstrip("/") for o in settings.CORS_ORIGINS}
        if origin not in allowed_origins:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Origin not permitted")
            return

    allowed_roles = _WS_CHANNEL_ROLES.get(channel)
    if not allowed_roles:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid WebSocket channel")
        return

    user_id: Optional[str] = None
    expected_role: Optional[str] = None
    bound_clinic_id: Optional[str] = None

    if ticket is not None:
        ticket_payload = ws_ticket_store.consume(ticket, channel=channel, clinic_id=clinic_id)
        if not ticket_payload:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired WebSocket ticket")
            return
        user_id = ticket_payload.user_id
        expected_role = ticket_payload.role
        bound_clinic_id = ticket_payload.clinic_id
    else:
        raw_token = websocket.cookies.get("access_token")
        if not raw_token:
            auth_header = websocket.headers.get("authorization")
            if auth_header and auth_header.startswith("Bearer "):
                raw_token = auth_header[7:].strip()

        payload = decode_token(raw_token) if raw_token else None
        if not payload or payload.get("type") != "access" or not payload.get("sub"):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication required")
            return
        user_id = str(payload["sub"])

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
        if not user or user.role not in allowed_roles:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Channel access forbidden")
            return

        if expected_role and user.role != expected_role:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="User role mismatch")
            return

        effective_clinic = clinic_id or bound_clinic_id
        if effective_clinic and user.role != "SYSTEM_ADMIN" and effective_clinic != user.clinic_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Cross-clinic access forbidden")
            return

        cid = effective_clinic or user.clinic_id
        snapshot = QueueService.get_tv_display_snapshot(db=db, clinic_id=cid, screen_code=screen_code)
    finally:
        db.close()

    await ws_manager.connect(websocket, clinic_id=cid, channel=channel)

    try:
        # 1. Transmit authoritative snapshot immediately upon connection
        await websocket.send_json({
            "event": "QUEUE_SNAPSHOT",
            "clinic_id": cid,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": snapshot.model_dump(mode="json"),
        })

        # 2. Heartbeat loop (Rule 2.5: response to PING/PONG)
        while True:
            data = await websocket.receive_text()
            if '"PING"' in data or data == "PING":
                await websocket.send_json({"type": "PONG"})
                continue
            if data == "PONG" or "PONG" in data:
                continue
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, clinic_id=cid, channel=channel)
    except Exception:
        ws_manager.disconnect(websocket, clinic_id=cid, channel=channel)
