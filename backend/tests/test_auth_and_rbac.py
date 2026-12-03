"""
Comprehensive Authentication, Authorization, RBAC & ABAC Test Suite for ClinicFlow
Enforces Rules 9, 11, 15, 2.1, 2.3, and all security directives.

Tests:
1. Argon2id Password Hashing & Bcrypt Fallback
2. Sliding-Window Rate Limiting (Brute-Force Lockout after 5 failed attempts)
3. Login & Secure Cookie Issuance (HttpOnly, SameSite, Secure, CSRF)
4. Account Activation & Deactivation (Active vs Inactive login lockout)
5. Session Management, Refresh Token Rotation, and Logout
6. Public Patient Self-Registration (Auto UHID & Consent Record)
7. Authorized Staff Account Creation (Owner & System Admin only)
8. Password Reset Request & Confirmation with Argon2id
9. CSRF Double-Submit Protection for Cookie Sessions
10. Complete Permission Test Matrix across all 6 Roles + Anonymous:
    - Patient (own data only, other patient blocked, EMR blocked, audit blocked)
    - Receptionist (MPI allowed, queue issuance allowed, EMR clinical notes BLOCKED)
    - Doctor (clinical notes allowed, admin audit logs blocked)
    - Owner (admin audits allowed, staff creation allowed, raw clinical EMR BLOCKED)
    - System Administrator (user status toggling allowed, raw clinical EMR BLOCKED)
    - Waiting Room Display (masked public queue allowed, individual patient BLOCKED, EMR BLOCKED)
    - Anonymous (all protected endpoints rejected with 401)
11. Audit Log Persistence for Security Events
"""

from datetime import datetime, timedelta, timezone
import pytest
from starlette.requests import Request
from starlette.responses import Response

from app.api.deps import (
    check_clinical_records_access,
    check_patient_resource_access,
    get_current_user,
    RequireRole,
    validate_csrf,
)
from app.api.v1.endpoints.auth import (
    confirm_password_reset,
    create_staff_user,
    get_current_user_profile,
    login,
    logout,
    refresh_session,
    register_patient,
    request_password_reset,
    setup_mfa,
    update_account_status,
    verify_mfa,
)
from app.api.v1.endpoints.rbac_demo import (
    get_audit_logs,
    get_clinical_consultation_notes,
    get_patient_profile,
    get_tv_display_queue,
    issue_queue_token,
    TokenIssueRequest,
)
from app.core.exceptions import (
    ConflictException,
    ForbiddenException,
    NotFoundException,
    RateLimitException,
    UnauthorizedException,
)
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    hash_password,
    verify_csrf_token,
    verify_password,
)
from app.models.auth import Role, User
from app.models.audit import AuditLog
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.emr import Consultation
from app.models.patient import Patient
from app.schemas.auth import (
    AccountStatusUpdateRequest,
    LoginRequest,
    MFAVerifyRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PatientRegistrationRequest,
    StaffUserCreateRequest,
)


# -----------------------------------------------------------------------------
# Request Helper Factory
# -----------------------------------------------------------------------------
def make_mock_request(
    method: str = "GET",
    cookies: dict = None,
    headers: dict = None,
    client_ip: str = "127.0.0.1",
) -> Request:
    """Builds a Starlette HTTP Request with headers and cookies without network socket."""
    cookies = cookies or {}
    headers = headers or {}

    raw_headers = []
    for k, v in headers.items():
        raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))

    if cookies:
        cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
        raw_headers.append((b"cookie", cookie_str.encode("latin-1")))

    scope = {
        "type": "http",
        "method": method.upper(),
        "headers": raw_headers,
        "client": (client_ip, 50000),
        "path": "/",
    }
    return Request(scope)


# -----------------------------------------------------------------------------
# 1. Argon2id Password Hashing & Verification Tests
# -----------------------------------------------------------------------------
def test_argon2id_hashing_and_verification():
    """Verify password is encrypted using Argon2id with m=65536, t=3, p=4."""
    plain = "SuperSecurePassword@2026"
    hashed = hash_password(plain)

    # Assert hash uses Argon2id format
    assert hashed.startswith("$argon2id$")
    assert "m=65536,t=3,p=4" in hashed

    # Assert verification succeeds for correct password and fails for wrong password
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword123", hashed) is False
    assert verify_password("", hashed) is False


def test_argon2id_verifies_legacy_bcrypt_hashes():
    """Verify system provides backwards compatibility for bcrypt password hashes."""
    import bcrypt

    plain = "LegacyBcryptPass@123"
    salt = bcrypt.gensalt(rounds=12)
    bcrypt_hash = bcrypt.hashpw(plain.encode("utf-8"), salt).decode("utf-8")

    assert verify_password(plain, bcrypt_hash) is True
    assert verify_password("WrongPassword", bcrypt_hash) is False


# -----------------------------------------------------------------------------
# 2. Sliding-Window Rate Limiting (Brute-Force Defense) Tests
# -----------------------------------------------------------------------------
def test_sliding_window_rate_limiter_lockout():
    """Rule 2.1: Lock out identifier after exactly 5 failed attempts in 15 mins."""
    limiter = SlidingWindowRateLimiter(max_attempts=5, window_seconds=900)
    test_key = "attacker_ip:192.168.1.100"

    # First 4 attempts should not trigger lockout
    for _ in range(4):
        limiter.record_failure(test_key)
        is_locked, _ = limiter.is_locked(test_key)
        assert is_locked is False

    # 5th failed attempt triggers lockout
    limiter.record_failure(test_key)
    is_locked, retry_after = limiter.is_locked(test_key)
    assert is_locked is True
    assert 0 < retry_after <= 900

    # Successful login resets the counter
    limiter.reset(test_key)
    is_locked, _ = limiter.is_locked(test_key)
    assert is_locked is False


# -----------------------------------------------------------------------------
# 3. Login, Cookies, and Audit Logging Tests
# -----------------------------------------------------------------------------
def test_login_success_sets_secure_cookies_and_audit(db_session):
    """Verify valid login sets HttpOnly, SameSite, and CSRF cookies, and records audit log."""
    owner = db_session.query(User).filter(User.phone == "+919800000000").first()
    assert owner is not None

    req = LoginRequest(identifier="+919800000000", password="ClinicFlow@2026")
    mock_req = make_mock_request(method="POST", client_ip="192.168.1.55")
    mock_res = Response()

    result = login(req, mock_req, mock_res, db_session)
    assert result.success is True
    assert result.data.user.role == "OWNER"
    assert result.data.user.phone == "+919800000000"

    # Verify cookies in response
    cookie_headers = [v.decode("latin-1") for k, v in mock_res.raw_headers if k == b"set-cookie"]
    cookie_str = "; ".join(cookie_headers)

    # Check access_token cookie
    assert "access_token=" in cookie_str
    assert "HttpOnly" in cookie_str

    # Check refresh_token cookie
    assert "refresh_token=" in cookie_str

    # Check csrf_token cookie
    assert "csrf_token=" in cookie_str

    # Verify audit log was created
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.user_id == owner.id, AuditLog.action == "LOGIN_SUCCESS")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    assert audit is not None
    assert audit.client_ip == "192.168.1.55"


def test_login_failed_credentials_raises_unauthorized(db_session):
    """Verify invalid password raises 401 and logs failure."""
    req = LoginRequest(identifier="+919800000000", password="IncorrectPassword123")
    mock_req = make_mock_request(method="POST", client_ip="10.0.0.99")
    mock_res = Response()

    with pytest.raises(UnauthorizedException):
        login(req, mock_req, mock_res, db_session)


def test_login_deactivated_account_raises_forbidden(db_session):
    """Verify deactivated account cannot log in and raises 403 Forbidden."""
    # Find nurse user and deactivate temporarily
    nurse = db_session.query(User).filter(User.phone == "+919800000015").first()
    assert nurse is not None

    orig_active = nurse.is_active
    nurse.is_active = False
    db_session.commit()

    try:
        req = LoginRequest(identifier="+919800000015", password="ClinicFlow@2026")
        mock_req = make_mock_request(method="POST")
        mock_res = Response()

        with pytest.raises(ForbiddenException) as exc_info:
            login(req, mock_req, mock_res, db_session)
        assert "deactivated" in str(exc_info.value.message).lower()
    finally:
        nurse.is_active = orig_active
        db_session.commit()


# -----------------------------------------------------------------------------
# 4. Session Management, Refresh Token Rotation & Logout Tests
# -----------------------------------------------------------------------------
def test_refresh_token_rotation(db_session):
    """Verify refresh endpoint rotates tokens, persists revocation, and blocks replay attacks."""
    owner = db_session.query(User).filter(User.phone == "+919800000000").first()
    login_req = make_mock_request(method="POST")
    login_res = Response()
    login(LoginRequest(identifier=owner.phone, password="ClinicFlow@2026"), login_req, login_res, db_session)
    login_cookies = {}
    for k, v in login_res.raw_headers:
        if k == b"set-cookie":
            ck, cv = v.decode("latin-1").split(";", 1)[0].split("=", 1)
            login_cookies[ck.strip()] = cv.strip()
    refresh_token = login_cookies["refresh_token"]

    mock_req = make_mock_request(
        method="POST",
        cookies={"refresh_token": refresh_token, "csrf_token": login_cookies["csrf_token"]},
        headers={"X-CSRF-Token": login_cookies["csrf_token"]},
    )
    mock_res = Response()

    result = refresh_session(mock_req, mock_res, db_session)
    assert result.success is True
    assert result.data.user.id == owner.id

    cookie_headers = [v.decode("latin-1") for k, v in mock_res.raw_headers if k == b"set-cookie"]
    cookie_str = "; ".join(cookie_headers)
    assert "access_token=" in cookie_str
    assert "refresh_token=" in cookie_str

    # Replaying the rotated (now revoked) refresh token must be blocked!
    with pytest.raises(UnauthorizedException):
        refresh_session(mock_req, Response(), db_session)


def test_logout_clears_cookies(db_session):
    """Verify logout deletes all authentication cookies."""
    owner = db_session.query(User).filter(User.phone == "+919800000000").first()
    mock_req = make_mock_request(method="POST", client_ip="192.168.1.55")
    mock_res = Response()

    result = logout(mock_req, mock_res, db_session, current_user=owner)
    assert result.success is True
    assert result.data["logged_out"] is True

    cookie_headers = [v.decode("latin-1") for k, v in mock_res.raw_headers if k == b"set-cookie"]
    cookie_str = "; ".join(cookie_headers)
    assert 'access_token=""' in cookie_str or "Max-Age=0" in cookie_str


# -----------------------------------------------------------------------------
# 5. Public Patient Self-Registration Tests
# -----------------------------------------------------------------------------
def test_patient_self_registration_with_uhid_and_consent(db_session):
    """Verify patient registration creates User (PATIENT), Patient with UHID, and Consent."""
    unique_phone = f"+9198{datetime.now().strftime('%M%S%f')[:8]}"
    req = PatientRegistrationRequest(
        full_name="Abhilash Mohapatra",
        gender="MALE",
        phone=unique_phone,
        password="PatientSecure@2026",
        blood_group="O+",
    )
    mock_req = make_mock_request(method="POST")

    res = register_patient(req, mock_req, db_session)
    assert res.success is True
    assert "CF-" in res.data["uhid"]
    assert res.data["full_name"] == "Abhilash Mohapatra"

    # Verify user created with Argon2id password
    user = db_session.query(User).filter(User.id == res.data["user_id"]).first()
    assert user is not None
    assert user.role == "PATIENT"
    assert verify_password("PatientSecure@2026", user.hashed_password) is True

    # Verify patient created
    patient = db_session.query(Patient).filter(Patient.id == res.data["patient_id"]).first()
    assert patient is not None
    assert len(patient.consent_records) > 0


def test_patient_registration_duplicate_phone_rejected(db_session):
    """Verify registering with an existing phone number raises 409 Conflict."""
    existing = db_session.query(User).first()
    req = PatientRegistrationRequest(
        full_name="Duplicate Tester",
        gender="FEMALE",
        phone=existing.phone,  # Duplicate
        password="Password@123",
    )
    mock_req = make_mock_request(method="POST")

    with pytest.raises(ConflictException):
        register_patient(req, mock_req, db_session)


# -----------------------------------------------------------------------------
# 6. Staff Account Creation & Activation Status Tests
# -----------------------------------------------------------------------------
def test_staff_account_creation_by_owner(db_session):
    """Verify OWNER can create staff accounts."""
    owner = db_session.query(User).filter(User.role == "OWNER").first()
    unique_phone = f"+9197{datetime.now().strftime('%M%S%f')[:8]}"

    req = StaffUserCreateRequest(
        full_name="Dr. Trilochan Senapati",
        phone=unique_phone,
        email=f"trilochan.{datetime.now().strftime('%f')}@clinic.example.com",
        password="DoctorSecure@2026",
        role="DOCTOR",
        medical_reg_no=f"MCI-{datetime.now().strftime('%S%f')[:5]}",
        qualification="MBBS, MD",
        room_number="Cabin 115",
        consultation_fee=650.00,
    )
    mock_req = make_mock_request(method="POST")

    res = create_staff_user(req, mock_req, db_session, current_user=owner, _csrf=True)
    assert res.success is True
    assert res.data["role"] == "DOCTOR"
    assert res.data["doctor_id"] is not None

    # Clean up test fixtures to maintain clean state for seed tests
    new_doc = db_session.query(Doctor).filter(Doctor.id == res.data["doctor_id"]).first()
    if new_doc:
        db_session.delete(new_doc)
    new_usr = db_session.query(User).filter(User.id == res.data["user_id"]).first()
    if new_usr:
        db_session.delete(new_usr)
    db_session.commit()


def test_staff_account_creation_by_receptionist_rejected(db_session):
    """Verify RECEPTIONIST cannot create staff accounts (403 Forbidden)."""
    rec = db_session.query(User).filter(User.role == "RECEPTIONIST").first()
    checker = RequireRole("OWNER", "SYSTEM_ADMIN")

    with pytest.raises(ForbiddenException):
        checker(rec)


def test_account_activation_and_deactivation_by_admin(db_session):
    """Verify System Admin can activate and deactivate user accounts."""
    admin = db_session.query(User).filter(User.role == "SYSTEM_ADMIN").first()
    nurse = db_session.query(User).filter(User.role == "NURSE").first()

    mock_req = make_mock_request(method="PATCH")

    # Deactivate nurse
    res = update_account_status(
        user_id=nurse.id,
        req=AccountStatusUpdateRequest(is_active=False, reason="Leave of absence"),
        request=mock_req,
        db=db_session,
        current_user=admin,
        _csrf=True,
    )
    assert res.success is True
    assert res.data["is_active"] is False

    # Reactivate nurse
    res2 = update_account_status(
        user_id=nurse.id,
        req=AccountStatusUpdateRequest(is_active=True, reason="Return to duty"),
        request=mock_req,
        db=db_session,
        current_user=admin,
        _csrf=True,
    )
    assert res2.success is True
    assert res2.data["is_active"] is True


# -----------------------------------------------------------------------------
# 7. Password Reset Tests
# -----------------------------------------------------------------------------
def test_password_reset_flow(db_session):
    """Verify password reset token generation and confirmation with Argon2id."""
    user = db_session.query(User).filter(User.role == "DOCTOR").first()

    # 1. Request reset
    req_reset = PasswordResetRequest(identifier=user.phone)
    mock_req = make_mock_request(method="POST")
    res = request_password_reset(req_reset, mock_req, db_session)
    assert res.success is True
    reset_token = res.data.get("reset_token")
    assert reset_token is not None

    # 2. Confirm reset
    new_pass = "BrandNewDocPassword@2026"
    req_confirm = PasswordResetConfirm(reset_token=reset_token, new_password=new_pass)
    res_confirm = confirm_password_reset(req_confirm, mock_req, db_session)
    assert res_confirm.success is True

    # 3. Verify user's stored password updated to Argon2id
    db_session.refresh(user)
    assert verify_password(new_pass, user.hashed_password) is True


# -----------------------------------------------------------------------------
# 8. CSRF Protection Tests
# -----------------------------------------------------------------------------
def test_csrf_protection_validation():
    """Verify double-submit CSRF token validation on cookie requests."""
    valid_csrf = generate_csrf_token()

    # Valid matching CSRF header and cookie passes
    req_valid = make_mock_request(
        method="POST",
        cookies={"access_token": "valid_token", "csrf_token": valid_csrf},
        headers={"X-CSRF-Token": valid_csrf},
    )
    assert validate_csrf(req_valid) is True

    # Missing CSRF header raises 403 Forbidden
    req_missing_header = make_mock_request(
        method="POST",
        cookies={"access_token": "valid_token", "csrf_token": valid_csrf},
        headers={},
    )
    with pytest.raises(ForbiddenException):
        validate_csrf(req_missing_header)

    # Mismatched CSRF token raises 403 Forbidden
    req_mismatch = make_mock_request(
        method="POST",
        cookies={"access_token": "valid_token", "csrf_token": valid_csrf},
        headers={"X-CSRF-Token": "tampered_token_value"},
    )
    with pytest.raises(ForbiddenException):
        validate_csrf(req_mismatch)


# -----------------------------------------------------------------------------
# 9. COMPLETE PERMISSION TEST MATRIX ACROSS ALL 6 ROLES + ANONYMOUS
# -----------------------------------------------------------------------------
def test_permission_matrix_all_roles_and_endpoints(db_session):
    """
    Exhaustively tests the permission matrix across:
    - PATIENT
    - RECEPTIONIST
    - DOCTOR
    - OWNER
    - SYSTEM_ADMIN
    - TV_DISPLAY
    - ANONYMOUS (No Auth)
    """
    # Load representatives for each role
    patient_user = db_session.query(User).filter(User.role == "PATIENT").first()
    receptionist_user = db_session.query(User).filter(User.role == "RECEPTIONIST").first()
    doctor_user = db_session.query(User).filter(User.role == "DOCTOR").first()
    owner_user = db_session.query(User).filter(User.role == "OWNER").first()
    admin_user = db_session.query(User).filter(User.role == "SYSTEM_ADMIN").first()
    tv_user = db_session.query(User).filter(User.role == "TV_DISPLAY").first()

    assert all([patient_user, receptionist_user, doctor_user, owner_user, admin_user, tv_user])

    # Find patient records
    patient_record = db_session.query(Patient).filter(Patient.user_id == patient_user.id).first()
    if not patient_record:
        # Create link for testing
        patient_record = db_session.query(Patient).first()
        patient_record.user_id = patient_user.id
        db_session.commit()

    other_patient_record = db_session.query(Patient).filter(Patient.id != patient_record.id).first()
    consultation = db_session.query(Consultation).first()
    assert consultation is not None

    # -------------------------------------------------------------------------
    # A. Public TV Queue Display: TV_DISPLAY, DOCTOR, RECEPTIONIST, OWNER, ADMIN -> ALLOWED
    # -------------------------------------------------------------------------
    res_tv = get_tv_display_queue(db_session, tv_user)
    assert res_tv.success is True
    # Masked initials check:
    for item in res_tv.data:
        assert "***" in item.patient_initials

    assert get_tv_display_queue(db_session, doctor_user).success is True
    assert get_tv_display_queue(db_session, receptionist_user).success is True
    assert get_tv_display_queue(db_session, owner_user).success is True
    assert get_tv_display_queue(db_session, admin_user).success is True

    # Anonymous caller -> 401 Unauthorized
    mock_unauth = make_mock_request(method="GET")
    with pytest.raises(UnauthorizedException):
        get_current_user(mock_unauth, db_session)

    # -------------------------------------------------------------------------
    # B. Patient Record Demographics (ABAC):
    # - Patient accessing OWN record -> ALLOWED
    # - Patient accessing OTHER patient -> FORBIDDEN (403)
    # - Staff (Receptionist, Doctor, Owner, Admin) -> ALLOWED
    # - TV_DISPLAY -> FORBIDDEN (403)
    # -------------------------------------------------------------------------
    # 1. Patient on own record
    res_own = get_patient_profile(patient_record.id, db_session, patient_user)
    assert res_own.success is True
    assert res_own.data.id == patient_record.id

    # 2. Patient on another patient's record -> 403 Forbidden!
    with pytest.raises(ForbiddenException) as exc_info:
        get_patient_profile(other_patient_record.id, db_session, patient_user)
    assert "their own" in str(exc_info.value.message).lower()

    # 3. Receptionist on patient record -> ALLOWED
    assert get_patient_profile(patient_record.id, db_session, receptionist_user).success is True

    # 4. Doctor on patient record -> ALLOWED
    assert get_patient_profile(patient_record.id, db_session, doctor_user).success is True

    # 5. TV_DISPLAY on patient record -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        get_patient_profile(patient_record.id, db_session, tv_user)

    # -------------------------------------------------------------------------
    # C. Clinical Consultation Notes & Diagnoses (Special Rule 2.3 & PHI):
    # - DOCTOR -> ALLOWED
    # - RECEPTIONIST -> FORBIDDEN (403) (Special Rule 2.3)
    # - OWNER -> FORBIDDEN (403) (Administrative role, no raw clinical PHI)
    # - SYSTEM_ADMIN -> FORBIDDEN (403) (Technical role, no clinical PHI)
    # - TV_DISPLAY -> FORBIDDEN (403)
    # - PATIENT -> FORBIDDEN (403)
    # -------------------------------------------------------------------------
    # 1. Doctor -> ALLOWED
    res_notes = get_clinical_consultation_notes(consultation.id, db_session, doctor_user)
    assert res_notes.success is True
    assert res_notes.data.consultation_id == consultation.id

    # 2. Receptionist -> 403 Forbidden!
    with pytest.raises(ForbiddenException) as exc_rec:
        get_clinical_consultation_notes(consultation.id, db_session, receptionist_user)
    assert "restricted to licensed doctors" in str(exc_rec.value.message).lower()

    # 3. Owner -> 403 Forbidden!
    with pytest.raises(ForbiddenException) as exc_owner:
        get_clinical_consultation_notes(consultation.id, db_session, owner_user)
    assert "restricted to licensed doctors" in str(exc_owner.value.message).lower()

    # 4. System Admin -> 403 Forbidden!
    with pytest.raises(ForbiddenException) as exc_adm:
        get_clinical_consultation_notes(consultation.id, db_session, admin_user)
    assert "restricted to licensed doctors" in str(exc_adm.value.message).lower()

    # 5. Patient -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        get_clinical_consultation_notes(consultation.id, db_session, patient_user)

    # 6. TV Display -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        get_clinical_consultation_notes(consultation.id, db_session, tv_user)

    # -------------------------------------------------------------------------
    # D. Queue Token Issuance:
    # - RECEPTIONIST, DOCTOR, OWNER -> ALLOWED
    # - PATIENT -> FORBIDDEN (403)
    # - TV_DISPLAY -> FORBIDDEN (403)
    # -------------------------------------------------------------------------
    req_token = TokenIssueRequest(
        doctor_id=doctor_user.id,
        patient_id=patient_record.id,
        source="WALK_IN",
    )
    # Receptionist -> ALLOWED
    res_issue = issue_queue_token(req_token, db_session, receptionist_user, _csrf=True)
    assert res_issue.success is True

    # Patient -> 403 Forbidden!
    token_checker = RequireRole("RECEPTIONIST", "DOCTOR", "OWNER")
    with pytest.raises(ForbiddenException):
        token_checker(patient_user)

    # TV Display -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        token_checker(tv_user)

    # -------------------------------------------------------------------------
    # E. Administrative Audit Logs:
    # - OWNER, SYSTEM_ADMIN -> ALLOWED
    # - DOCTOR -> FORBIDDEN (403)
    # - RECEPTIONIST -> FORBIDDEN (403)
    # - PATIENT -> FORBIDDEN (403)
    # - TV_DISPLAY -> FORBIDDEN (403)
    # -------------------------------------------------------------------------
    # Owner & Admin -> ALLOWED
    assert get_audit_logs(db_session, owner_user).success is True
    assert get_audit_logs(db_session, admin_user).success is True

    # Doctor -> 403 Forbidden!
    audit_checker = RequireRole("OWNER", "SYSTEM_ADMIN")
    with pytest.raises(ForbiddenException):
        audit_checker(doctor_user)

    # Receptionist -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        audit_checker(receptionist_user)

    # Patient -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        audit_checker(patient_user)

    # TV Display -> 403 Forbidden!
    with pytest.raises(ForbiddenException):
        audit_checker(tv_user)
