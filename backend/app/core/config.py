"""
ClinicFlow Core Configuration Module
Loads configuration from environment variables / `.env` and validates strict
environment isolation rules across development, staging, and production.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any, List
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

# Locate and load optional root .env file (container/platform env vars take precedence)
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
BASE_DIR = BACKEND_DIR.parent
_explicit_env_file = os.getenv("CLINICFLOW_ENV_FILE")
if _explicit_env_file:
    load_dotenv(_explicit_env_file, override=False)
else:
    load_dotenv(BASE_DIR / ".env", override=False)

DEFAULT_DEV_SECRET_KEY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
VALID_ENVIRONMENTS = frozenset({"development", "staging", "production", "test"})
_FORBIDDEN_DEV_DB_PASSWORDS = ("clinicflow_secret", "changeme", "postgres123", "admin123")


def normalize_database_url(raw_url: str) -> str:
    """Normalizes managed PostgreSQL `postgres://` URIs to SQLAlchemy-compatible `postgresql://`."""
    cleaned = (raw_url or "").strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://") :]
    if cleaned.startswith("sqlite:///./"):
        db_filename = cleaned.replace("sqlite:///./", "")
        abs_db_path = (BACKEND_DIR / db_filename).as_posix()
        return f"sqlite:///{abs_db_path}"
    return cleaned


def _resolve_database_url() -> str:
    return normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///./clinicflow.db"))


class Settings(BaseModel):
    # Application & Clinic
    ENVIRONMENT: str = Field(default=os.getenv("ENVIRONMENT", "development"))
    DEBUG: bool = Field(default=os.getenv("DEBUG", "true").lower() == "true")
    LOG_LEVEL: str = Field(default=os.getenv("LOG_LEVEL", "INFO"))
    CLINIC_NAME: str = Field(default=os.getenv("CLINIC_NAME", "Kalinga Multi-Specialty Health Centre"))
    CLINIC_TIMEZONE: str = Field(default=os.getenv("CLINIC_TIMEZONE", "Asia/Kolkata"))
    APP_TITLE: str = Field(default=os.getenv("APP_TITLE", "ClinicFlow API"))
    APP_VERSION: str = Field(default=os.getenv("APP_VERSION", "1.0.0"))

    # Database
    DATABASE_URL: str = Field(default_factory=_resolve_database_url)
    DB_POOL_SIZE: int = Field(default=int(os.getenv("DB_POOL_SIZE", "10")))
    DB_MAX_OVERFLOW: int = Field(default=int(os.getenv("DB_MAX_OVERFLOW", "5")))
    DB_ECHO: bool = Field(default=os.getenv("DB_ECHO", "false").lower() == "true")

    # Security & Authentication
    SECRET_KEY: str = Field(default=os.getenv("SECRET_KEY", DEFAULT_DEV_SECRET_KEY))
    ALGORITHM: str = Field(default=os.getenv("ALGORITHM", "HS256"))
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    )

    # Cookie Configuration (Zero LocalStorage Rule, Host-Only & SameSite=Strict)
    COOKIE_SECURE: bool = Field(default=os.getenv("COOKIE_SECURE", "false").lower() == "true")
    COOKIE_SAMESITE: str = Field(default=os.getenv("COOKIE_SAMESITE", "strict"))
    COOKIE_DOMAIN: str = Field(default=os.getenv("COOKIE_DOMAIN", ""))

    # Networking & CORS
    BACKEND_HOST: str = Field(default=os.getenv("BACKEND_HOST", "127.0.0.1"))
    BACKEND_PORT: int = Field(default=int(os.getenv("BACKEND_PORT", "8000")))
    CORS_ORIGINS: List[str] = Field(
        default=[
            origin.strip().rstrip("/")
            for origin in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173",
            ).split(",")
            if origin.strip().rstrip("/")
        ]
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _normalize_cors_origins(cls, value: Any) -> List[str]:
        items = value.split(",") if isinstance(value, str) else list(value or [])
        return [str(origin).strip().rstrip("/") for origin in items if str(origin).strip().rstrip("/")]

    # Optional External Monitoring & Backups (never hardcoded)
    SENTRY_DSN: str = Field(default=os.getenv("SENTRY_DSN", ""))
    BACKUP_HMAC_KEY: str = Field(default=os.getenv("BACKUP_HMAC_KEY", ""))

    # Optional External Notification Provider Configuration (never hardcoded)
    SMS_PROVIDER: str = Field(default=os.getenv("SMS_PROVIDER", ""))
    SMS_API_KEY: str = Field(default=os.getenv("SMS_API_KEY", ""))
    SMS_SENDER_ID: str = Field(default=os.getenv("SMS_SENDER_ID", ""))

    EMAIL_PROVIDER: str = Field(default=os.getenv("EMAIL_PROVIDER", ""))
    EMAIL_FROM: str = Field(default=os.getenv("EMAIL_FROM", ""))
    SMTP_HOST: str = Field(default=os.getenv("SMTP_HOST", ""))
    SMTP_PORT: int = Field(default=int(os.getenv("SMTP_PORT", "587")))
    SMTP_USER: str = Field(default=os.getenv("SMTP_USER", ""))
    SMTP_PASSWORD: str = Field(default=os.getenv("SMTP_PASSWORD", ""))

    WHATSAPP_PROVIDER: str = Field(default=os.getenv("WHATSAPP_PROVIDER", ""))
    WHATSAPP_ACCESS_TOKEN: str = Field(default=os.getenv("WHATSAPP_ACCESS_TOKEN", ""))
    WHATSAPP_PHONE_NUMBER_ID: str = Field(default=os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))


def validate_settings(cfg: Settings) -> List[str]:
    """
    Validate runtime security and environment invariants.
    Returns a list of fatal violations (empty list means valid).
    """
    errors: List[str] = []
    env = cfg.ENVIRONMENT.lower().strip()
    if env not in VALID_ENVIRONMENTS:
        errors.append(
            f"Unsupported ENVIRONMENT='{cfg.ENVIRONMENT}'. Allowed: {sorted(VALID_ENVIRONMENTS)}."
        )
        return errors

    if env in ("staging", "production"):
        if cfg.SECRET_KEY == DEFAULT_DEV_SECRET_KEY or len(cfg.SECRET_KEY.strip()) < 32:
            errors.append(
                "SECRET_KEY must be a non-default high-entropy string (>= 32 chars) in staging/production."
            )
        if not cfg.COOKIE_SECURE:
            errors.append("COOKIE_SECURE must be true (HTTPS enforced) in staging/production.")
        if cfg.COOKIE_SAMESITE.lower() != "strict":
            errors.append("COOKIE_SAMESITE must be 'strict' in staging/production.")
        cookie_domain = (cfg.COOKIE_DOMAIN or "").strip().lower()
        if cookie_domain and ("://" in cookie_domain or "/" in cookie_domain or ":" in cookie_domain):
            errors.append("COOKIE_DOMAIN must be a hostname without protocol, port, or path (leave empty for host-only cookies).")
        if cfg.ACCESS_TOKEN_EXPIRE_MINUTES > 15:
            errors.append("ACCESS_TOKEN_EXPIRE_MINUTES must not exceed 15 minutes per security policy.")
        if cfg.DATABASE_URL.startswith("sqlite"):
            errors.append("SQLite DATABASE_URL is prohibited in staging/production; configure PostgreSQL.")
        if any(weak in cfg.DATABASE_URL for weak in _FORBIDDEN_DEV_DB_PASSWORDS):
            errors.append("Development database credentials are prohibited in staging/production DATABASE_URL.")
        if "asyncpg" in cfg.DATABASE_URL:
            errors.append("Use synchronous PostgreSQL driver (postgresql://) matching SQLAlchemy engine config.")

    if env == "production":
        if cfg.DEBUG:
            errors.append("DEBUG must be false in production.")
        if cfg.DB_ECHO:
            errors.append("DB_ECHO must be false in production to avoid SQL/parameter logging.")
        if not cfg.CORS_ORIGINS or any("*" in o or not o.startswith("https://") for o in cfg.CORS_ORIGINS):
            errors.append("CORS_ORIGINS must specify explicit https:// origins only in production.")

    return errors


# Global singleton settings instance
settings = Settings()

_startup_errors = validate_settings(settings)
if _startup_errors:
    raise RuntimeError(
        "CRITICAL CONFIGURATION ERROR:\n - " + "\n - ".join(_startup_errors)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate ClinicFlow runtime configuration.")
    parser.add_argument("--validate", action="store_true", help="Exit 0 if current config passes checks.")
    _args = parser.parse_args()
    print(f"[CONFIG OK] environment={settings.ENVIRONMENT} clinic='{settings.CLINIC_NAME}'")
