"""
Production Readiness Verification Tests.
Tests multi-environment configuration validation, unhandled 500 error sanitization
with X-Request-ID tracing, and safe first-owner account provisioning without
default/development credentials.
"""

from pathlib import Path
import uuid

from fastapi import APIRouter
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import DEFAULT_DEV_SECRET_KEY, Settings, validate_settings
from app.core.security import verify_password
from app.database.base import Base
import app.models  # noqa: F401
from app.models.audit import AuditLog
from app.models.auth import User
from app.models.clinic import Clinic
from scripts.provision_owner import provision_first_owner, validate_owner_password


def _valid_prod_settings(**overrides) -> Settings:
    base = {
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "DB_ECHO": False,
        "DATABASE_URL": "postgresql://clinicflow_prod_svc:UltraStrongProdPass#9988@db:5432/clinicflow_prod",
        "SECRET_KEY": "a" * 64,
        "ACCESS_TOKEN_EXPIRE_MINUTES": 15,
        "REFRESH_TOKEN_EXPIRE_DAYS": 7,
        "COOKIE_SECURE": True,
        "COOKIE_SAMESITE": "strict",
        "COOKIE_DOMAIN": "clinic.example.com",
        "CORS_ORIGINS": ["https://clinic.example.com"],
    }
    base.update(overrides)
    return Settings(**base)


def test_environment_validation_enforces_staging_and_production_rules() -> None:
    """Reject insecure secrets, SQLite, HTTP cookies/CORS, or DEBUG in production."""
    assert validate_settings(_valid_prod_settings()) == []
    assert (
        validate_settings(
            _valid_prod_settings(
                ENVIRONMENT="staging",
                CORS_ORIGINS=["https://staging.example.com"],
            )
        )
        == []
    )
    assert validate_settings(Settings(ENVIRONMENT="development")) == []

    # Invalid environment name
    assert validate_settings(Settings(ENVIRONMENT="qa_unknown"))

    # Default or short SECRET_KEY blocked in production/staging
    assert any("SECRET_KEY" in e for e in validate_settings(_valid_prod_settings(SECRET_KEY=DEFAULT_DEV_SECRET_KEY)))
    assert any("SECRET_KEY" in e for e in validate_settings(_valid_prod_settings(SECRET_KEY="short-secret")))

    # Cookie & HTTPS security rules
    assert any("COOKIE_SECURE" in e for e in validate_settings(_valid_prod_settings(COOKIE_SECURE=False)))
    assert any("COOKIE_SAMESITE" in e for e in validate_settings(_valid_prod_settings(COOKIE_SAMESITE="lax")))
    assert any("ACCESS_TOKEN_EXPIRE_MINUTES" in e for e in validate_settings(_valid_prod_settings(ACCESS_TOKEN_EXPIRE_MINUTES=30)))

    # Database & Debug safety rules
    assert any("SQLite" in e for e in validate_settings(_valid_prod_settings(DATABASE_URL="sqlite:///./clinicflow.db")))
    assert any(
        "credentials" in e
        for e in validate_settings(
            _valid_prod_settings(DATABASE_URL="postgresql://clinicflow_admin:clinicflow_secret@db:5432/prod")
        )
    )
    assert any(
        "synchronous PostgreSQL driver" in e
        for e in validate_settings(_valid_prod_settings(DATABASE_URL="postgresql+asyncpg://u:Strong#12@db:5432/p"))
    )
    assert any("DEBUG" in e for e in validate_settings(_valid_prod_settings(DEBUG=True)))
    assert any("DB_ECHO" in e for e in validate_settings(_valid_prod_settings(DB_ECHO=True)))
    assert any("CORS_ORIGINS" in e for e in validate_settings(_valid_prod_settings(CORS_ORIGINS=["http://clinic.example.com"])))
    assert any("CORS_ORIGINS" in e for e in validate_settings(_valid_prod_settings(CORS_ORIGINS=["*"])))


def test_first_owner_provisioning_and_duplicate_protection(tmp_path: Path) -> None:
    """First-owner provisioning blocks weak/dev passwords, initializes clinic atomically, and blocks overwrite."""
    # Reject development or weak passwords
    for weak in ("ClinicFlow@2026", "short1!", "alllowercase12!", "NoSpecialChar123"):
        with pytest.raises(ValueError):
            validate_owner_password(weak)

    db_file = tmp_path / "prod_bootstrap.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        strong_pw = "KalingaProd#Owner2026!"
        res = provision_first_owner(
            db,
            clinic_name="Kalinga Production Clinic",
            clinic_reg_no="OD-PROD-2026-001",
            clinic_phone="+916742500999",
            clinic_address="Plot 10, Saheed Nagar, Bhubaneswar",
            owner_name="Dr. Initial Production Owner",
            owner_phone="+919900112233",
            owner_email="owner.prod@clinic.example.com",
            owner_password=strong_pw,
        )
        assert res.role == "OWNER"
        assert res.owner_phone == "+919900112233"

        user = db.query(User).filter(User.id == res.owner_user_id).first()
        assert user is not None
        assert user.hashed_password != strong_pw
        assert verify_password(strong_pw, user.hashed_password)

        clinic = db.query(Clinic).filter(Clinic.id == res.clinic_id).first()
        assert clinic is not None and clinic.settings is not None

        audit = db.query(AuditLog).filter(AuditLog.action == "INITIAL_OWNER_PROVISIONED").first()
        assert audit is not None

        # Running again for the same clinic must refuse overwrite
        with pytest.raises(RuntimeError, match="already has a provisioned OWNER"):
            provision_first_owner(
                db,
                clinic_name="Kalinga Production Clinic",
                clinic_reg_no="OD-PROD-2026-001",
                clinic_phone="+916742500999",
                clinic_address="Plot 10, Saheed Nagar, Bhubaneswar",
                owner_name="Second Attempt",
                owner_phone="+919900998877",
                owner_email="owner2.prod@clinic.example.com",
                owner_password="AnotherStrong#Pass2026!",
            )
    finally:
        db.close()
        engine.dispose()


def _run_coro(coro):
    """Drive an async coroutine to completion without spawning a Windows socketpair event loop."""
    try:
        while True:
            coro.send(None)
    except StopIteration as exc:
        return exc.value


def test_unhandled_500_sanitization_and_request_id() -> None:
    """Unhandled exceptions never leak stack traces or internal secrets to API responses."""
    from starlette.requests import Request
    from app.main import unhandled_exception_handler

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/internal-boom",
        "headers": [],
        "query_string": b"",
        "client": ("127.0.0.1", 50000),
    }
    req = Request(scope)
    req.state.request_id = f"req-{uuid.uuid4().hex[:8]}"

    res = _run_coro(
        unhandled_exception_handler(req, RuntimeError("SECRET_INTERNAL_SQL_STATE_PASSWORD=xyz"))
    )

    assert res.status_code == 500
    body_text = res.body.decode("utf-8")
    assert "SECRET_INTERNAL_SQL_STATE" not in body_text
    assert "INTERNAL_SERVER_ERROR" in body_text
    assert req.state.request_id in body_text
