"""
ClinicFlow Backend Application Entrypoint
"""

from contextlib import asynccontextmanager
import asyncio
from http.cookies import SimpleCookie
import time
import uuid
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import configure_mappers
from starlette.datastructures import MutableHeaders
from app.core.config import settings
from app.core.exceptions import ClinicFlowException
from app.core.logging import configure_logging, init_error_monitoring, logger
from app.core.security import verify_csrf_token
from app.database.base import Base
from app.database.session import engine
from app.api.v1.router import api_v1_router
from app.schemas.common import UnifiedResponse, ErrorResponse, ResponseMeta, ErrorDetail
from app.schemas.health import HealthCheckData
from app.services.health import HealthService
from app.websocket.manager import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    monitoring_active = init_error_monitoring()
    logger.info(
        "ClinicFlow API starting (env=%s, monitoring=%s)",
        settings.ENVIRONMENT,
        "enabled" if monitoring_active else "local_logs_only",
    )
    # Capture FastAPI main event loop for threadpool -> WebSocket broadcasts
    ws_manager.set_event_loop(asyncio.get_running_loop())
    # Initialize database tables in non-production environments; production schema is Alembic-only
    if settings.ENVIRONMENT.lower().strip() != "production":
        Base.metadata.create_all(bind=engine)
    configure_mappers()
    from zoneinfo import ZoneInfo
    from app.core.security import create_access_token, decode_token
    from app.database.session import SessionLocal
    from app.models.auth import User

    _ = ZoneInfo("Asia/Kolkata")
    decode_token(create_access_token({"sub": "lifespan-warmup", "role": "SYSTEM_ADMIN"}))
    db_warm = SessionLocal()
    try:
        db_warm.query(User.id).limit(1).first()
    finally:
        db_warm.close()
    yield
    logger.info("ClinicFlow API shutting down cleanly")


_is_prod = settings.ENVIRONMENT.lower() == "production"
app = FastAPI(
    title=settings.APP_TITLE,
    version=settings.APP_VERSION,
    description="Production-Grade Multi-Specialty Clinic Management & Queue Engine API",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
    lifespan=lifespan,
)


_CSRF_EXEMPT_PATHS = frozenset({
    "/api/v1/auth/login",
    "/api/v1/auth/register-patient",
    "/api/v1/auth/password-reset/request",
    "/api/v1/auth/password-reset/confirm",
})


class SecurityHeadersAndCSRFMiddleware:
    """
    Zero-overhead pure ASGI middleware enforcing global double-submit CSRF validation
    on cookie-authenticated mutations and attaching HTTP security & anti-cache headers.
    """

    def __init__(self, app_asgi):
        self.app = app_asgi

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")
        raw_headers = {k.lower(): v for k, v in scope.get("headers", [])}
        request_id = raw_headers.get(b"x-request-id", b"").decode("latin-1").strip() or uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        t_start = time.perf_counter()
        response_status = 500

        if method in ("POST", "PUT", "PATCH", "DELETE") and path not in _CSRF_EXEMPT_PATHS:
            origin_hdr = raw_headers.get(b"origin", b"").decode("latin-1").strip().rstrip("/")
            if origin_hdr and settings.ENVIRONMENT.lower() in ("staging", "production"):
                allowed_origins = {o.strip().rstrip("/") for o in settings.CORS_ORIGINS}
                if origin_hdr not in allowed_origins:
                    response_status = status.HTTP_403_FORBIDDEN
                    res = JSONResponse(
                        status_code=status.HTTP_403_FORBIDDEN,
                        headers={"X-Request-ID": request_id},
                        content=UnifiedResponse(
                            success=False,
                            message="Request origin is not authorized.",
                            error=ErrorResponse(
                                code="FORBIDDEN",
                                message="Request origin is not authorized.",
                                details=[],
                            ),
                            meta=ResponseMeta(request_id=request_id),
                        ).model_dump(mode="json"),
                    )
                    await res(scope, receive, send)
                    return

            cookie_hdr = raw_headers.get(b"cookie", b"").decode("latin-1")
            if cookie_hdr:
                parsed_cookie = SimpleCookie()
                parsed_cookie.load(cookie_hdr)
                if "access_token" in parsed_cookie:
                    csrf_cookie = parsed_cookie["csrf_token"].value if "csrf_token" in parsed_cookie else None
                    csrf_header = raw_headers.get(b"x-csrf-token", b"").decode("latin-1") or None
                    if not verify_csrf_token(csrf_header, csrf_cookie):
                        response_status = status.HTTP_403_FORBIDDEN
                        res = JSONResponse(
                            status_code=status.HTTP_403_FORBIDDEN,
                            headers={"X-Request-ID": request_id},
                            content=UnifiedResponse(
                                success=False,
                                message="CSRF token verification failed or token missing.",
                                error=ErrorResponse(
                                    code="FORBIDDEN",
                                    message="CSRF token verification failed or token missing.",
                                    details=[],
                                ),
                                meta=ResponseMeta(request_id=request_id),
                            ).model_dump(mode="json"),
                        )
                        await res(scope, receive, send)
                        return

        async def send_with_security_headers(message):
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = int(message.get("status", 200))
                headers = MutableHeaders(scope=message)
                headers.setdefault("x-request-id", request_id)
                headers.setdefault("x-content-type-options", "nosniff")
                headers.setdefault("x-frame-options", "DENY")
                headers.setdefault("referrer-policy", "strict-origin-when-cross-origin")
                headers.setdefault("permissions-policy", "camera=(), microphone=(), geolocation=()")
                if path.startswith("/api/"):
                    headers.setdefault("cache-control", "no-store, no-cache, must-revalidate, private")
                    headers.setdefault("pragma", "no-cache")
                if settings.COOKIE_SECURE:
                    headers.setdefault("strict-transport-security", "max-age=31536000; includeSubDomains")
            await send(message)

        try:
            await self.app(scope, receive, send_with_security_headers)
        finally:
            duration_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
            client_ip = scope.get("client")[0] if scope.get("client") else None
            logger.info(
                "http_request",
                extra={
                    "request_id": request_id,
                    "method": method,
                    "path": path,
                    "status_code": response_status,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                },
            )


app.add_middleware(SecurityHeadersAndCSRFMiddleware)

# Outer CORS wrapper so even CSRF/Origin 403 and exception responses return credentialed CORS headers
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Requested-With", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)

# Exception Handlers
@app.exception_handler(ClinicFlowException)
async def clinicflow_exception_handler(request: Request, exc: ClinicFlowException):
    req_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content=UnifiedResponse(
            success=False,
            message=exc.message,
            error=ErrorResponse(
                code=exc.code,
                message=exc.message,
                details=[ErrorDetail(**d) for d in exc.details],
            ),
            meta=ResponseMeta(request_id=req_id),
        ).model_dump(mode="json"),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex
    logger.exception(
        "Unhandled server exception on %s %s",
        request.method,
        request.url.path,
        extra={"request_id": req_id, "method": request.method, "path": request.url.path, "status_code": 500},
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=UnifiedResponse(
            success=False,
            message="An unexpected internal server error occurred.",
            error=ErrorResponse(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal server error occurred.",
                details=[],
            ),
            meta=ResponseMeta(request_id=req_id),
        ).model_dump(mode="json"),
    )


# Top-level Health Check (for Docker and load balancer probes)
@app.get("/health", tags=["Health & Diagnostics"])
def root_health():
    """Top-level health probe returning system operational status."""
    health_data = HealthService.get_system_health()
    if health_data.database.status != "healthy":
        payload = UnifiedResponse(
            success=False,
            data=health_data,
            message="Database connectivity degraded",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )
    return UnifiedResponse(
        success=True,
        data=health_data,
        message="ClinicFlow system operational",
    )


# Mount Versioned API Router
app.include_router(api_v1_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=settings.DEBUG,
    )

