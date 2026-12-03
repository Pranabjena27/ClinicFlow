"""
Authentication & Authorization API Endpoints for ClinicFlow
Enforces Rules 9, 2.1, 2.3, and all authentication security requirements.
"""

from datetime import datetime, timezone, timedelta
import secrets
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.deps import (
    get_current_user,
    get_optional_current_user,
    get_token_from_request,
    RequireRole,
    validate_csrf,
)
from app.core.config import settings
from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
    RateLimitException,
    UnauthorizedException,
)
from app.core.rate_limiter import ip_rate_limiter, login_rate_limiter, reset_rate_limiter
from app.core.security import (
    create_access_token,
    create_password_reset_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    generate_totp_secret,
    hash_password,
    hash_token,
    verify_password,
    verify_totp,
)
from app.database.session import get_db
from app.models.auth import Permission, RefreshToken, Role, User, UserRole
from app.models.clinic import Clinic
from app.models.doctor import Doctor, Specialty
from app.models.patient import ConsentRecord, Patient
from app.schemas.auth import (
    AccountStatusUpdateRequest,
    LoginRequest,
    MFASetupResponse,
    MFAVerifyRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PatientRegistrationRequest,
    StaffUserCreateRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.schemas.common import UnifiedResponse
from app.services.audit import log_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication & Access Control"])


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str, csrf_token: str) -> None:
    """
    Sets strictly host-only HttpOnly session cookies and double-submit CSRF cookie per Rule 2.1.
    Never emits a parent Domain attribute so all cookies stay bound to the serving origin.
    """
    # Access token cookie (short-lived: 15 mins, host-only)
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    # Refresh token cookie (7 days, host-only scoped to auth routes)
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/api/v1/auth",
    )
    # CSRF cookie (readable by JS on same origin to send in X-CSRF-Token header)
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    """Clears host-only authentication and CSRF cookies with matching attributes."""
    response.delete_cookie(
        key="access_token",
        path="/",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key="refresh_token",
        path="/api/v1/auth",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key="csrf_token",
        path="/",
        secure=settings.COOKIE_SECURE,
        httponly=False,
        samesite=settings.COOKIE_SAMESITE,
    )


def _persist_refresh_token(db: Session, user: User, raw_refresh_token: str) -> Optional[str]:
    """Stores a SHA-256 hashed refresh token record in DB for rotation and reuse detection."""
    payload = decode_token(raw_refresh_token)
    jti = (payload or {}).get("jti") or uuid.uuid4().hex
    exp_ts = (payload or {}).get("exp")
    expires_at = (
        datetime.fromtimestamp(exp_ts, tz=timezone.utc)
        if exp_ts
        else datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    )
    record = RefreshToken(
        id=str(uuid.uuid4()),
        user_id=user.id,
        clinic_id=user.clinic_id,
        jti=jti,
        token_hash=hash_token(raw_refresh_token),
        expires_at=expires_at,
    )
    db.add(record)
    return jti


def _revoke_user_refresh_tokens(db: Session, user_id: str) -> None:
    """Revokes all active refresh tokens for a user (on deactivation, password reset, or reuse detection)."""
    now = datetime.now(timezone.utc)
    (
        db.query(RefreshToken)
        .filter(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .update({"revoked_at": now}, synchronize_session=False)
    )


def _build_user_profile(user: User, clinic_name: str, db: Optional[Session] = None) -> UserProfileResponse:
    """Constructs sanitized UserProfileResponse."""
    permissions = []
    if hasattr(user, "roles") and user.roles:
        for ur in user.roles:
            if hasattr(ur, "role") and ur.role:
                permissions.append(f"role:{ur.role.name.lower()}")
    if not permissions:
        permissions.append(f"role:{user.role.lower()}")

    doctor_id: Optional[str] = None
    patient_id: Optional[str] = None
    patient_uhid: Optional[str] = None
    if db is not None and user.role == "DOCTOR":
        doctor_id = db.query(Doctor.id).filter(Doctor.user_id == user.id, Doctor.clinic_id == user.clinic_id).scalar()
    elif db is not None and user.role == "PATIENT":
        pat = db.query(Patient).filter(Patient.user_id == user.id, Patient.clinic_id == user.clinic_id).first()
        if pat:
            patient_id = pat.id
            patient_uhid = pat.uhid

    return UserProfileResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=user.role,
        clinic_id=user.clinic_id,
        clinic_name=clinic_name,
        doctor_id=doctor_id,
        patient_id=patient_id,
        patient_uhid=patient_uhid,
        is_active=user.is_active,
        permissions=permissions,
    )


# -----------------------------------------------------------------------------
# 1. Login Endpoint
# -----------------------------------------------------------------------------
@router.post("/login", response_model=UnifiedResponse[TokenResponse])
def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Authenticates user, protects against brute-force attacks via sliding-window
    rate limiting, sets HttpOnly cookies, and writes audit log.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("User-Agent")
    rate_limit_key = f"{req.identifier.lower().strip()}:{client_ip}"
    ip_limit_key = f"ip:{client_ip}"

    # 1. Check per-account+IP and global per-IP brute-force rate limits
    is_locked, retry_after = login_rate_limiter.is_locked(rate_limit_key)
    ip_locked, ip_retry_after = ip_rate_limiter.is_locked(ip_limit_key)
    if is_locked or ip_locked:
        effective_retry = max(retry_after, ip_retry_after)
        log_audit_event(
            db,
            action="LOGIN_BLOCKED_RATE_LIMIT",
            resource_type="User",
            client_ip=client_ip,
            user_agent=user_agent,
            details={"identifier": req.identifier, "retry_after": effective_retry},
        )
        db.commit()
        raise RateLimitException(retry_after=effective_retry)

    # 2. Look up user by phone or email
    user = (
        db.query(User)
        .filter((User.phone == req.identifier) | (User.email == req.identifier.lower()))
        .first()
    )

    if not user or not verify_password(req.password, user.hashed_password):
        attempts = login_rate_limiter.record_failure(rate_limit_key)
        ip_rate_limiter.record_failure(ip_limit_key)
        log_audit_event(
            db,
            action="LOGIN_FAILED",
            resource_type="User",
            user_id=user.id if user else None,
            user_role=user.role if user else "ANONYMOUS",
            client_ip=client_ip,
            user_agent=user_agent,
            clinic_id=user.clinic_id if user else None,
            details={"identifier": req.identifier, "failed_attempts": attempts},
        )
        db.commit()
        raise UnauthorizedException("Invalid mobile number/email or password.")

    # 3. Check account activation
    if not user.is_active:
        log_audit_event(
            db,
            action="LOGIN_REJECTED_DEACTIVATED",
            resource_type="User",
            user_id=user.id,
            user_role=user.role,
            client_ip=client_ip,
            user_agent=user_agent,
            clinic_id=user.clinic_id,
        )
        db.commit()
        raise ForbiddenException("Account has been deactivated. Please contact clinic administration.")

    # 4. Successful authentication: reset rate limiter & update login timestamp
    login_rate_limiter.reset(rate_limit_key)
    ip_rate_limiter.reset(ip_limit_key)
    user.last_login_at = datetime.now(timezone.utc)

    # 5. Issue & persist JWT tokens
    access_token = create_access_token(
        {"sub": user.id, "role": user.role, "clinic_id": user.clinic_id}
    )
    refresh_token = create_refresh_token(
        {"sub": user.id, "clinic_id": user.clinic_id}
    )
    csrf_token = generate_csrf_token()
    _persist_refresh_token(db, user, refresh_token)

    _set_auth_cookies(response, access_token, refresh_token, csrf_token)

    clinic = db.query(Clinic).filter(Clinic.id == user.clinic_id).first()
    clinic_name = clinic.name if clinic else "ClinicFlow Facility"

    user_profile = _build_user_profile(user, clinic_name, db)

    log_audit_event(
        db,
        action="LOGIN_SUCCESS",
        resource_type="User",
        user_id=user.id,
        user_role=user.role,
        client_ip=client_ip,
        user_agent=user_agent,
        clinic_id=user.clinic_id,
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message="Login successful",
        data=TokenResponse(
            user=user_profile,
            clinic_id=user.clinic_id,
            expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        ),
    )


# -----------------------------------------------------------------------------
# 2. Logout Endpoint
# -----------------------------------------------------------------------------
@router.post("/logout", response_model=UnifiedResponse[dict])
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
    _csrf: bool = Depends(validate_csrf),
):
    """Clears authentication cookies, revokes persisted refresh tokens, and logs the logout event."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("User-Agent")

    raw_refresh = request.cookies.get("refresh_token")
    if raw_refresh:
        token_rec = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == hash_token(raw_refresh), RefreshToken.revoked_at.is_(None))
            .first()
        )
        if token_rec:
            token_rec.revoked_at = datetime.now(timezone.utc)
    elif current_user:
        _revoke_user_refresh_tokens(db, current_user.id)

    _clear_auth_cookies(response)

    if current_user:
        log_audit_event(
            db,
            action="LOGOUT",
            resource_type="User",
            user_id=current_user.id,
            user_role=current_user.role,
            client_ip=client_ip,
            user_agent=user_agent,
            clinic_id=current_user.clinic_id,
        )
        db.commit()

    return UnifiedResponse(
        success=True,
        message="Logged out successfully. Authentication cookies cleared.",
        data={"logged_out": True},
    )


# -----------------------------------------------------------------------------
# 3. Refresh Token Rotation Endpoint
# -----------------------------------------------------------------------------
@router.post("/refresh", response_model=UnifiedResponse[TokenResponse])
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: bool = Depends(validate_csrf),
):
    """
    Rotates refresh token and generates fresh access token.
    Detects refresh token replay attacks and revokes all user sessions on reuse.
    """
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            refresh_token = auth_header[7:].strip()

    if not refresh_token:
        raise UnauthorizedException("Refresh token missing.")

    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise UnauthorizedException("Invalid or expired refresh token.")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise ForbiddenException("Account inactive or user record removed.")

    # Check persisted refresh token record for rotation & reuse detection
    jti = payload.get("jti")
    tok_hash = hash_token(refresh_token)
    stored_token = (
        db.query(RefreshToken)
        .filter((RefreshToken.token_hash == tok_hash) | ((RefreshToken.jti == jti) if jti else False))
        .first()
    )
    if not stored_token:
        raise UnauthorizedException("Refresh token session not recognized or already invalidated.")

    if stored_token.revoked_at is not None:
        # Refresh token reuse detected — revoke entire session family immediately
        _revoke_user_refresh_tokens(db, user.id)
        log_audit_event(
            db,
            action="REFRESH_TOKEN_REUSE_DETECTED",
            resource_type="User",
            user_id=user.id,
            user_role=user.role,
            client_ip=request.client.host if request.client else "127.0.0.1",
            clinic_id=user.clinic_id,
            details={"reused_jti": stored_token.jti},
        )
        db.commit()
        raise UnauthorizedException("Refresh token already rotated or revoked. Re-authentication required.")

    # Rotate tokens: create brand new access, refresh, and CSRF tokens
    new_access_token = create_access_token(
        {"sub": user.id, "role": user.role, "clinic_id": user.clinic_id}
    )
    new_refresh_token = create_refresh_token(
        {"sub": user.id, "clinic_id": user.clinic_id}
    )
    new_csrf_token = generate_csrf_token()
    new_jti = _persist_refresh_token(db, user, new_refresh_token)

    stored_token.revoked_at = datetime.now(timezone.utc)
    stored_token.replaced_by_jti = new_jti

    _set_auth_cookies(response, new_access_token, new_refresh_token, new_csrf_token)

    clinic = db.query(Clinic).filter(Clinic.id == user.clinic_id).first()
    clinic_name = clinic.name if clinic else "ClinicFlow Facility"

    log_audit_event(
        db,
        action="TOKEN_ROTATED",
        resource_type="User",
        user_id=user.id,
        user_role=user.role,
        client_ip=request.client.host if request.client else "127.0.0.1",
        clinic_id=user.clinic_id,
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message="Session successfully refreshed and rotated.",
        data=TokenResponse(
            user=_build_user_profile(user, clinic_name, db),
            clinic_id=user.clinic_id,
            expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        ),
    )


# -----------------------------------------------------------------------------
# 4. Current User Profile Endpoint
# -----------------------------------------------------------------------------
@router.get("/me", response_model=UnifiedResponse[UserProfileResponse])
def get_current_user_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns the authenticated user's profile and active permissions."""
    clinic = db.query(Clinic).filter(Clinic.id == current_user.clinic_id).first()
    clinic_name = clinic.name if clinic else "ClinicFlow Facility"

    return UnifiedResponse(
        success=True,
        data=_build_user_profile(current_user, clinic_name, db),
        message="User profile retrieved successfully",
    )


@router.get("/session", response_model=UnifiedResponse[dict])
def get_auth_session_status(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Non-throwing session check returning HTTP 200 for UI state without triggering 401 console noise."""
    if not current_user:
        return UnifiedResponse(
            success=True,
            data={"authenticated": False, "user": None},
            message="No active authenticated session",
        )
    clinic = db.query(Clinic).filter(Clinic.id == current_user.clinic_id).first()
    clinic_name = clinic.name if clinic else "ClinicFlow Facility"
    profile = _build_user_profile(current_user, clinic_name, db)
    return UnifiedResponse(
        success=True,
        data={"authenticated": True, "user": profile.model_dump(mode="json")},
        message="Active session found",
    )


# -----------------------------------------------------------------------------
# 5. Public Patient Self-Registration
# -----------------------------------------------------------------------------
@router.post("/register-patient", response_model=UnifiedResponse[dict], status_code=status.HTTP_201_CREATED)
def register_patient(
    req: PatientRegistrationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Public self-registration for new patients.
    Creates user account (role PATIENT), patient master record, and digital consent entry.
    """
    # 1. Resolve target active clinic
    if getattr(req, "clinic_id", None):
        clinic = db.query(Clinic).filter(Clinic.id == req.clinic_id, Clinic.is_active == True).first()
    else:
        clinic = db.query(Clinic).filter(Clinic.is_active == True).order_by(Clinic.created_at.asc()).first()
    if not clinic:
        raise NotFoundException("Clinic", getattr(req, "clinic_id", None) or "default")

    # 2. Check for duplicate phone in users
    existing_user = db.query(User).filter(User.phone == req.phone).first()
    if existing_user:
        raise ConflictException(f"A patient account with mobile number '{req.phone}' already exists.")

    client_ip = request.client.host if request.client else "127.0.0.1"
    hashed_pwd = hash_password(req.password)

    # 3. Create User account
    user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        phone=req.phone,
        email=req.email,
        hashed_password=hashed_pwd,
        full_name=req.full_name,
        role="PATIENT",
        is_active=True,
    )
    db.add(user)
    db.flush()

    # 4. Generate next collision-free UHID: CF-YYYYMM-XXXXX
    from app.services.patient_service import _generate_uhid
    uhid = _generate_uhid(db, clinic.id)

    # 5. Create Patient record
    patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=uhid,
        user_id=user.id,
        full_name=req.full_name,
        gender=req.gender.upper(),
        date_of_birth=req.date_of_birth,
        age_years=req.age_years,
        phone=req.phone,
        email=req.email,
        address=req.address,
        blood_group=req.blood_group,
        known_allergies=req.known_allergies,
        emergency_contact_name=req.emergency_contact_name,
        emergency_contact_phone=req.emergency_contact_phone,
    )
    db.add(patient)
    db.flush()

    # 6. Create digital consent record
    consent = ConsentRecord(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        patient_id=patient.id,
        consent_type="GENERAL_TREATMENT_AND_DATA_PROCESSING",
        is_granted=True,
        granted_at=datetime.now(timezone.utc),
        ip_address=client_ip,
        signature_hash=secrets.token_hex(16),
    )
    db.add(consent)

    log_audit_event(
        db,
        action="PATIENT_REGISTERED",
        resource_type="Patient",
        resource_id=patient.id,
        user_id=user.id,
        user_role="PATIENT",
        client_ip=client_ip,
        clinic_id=clinic.id,
        details={"uhid": uhid, "name": req.full_name},
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message=f"Patient registered successfully with UHID {uhid}",
        data={"user_id": user.id, "patient_id": patient.id, "uhid": uhid, "full_name": req.full_name},
    )


# -----------------------------------------------------------------------------
# 6. Authorized Staff Account Creation (Owner & System Admin only)
# -----------------------------------------------------------------------------
@router.post("/users", response_model=UnifiedResponse[dict], status_code=status.HTTP_201_CREATED)
def create_staff_user(
    req: StaffUserCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("OWNER", "SYSTEM_ADMIN")),
    _csrf: bool = Depends(validate_csrf),
):
    """
    Creates staff user accounts (Doctor, Receptionist, Nurse, TV Display, Admin).
    Enforces server-side RBAC: Only OWNER or SYSTEM_ADMIN.
    """
    # Check phone uniqueness
    existing = db.query(User).filter(User.phone == req.phone).first()
    if existing:
        raise ConflictException(f"An account with phone '{req.phone}' already exists.")

    hashed_pwd = hash_password(req.password)
    user = User(
        id=str(uuid.uuid4()),
        clinic_id=current_user.clinic_id,
        email=req.email,
        phone=req.phone,
        hashed_password=hashed_pwd,
        full_name=req.full_name,
        role=req.role.upper(),
        is_active=True,
    )
    db.add(user)
    db.flush()

    # Link in user_roles
    role_obj = db.query(Role).filter(Role.name == req.role.upper()).first()
    if role_obj:
        user_role = UserRole(
            id=str(uuid.uuid4()),
            user_id=user.id,
            role_id=role_obj.id,
            clinic_id=current_user.clinic_id,
        )
        db.add(user_role)

    # If role is DOCTOR, create linked Doctor profile
    doctor_id = None
    if req.role.upper() == "DOCTOR":
        if not req.medical_reg_no or not req.qualification or not req.room_number:
            raise BadRequestException("Doctors require medical_reg_no, qualification, and room_number.")

        doctor = Doctor(
            id=str(uuid.uuid4()),
            clinic_id=current_user.clinic_id,
            user_id=user.id,
            medical_reg_no=req.medical_reg_no,
            qualification=req.qualification,
            room_number=req.room_number,
            consultation_fee=req.consultation_fee or 0.00,
            avg_consult_minutes=15,
            status="AVAILABLE",
            is_active=True,
        )
        db.add(doctor)
        db.flush()
        doctor_id = doctor.id

    client_ip = request.client.host if request.client else "127.0.0.1"
    log_audit_event(
        db,
        action="STAFF_ACCOUNT_CREATED",
        resource_type="User",
        resource_id=user.id,
        user_id=current_user.id,
        user_role=current_user.role,
        client_ip=client_ip,
        clinic_id=current_user.clinic_id,
        details={"created_user_id": user.id, "role": req.role.upper(), "name": req.full_name},
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message=f"Staff account '{req.full_name}' ({req.role}) created successfully",
        data={"user_id": user.id, "role": req.role, "doctor_id": doctor_id},
    )


# -----------------------------------------------------------------------------
# 7. Account Activation / Deactivation (Owner & System Admin only)
# -----------------------------------------------------------------------------
@router.patch("/users/{user_id}/status", response_model=UnifiedResponse[dict])
def update_account_status(
    user_id: str,
    req: AccountStatusUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole("OWNER", "SYSTEM_ADMIN")),
    _csrf: bool = Depends(validate_csrf),
):
    """
    Activates or deactivates an account.
    Deactivated accounts cannot authenticate and active tokens are immediately invalidated.
    """
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise NotFoundException("User", user_id)

    # Strict cross-clinic tenant isolation
    if current_user.role != "SYSTEM_ADMIN" and target_user.clinic_id != current_user.clinic_id:
        raise ForbiddenException("Cannot alter account status of users outside your clinic facility.")

    # Protect against self-deactivation
    if target_user.id == current_user.id and not req.is_active:
        raise ForbiddenException("Administrators cannot deactivate their own active account.")

    target_user.is_active = req.is_active
    if not req.is_active:
        _revoke_user_refresh_tokens(db, target_user.id)
    action_type = "ACCOUNT_ACTIVATED" if req.is_active else "ACCOUNT_DEACTIVATED"

    client_ip = request.client.host if request.client else "127.0.0.1"
    log_audit_event(
        db,
        action=action_type,
        resource_type="User",
        resource_id=target_user.id,
        user_id=current_user.id,
        user_role=current_user.role,
        client_ip=client_ip,
        clinic_id=current_user.clinic_id,
        details={"is_active": req.is_active, "reason": req.reason},
    )
    db.commit()

    status_str = "activated" if req.is_active else "deactivated"
    return UnifiedResponse(
        success=True,
        message=f"Account for '{target_user.full_name}' successfully {status_str}.",
        data={"user_id": target_user.id, "is_active": target_user.is_active},
    )


# -----------------------------------------------------------------------------
# 8. Password Reset Request & Confirmation
# -----------------------------------------------------------------------------
@router.post("/password-reset/request", response_model=UnifiedResponse[dict])
def request_password_reset(
    req: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Generates a single-purpose signed password reset token (valid for 15 minutes).
    Enforces brute-force rate limiting and never returns usable access JWTs.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    rl_key = f"reset:{req.identifier.lower().strip()}:{client_ip}"
    locked, retry_after = reset_rate_limiter.is_locked(rl_key)
    if locked:
        raise RateLimitException(retry_after=retry_after, message="Too many password reset requests.")
    reset_rate_limiter.record_failure(rl_key)

    user = (
        db.query(User)
        .filter((User.phone == req.identifier) | (User.email == req.identifier.lower()))
        .first()
    )

    # Always return a generic success message to prevent user enumeration
    reset_token = None
    if user and user.is_active:
        reset_token = create_password_reset_token(user_id=user.id, clinic_id=user.clinic_id)
        log_audit_event(
            db,
            action="PASSWORD_RESET_REQUESTED",
            resource_type="User",
            user_id=user.id,
            user_role=user.role,
            client_ip=client_ip,
            clinic_id=user.clinic_id,
        )
        db.commit()

    return UnifiedResponse(
        success=True,
        message="If an active account matches the details, a password reset authorization has been issued.",
        data={"reset_token": reset_token} if settings.DEBUG else {},
    )


@router.post("/password-reset/confirm", response_model=UnifiedResponse[dict])
def confirm_password_reset(
    req: PasswordResetConfirm,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Verifies dedicated password reset token, updates password using Argon2id, and revokes sessions.
    """
    payload = decode_token(req.reset_token)
    if not payload or payload.get("type") != "password_reset" or payload.get("action") != "password_reset":
        raise UnauthorizedException("Invalid or expired password reset token.")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise NotFoundException("User", user_id)

    # Hash new password with Argon2id and invalidate all active refresh sessions
    user.hashed_password = hash_password(req.new_password)
    _revoke_user_refresh_tokens(db, user.id)

    client_ip = request.client.host if request.client else "127.0.0.1"
    log_audit_event(
        db,
        action="PASSWORD_RESET_COMPLETED",
        resource_type="User",
        user_id=user.id,
        user_role=user.role,
        client_ip=client_ip,
        clinic_id=user.clinic_id,
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message="Password has been reset successfully. You may now log in with your new credentials.",
        data={"user_id": user.id},
    )


# -----------------------------------------------------------------------------
# 9. Optional Staff MFA Design & Initialization Endpoints
# -----------------------------------------------------------------------------
@router.post("/mfa/setup", response_model=UnifiedResponse[MFASetupResponse])
def setup_mfa(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _csrf: bool = Depends(validate_csrf),
):
    """
    Initializes TOTP 2-Factor Authentication for authenticated users.
    Generates an RFC 6238 Base32 secret stored on the user record and one-time backup codes.
    """
    secret = generate_totp_secret()
    totp_uri = f"otpauth://totp/ClinicFlow:{current_user.phone}?secret={secret}&issuer=ClinicFlow"
    backup_codes = [secrets.token_hex(4).upper() for _ in range(8)]

    current_user.mfa_secret = secret
    current_user.mfa_enabled = False
    log_audit_event(
        db,
        action="MFA_SETUP_INITIATED",
        resource_type="User",
        resource_id=current_user.id,
        user_id=current_user.id,
        user_role=current_user.role,
        clinic_id=current_user.clinic_id,
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message="MFA configuration initialized. Scan QR code into authenticator app.",
        data=MFASetupResponse(
            enabled=True,
            secret=secret,
            totp_uri=totp_uri,
            backup_codes=backup_codes,
        ),
    )


@router.post("/mfa/verify", response_model=UnifiedResponse[dict])
def verify_mfa(
    req: MFAVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _csrf: bool = Depends(validate_csrf),
):
    """Verifies TOTP verification code cryptographically against the persisted user secret."""
    if not current_user.mfa_secret:
        raise BadRequestException("MFA has not been configured for this account.")
    if not verify_totp(current_user.mfa_secret, req.code):
        raise BadRequestException("Invalid or expired MFA TOTP verification code.")

    current_user.mfa_enabled = True
    log_audit_event(
        db,
        action="MFA_VERIFIED",
        resource_type="User",
        resource_id=current_user.id,
        user_id=current_user.id,
        user_role=current_user.role,
        clinic_id=current_user.clinic_id,
    )
    db.commit()

    return UnifiedResponse(
        success=True,
        message="MFA code verified successfully.",
        data={"verified": True, "user_id": current_user.id},
    )

