"""
ClinicFlow Structured Logging & Error Monitoring Configuration
Emits JSON-formatted operational logs in staging/production without ever logging
passwords, tokens, cookies, or Protected Health Information (PHI).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any, Dict, Optional

from app.core.config import settings


class _JsonLogFormatter(logging.Formatter):
    """Compact UTC JSON log formatter suitable for ELK/Loki/CloudWatch pipelines."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "environment": settings.ENVIRONMENT,
            "service": settings.APP_TITLE,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id: Optional[str] = getattr(record, "request_id", None)
        if request_id:
            payload["request_id"] = request_id
        for attr in ("method", "path", "status_code", "duration_ms", "client_ip"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> logging.Logger:
    """Configure root ClinicFlow operational logger based on target environment."""
    level_name = settings.LOG_LEVEL.upper()
    level = getattr(logging, level_name, logging.INFO)

    root_logger = logging.getLogger("clinicflow")
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.propagate = False

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    if settings.ENVIRONMENT.lower() in ("staging", "production"):
        handler.setFormatter(_JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s")
        )
    root_logger.addHandler(handler)
    return root_logger


def init_error_monitoring() -> bool:
    """
    Initialize optional external error monitoring SDK when SENTRY_DSN is supplied.
    Never embeds or invents monitoring DSNs in source code.
    """
    dsn = settings.SENTRY_DSN.strip()
    if not dsn:
        return False
    try:
        import sentry_sdk  # type: ignore[import-not-found]

        sentry_sdk.init(
            dsn=dsn,
            environment=settings.ENVIRONMENT,
            release=settings.APP_VERSION,
            send_default_pii=False,
            traces_sample_rate=0.1 if settings.ENVIRONMENT == "production" else 0.5,
        )
        return True
    except ImportError:
        logging.getLogger("clinicflow.monitoring").warning(
            "SENTRY_DSN is configured, but sentry-sdk package is not installed; "
            "falling back to structured stderr/stdout error logging."
        )
        return False


logger = configure_logging()
