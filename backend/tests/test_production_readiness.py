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

from app.core.config import DEFAULT_DEV_SECRET_KEY, Settings, normalize_database_url, validate_settings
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
    # Host-only cookies (empty COOKIE_DOMAIN) are valid in production; malformed URLs rejected
    assert validate_settings(_valid_prod_settings(COOKIE_DOMAIN="")) == []
    assert any("COOKIE_DOMAIN" in e for e in validate_settings(_valid_prod_settings(COOKIE_DOMAIN="https://clinic.example.com")))

    # CORS_ORIGINS normalization strips whitespace and trailing slashes
    normalized_cfg = _valid_prod_settings(CORS_ORIGINS=[" https://clinicflow.vercel.app/ "])
    assert normalized_cfg.CORS_ORIGINS == ["https://clinicflow.vercel.app"]
    assert validate_settings(normalized_cfg) == []
    csv_cfg = _valid_prod_settings(CORS_ORIGINS=" https://clinicflow.vercel.app/ , https://admin.example.com/ ")
    assert csv_cfg.CORS_ORIGINS == ["https://clinicflow.vercel.app", "https://admin.example.com"]


def test_production_lifespan_skips_create_all_seed_blocked_and_render_yaml(monkeypatch, tmp_path: Path) -> None:
    """Verify production lifespan skips create_all, seed_database aborts in staging/prod, and render.yaml runs migrations before uvicorn."""
    from unittest.mock import MagicMock
    from app.core.config import settings
    from app.database.base import Base
    from app.database.seed import seed_database
    import app.main as main_mod

    # 1. Seed script blocked in staging and production
    for env_name in ("staging", "production"):
        monkeypatch.setattr(settings, "ENVIRONMENT", env_name)
        with pytest.raises(RuntimeError, match="prohibited"):
            seed_database(MagicMock())

    # 2. Lifespan skips Base.metadata.create_all in production, runs it in development
    prod_db_file = tmp_path / "lifespan_probe.db"
    probe_engine = create_engine(f"sqlite:///{prod_db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=probe_engine)
    ProbeSession = sessionmaker(bind=probe_engine)

    create_calls: list[str] = []
    monkeypatch.setattr(Base.metadata, "create_all", lambda bind=None: create_calls.append("called"))
    monkeypatch.setattr(main_mod, "configure_logging", lambda: None)
    monkeypatch.setattr(main_mod, "init_error_monitoring", lambda: False)
    monkeypatch.setattr(main_mod, "configure_mappers", lambda: None)
    monkeypatch.setattr(main_mod.ws_manager, "set_event_loop", lambda _loop: None)

    import app.database.session as session_mod
    monkeypatch.setattr(session_mod, "SessionLocal", ProbeSession)

    async def _exercise_lifespan():
        async with main_mod.lifespan(main_mod.app):
            return None

    import asyncio
    monkeypatch.setattr(asyncio, "get_running_loop", lambda: None)
    try:
        monkeypatch.setattr(settings, "ENVIRONMENT", "production")
        _run_coro(_exercise_lifespan())
        assert create_calls == []

        monkeypatch.setattr(settings, "ENVIRONMENT", "development")
        _run_coro(_exercise_lifespan())
        assert create_calls == ["called"]
    finally:
        probe_engine.dispose()

    # 3. render.yaml keeps pip install in buildCommand and chains validate + alembic upgrade head before uvicorn
    render_yaml_text = (Path(__file__).resolve().parent.parent.parent / "render.yaml").read_text(encoding="utf-8")
    assert "buildCommand: pip install -r requirements.txt\n" in render_yaml_text
    assert "python -m app.core.config --validate && python -m alembic upgrade head && uvicorn app.main:app" in render_yaml_text
    assert "--forwarded-allow-ips='*'" in render_yaml_text
    assert "--workers 1" in render_yaml_text


def test_database_url_normalization_and_host_only_cookie_csrf_ws_ticket_security(monkeypatch, tmp_path: Path) -> None:
    """
    Verify:
    1. postgres:// -> postgresql:// normalization (preserving ?sslmode=require).
    2. Host-only cookies (no Domain=) with HttpOnly/Secure/SameSite=Strict & logout cleanup.
    3. CSRF + CORS headers preserved on 403/Origin rejections across Vercel proxy.
    4. Short-lived single-use opaque WebSocket tickets: user status/permission validation,
       single-use consumption, expiration, cross-clinic/channel rejection, and Origin check.
    """
    assert (
        normalize_database_url("postgres://svc_user:Strong#9988@dpg-xyz.oregon-postgres.render.com:5432/clinicdb?sslmode=require")
        == "postgresql://svc_user:Strong#9988@dpg-xyz.oregon-postgres.render.com:5432/clinicdb?sslmode=require"
    )

    from datetime import timedelta
    from fastapi import FastAPI, Response
    from fastapi.middleware.cors import CORSMiddleware
    from app.api.v1.endpoints.auth import _clear_auth_cookies, _set_auth_cookies
    from app.api.v1.endpoints.queues import issue_websocket_ticket, queue_websocket_endpoint
    from app.core.config import settings
    from app.core.exceptions import ForbiddenException
    from app.main import SecurityHeadersAndCSRFMiddleware, app as real_app
    from app.schemas.queue import TVDisplaySnapshot, WebSocketTicketRequest
    from app.services.queue_service import QueueService
    from app.websocket.tickets import SingleUseWebSocketTicketStore, ws_ticket_store

    # Confirm CORSMiddleware is the outermost middleware on production FastAPI app
    assert real_app.user_middleware[0].cls is CORSMiddleware
    assert real_app.user_middleware[1].cls is SecurityHeadersAndCSRFMiddleware

    # 2. Verify host-only cookies (zero Domain attribute) with SameSite=Strict & Secure
    monkeypatch.setattr(settings, "COOKIE_DOMAIN", "")
    monkeypatch.setattr(settings, "COOKIE_SECURE", True)
    monkeypatch.setattr(settings, "COOKIE_SAMESITE", "strict")

    set_res = Response()
    _set_auth_cookies(set_res, "acc-tok", "ref-tok", "csrf-tok")
    set_headers = [v.decode("latin-1") for k, v in set_res.raw_headers if k == b"set-cookie"]
    acc_hdr = next(h for h in set_headers if h.startswith("access_token="))
    ref_hdr = next(h for h in set_headers if h.startswith("refresh_token="))
    csrf_hdr = next(h for h in set_headers if h.startswith("csrf_token="))

    for hdr in (acc_hdr, ref_hdr, csrf_hdr):
        assert "domain=" not in hdr.lower()
        assert "samesite=strict" in hdr.lower()
        assert "secure" in hdr.lower()
    assert "httponly" in acc_hdr.lower() and "path=/" in acc_hdr.lower()
    assert "httponly" in ref_hdr.lower() and "path=/api/v1/auth" in ref_hdr.lower()
    assert "httponly" not in csrf_hdr.lower() and "path=/" in csrf_hdr.lower()

    clr_res = Response()
    _clear_auth_cookies(clr_res)
    clr_headers = [v.decode("latin-1") for k, v in clr_res.raw_headers if k == b"set-cookie"]
    assert len(clr_headers) == 3
    for hdr in clr_headers:
        assert "domain=" not in hdr.lower()

    # 3. Verify CSRF + Origin + CORS headers via ASGI app (simulating Vercel proxy Origin)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "CORS_ORIGINS", ["https://clinicflow.vercel.app"])

    probe_app = FastAPI()

    @probe_app.get("/api/v1/health")
    async def _probe_health():
        return {"ok": True}

    @probe_app.post("/api/v1/auth/logout")
    async def _probe_logout():
        return {"logged_out": True}

    probe_app.add_middleware(SecurityHeadersAndCSRFMiddleware)
    probe_app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://clinicflow.vercel.app"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Requested-With", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    def _call_asgi(asgi_app, method: str, path: str, headers: list[tuple[bytes, bytes]]) -> tuple[int, dict[str, str], bytes]:
        captured: dict[str, object] = {"status": 500, "headers": {}, "body": bytearray()}

        async def _receive():
            return {"type": "http.request", "body": b"{}", "more_body": False}

        async def _send(message):
            if message["type"] == "http.response.start":
                captured["status"] = message["status"]
                captured["headers"] = {
                    k.decode("latin-1").lower(): v.decode("latin-1")
                    for k, v in message.get("headers", [])
                }
            elif message["type"] == "http.response.body":
                captured["body"].extend(message.get("body", b""))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "path": path,
            "raw_path": path.encode("latin-1"),
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 50000),
            "server": ("clinicflow-api.onrender.com", 443),
            "scheme": "https",
        }
        _run_coro(asgi_app(scope, _receive, _send))
        return int(captured["status"]), dict(captured["headers"]), bytes(captured["body"])

    st_ok, hdr_ok, _ = _call_asgi(probe_app, "GET", "/api/v1/health", [(b"origin", b"https://clinicflow.vercel.app")])
    assert st_ok == 200
    assert hdr_ok.get("access-control-allow-origin") == "https://clinicflow.vercel.app"
    assert hdr_ok.get("access-control-allow-credentials") == "true"

    st_csrf, hdr_csrf, _ = _call_asgi(
        probe_app,
        "POST",
        "/api/v1/auth/logout",
        [
            (b"origin", b"https://clinicflow.vercel.app"),
            (b"cookie", b"access_token=dummy-access-token"),
        ],
    )
    assert st_csrf == 403
    assert hdr_csrf.get("access-control-allow-origin") == "https://clinicflow.vercel.app"

    st_valid, _, _ = _call_asgi(
        probe_app,
        "POST",
        "/api/v1/auth/logout",
        [
            (b"origin", b"https://clinicflow.vercel.app"),
            (b"cookie", b"access_token=dummy-access-token; csrf_token=tok-123"),
            (b"x-csrf-token", b"tok-123"),
        ],
    )
    assert st_valid == 200

    st_bad, _, _ = _call_asgi(probe_app, "POST", "/api/v1/auth/logout", [(b"origin", b"https://evil.vercel.app")])
    assert st_bad == 403

    # 4. Single-use WebSocket ticket issuance, TTL expiry, permission/active-user checks, and replay block
    from app.api.v1.endpoints import queues as queues_mod

    db_file = tmp_path / "ws_ticket_test.db"
    test_engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(bind=test_engine)
    db = TestSession()
    ws_ticket_store.clear()
    try:
        clinic = Clinic(
            id="clinic-ws-1",
            name="WS Test Clinic",
            registration_number="OD-WS-01",
            phone="+916740000001",
            email="ws-clinic@clinic.example.com",
            address="Bhubaneswar",
            timezone="Asia/Kolkata",
        )
        doc_user = User(
            id="user-ws-doc",
            clinic_id=clinic.id,
            phone="+919900000011",
            email="doc.ws@clinic.example.com",
            hashed_password="x",
            full_name="Dr. WS Test",
            role="DOCTOR",
            is_active=True,
        )
        patient_user = User(
            id="user-ws-pat",
            clinic_id=clinic.id,
            phone="+919900000012",
            email="pat.ws@clinic.example.com",
            hashed_password="x",
            full_name="Patient WS",
            role="PATIENT",
            is_active=True,
        )
        db.add_all([clinic, doc_user, patient_user])
        db.commit()

        # Patient cannot issue a doctor channel ticket
        with pytest.raises(ForbiddenException):
            issue_websocket_ticket(
                payload=WebSocketTicketRequest(clinic_id=clinic.id, channel="doctor"),
                db=db,
                current_user=patient_user,
                _csrf=True,
            )

        # Cross-clinic ticket issuance blocked
        with pytest.raises(ForbiddenException):
            issue_websocket_ticket(
                payload=WebSocketTicketRequest(clinic_id="other-clinic", channel="doctor"),
                db=db,
                current_user=doc_user,
                _csrf=True,
            )

        issued = issue_websocket_ticket(
            payload=WebSocketTicketRequest(clinic_id=clinic.id, channel="doctor"),
            db=db,
            current_user=doc_user,
            _csrf=True,
        )
        raw_ticket = issued.data.ticket
        assert raw_ticket and "eyJ" not in raw_ticket  # Opaque random ticket, never a JWT
        assert issued.data.expires_in_seconds == 30

        # Expired ticket fails consumption
        exp_store = SingleUseWebSocketTicketStore(ttl_seconds=-1)
        exp_tok = exp_store.issue(user_id=doc_user.id, clinic_id=clinic.id, role="DOCTOR", channel="doctor")
        assert exp_store.consume(exp_tok, channel="doctor", clinic_id=clinic.id) is None

        # Monkeypatch SessionLocal & TV snapshot for direct WebSocket verification
        monkeypatch.setattr(queues_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(
            QueueService,
            "get_tv_display_snapshot",
            lambda **kwargs: TVDisplaySnapshot(
                clinic_id=clinic.id,
                clinic_name=clinic.name,
                sequence_date="2026-12-03",
                timestamp="2026-12-03T07:00:00Z",
                queues=[],
            ),
        )

        from fastapi import WebSocketDisconnect

        class _MockWS:
            def __init__(self, origin: str):
                self.headers = {"origin": origin}
                self.cookies = {}
                self.accepted = False
                self.closed_code = None
                self.sent_frames: list[dict] = []

            async def accept(self) -> None:
                self.accepted = True

            async def close(self, code: int = 1000, reason: str = "") -> None:
                self.closed_code = code

            async def send_json(self, data: dict) -> None:
                self.sent_frames.append(data)

            async def receive_text(self) -> str:
                raise WebSocketDisconnect(code=1000)

        # Wrong Origin rejected with 1008
        ws_bad_origin = _MockWS("https://evil.vercel.app")
        _run_coro(queue_websocket_endpoint(websocket=ws_bad_origin, clinic_id=clinic.id, channel="doctor", ticket=raw_ticket))
        assert ws_bad_origin.closed_code == 1008

        # Valid Origin + single-use ticket connects cleanly and sends QUEUE_SNAPSHOT
        ws_ok = _MockWS("https://clinicflow.vercel.app")
        _run_coro(queue_websocket_endpoint(websocket=ws_ok, clinic_id=clinic.id, channel="doctor", ticket=raw_ticket))
        assert ws_ok.accepted is True
        assert ws_ok.sent_frames and ws_ok.sent_frames[0]["event"] == "QUEUE_SNAPSHOT"

        # Replay of consumed ticket fails immediately with 1008
        ws_replay = _MockWS("https://clinicflow.vercel.app")
        _run_coro(queue_websocket_endpoint(websocket=ws_replay, clinic_id=clinic.id, channel="doctor", ticket=raw_ticket))
        assert ws_replay.closed_code == 1008

        # Ticket issued while active is rejected at WebSocket connect if user is deactivated afterwards
        issued2 = issue_websocket_ticket(
            payload=WebSocketTicketRequest(clinic_id=clinic.id, channel="doctor"),
            db=db,
            current_user=doc_user,
            _csrf=True,
        )
        doc_user.is_active = False
        db.commit()
        ws_deactivated = _MockWS("https://clinicflow.vercel.app")
        _run_coro(
            queue_websocket_endpoint(
                websocket=ws_deactivated, clinic_id=clinic.id, channel="doctor", ticket=issued2.data.ticket
            )
        )
        assert ws_deactivated.closed_code == 1008
    finally:
        ws_ticket_store.clear()
        db.close()
        test_engine.dispose()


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
