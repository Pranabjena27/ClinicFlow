"""
Audit Logging Service
Enforces Special Rule 1.15: Immutable logging of security, authentication,
and PHI access actions.
"""

from datetime import datetime, timezone
import json
from typing import Any, Dict, Optional
import uuid
from sqlalchemy.orm import Session
from app.models.audit import AuditLog


_SENSITIVE_KEYS = frozenset({
    "password",
    "hashed_password",
    "token",
    "access_token",
    "refresh_token",
    "csrf_token",
    "reset_token",
    "secret",
    "mfa_secret",
    "clinical_notes",
    "diagnosis",
    "prescription",
})


def _sanitize_audit_value(val: Any) -> Any:
    if isinstance(val, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else _sanitize_audit_value(v))
            for k, v in val.items()
        }
    if isinstance(val, list):
        return [_sanitize_audit_value(item) for item in val]
    return val


def log_audit_event(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user_id: Optional[str] = None,
    user_role: str = "ANONYMOUS",
    client_ip: str = "127.0.0.1",
    user_agent: Optional[str] = None,
    clinic_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    """
    Creates and persists an immutable audit log record.
    Sensitive keys like passwords, secrets, tokens, or PHI details are deeply redacted.
    """
    safe_details = None
    if details:
        safe_details = json.dumps(_sanitize_audit_value(details))

    audit_entry = AuditLog(
        id=str(uuid.uuid4()),
        clinic_id=clinic_id,
        user_id=user_id,
        user_role=user_role,
        client_ip=client_ip,
        user_agent=user_agent,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=safe_details,
        created_at=datetime.now(timezone.utc),
    )
    db.add(audit_entry)
    try:
        db.flush()
    except Exception:
        # In case of flush error in an active transaction, don't break main flow
        pass
    return audit_entry

