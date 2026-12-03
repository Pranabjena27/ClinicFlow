"""
Short-Lived Single-Use WebSocket Ticket Store

Enables cross-origin WebSocket upgrades (e.g. browser on Vercel -> WSS on Render)
when authentication cookies are strictly host-only on the frontend origin.
Tickets are opaque random strings (never JWTs or access tokens), short-lived (30s),
bound to (user_id, clinic_id, role, channel), and atomically consumed on first use.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import secrets
import threading
from typing import Dict, Optional


@dataclass(frozen=True)
class WebSocketTicketPayload:
    """Verified identity & authorization binding for a single WebSocket upgrade."""

    user_id: str
    clinic_id: str
    role: str
    channel: str
    expires_at: datetime


class SingleUseWebSocketTicketStore:
    """Thread-safe in-memory single-use ticket store for single-worker ASGI WebSockets."""

    def __init__(self, ttl_seconds: int = 30, max_pending: int = 2000) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_pending = max_pending
        self._lock = threading.Lock()
        self._tickets: Dict[str, WebSocketTicketPayload] = {}

    @property
    def ttl_seconds(self) -> int:
        return self._ttl_seconds

    def issue(self, *, user_id: str, clinic_id: str, role: str, channel: str) -> str:
        """Creates and stores a random opaque 30s single-use WebSocket ticket."""
        now = datetime.now(timezone.utc)
        ticket = secrets.token_urlsafe(32)
        payload = WebSocketTicketPayload(
            user_id=user_id,
            clinic_id=clinic_id,
            role=role,
            channel=channel,
            expires_at=now + timedelta(seconds=self._ttl_seconds),
        )
        with self._lock:
            self._prune_expired_locked(now)
            if len(self._tickets) >= self._max_pending:
                oldest_key = next(iter(self._tickets))
                del self._tickets[oldest_key]
            self._tickets[ticket] = payload
        return ticket

    def consume(
        self,
        ticket: str,
        *,
        channel: str,
        clinic_id: Optional[str],
    ) -> Optional[WebSocketTicketPayload]:
        """Atomically consumes a ticket on first attempt and enforces TTL/channel/clinic bindings."""
        cleaned = (ticket or "").strip()
        if not cleaned:
            return None
        now = datetime.now(timezone.utc)
        with self._lock:
            self._prune_expired_locked(now)
            payload = self._tickets.pop(cleaned, None)
        if not payload or payload.expires_at < now:
            return None
        if payload.channel != channel:
            return None
        if clinic_id and payload.role != "SYSTEM_ADMIN" and clinic_id != payload.clinic_id:
            return None
        return payload

    def _prune_expired_locked(self, now: datetime) -> None:
        expired = [k for k, v in self._tickets.items() if v.expires_at < now]
        for key in expired:
            del self._tickets[key]

    def clear(self) -> None:
        """Clears all pending tickets (for tests or shutdown cleanup)."""
        with self._lock:
            self._tickets.clear()


ws_ticket_store = SingleUseWebSocketTicketStore()
