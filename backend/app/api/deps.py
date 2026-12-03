"""
FastAPI Route Dependencies for Authentication, RBAC, ABAC, and CSRF Protection
Enforces Rules 9, 11, 2.1, and 2.3.
"""

from typing import Callable, Generator, List, Optional
from fastapi import Depends, Header, Request, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import decode_token, verify_csrf_token
from app.database.session import get_db
from app.models.auth import User, Role, Permission
from app.models.patient import Patient


def get_token_from_request(request: Request) -> Optional[str]:
    """
    Extracts authentication token prioritizing HttpOnly access_token cookie,
    with fallback to Authorization: Bearer <token> for API/mobile clients.
    """
    cookie_token = request.cookies.get("access_token")
    if cookie_token:
        return cookie_token

    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[7:].strip()

    return None


def get_current_user(
    request: Request, db: Session = Depends(get_db)
) -> User:
    """
    Validates token, extracts subject user, checks account activation, and returns User model.
    """
    token = get_token_from_request(request)
    if not token:
        raise UnauthorizedException("Not authenticated. Access token missing.")

    payload = decode_token(token)
    if not payload:
        raise UnauthorizedException("Invalid or expired session token.")

    token_type = payload.get("type")
    if token_type != "access":
        raise UnauthorizedException(f"Invalid token type '{token_type}', expected 'access'.")

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedException("Token payload missing subject identifier.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise UnauthorizedException("Authenticated user account no longer exists.")

    if not user.is_active:
        raise ForbiddenException("Account has been deactivated. Please contact clinic administration.")

    return user


def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    """Convenience alias ensuring active user account."""
    return current_user


def get_optional_current_user(
    request: Request, db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Extracts authenticated user if token is present, returns None for guest/public requests.
    """
    token = get_token_from_request(request)
    if not token:
        return None
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id, User.is_active == True).first()


class RequireRole:
    """
    RBAC dependency factory enforcing one or more permitted roles.
    Checks user.role and user_roles association.
    """

    def __init__(self, *allowed_roles: str):
        self.allowed_roles = set(allowed_roles)

    def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        user_roles = {current_user.role}
        if hasattr(current_user, "roles") and current_user.roles:
            for ur in current_user.roles:
                if hasattr(ur, "role") and ur.role:
                    user_roles.add(ur.role.name)

        if not user_roles.intersection(self.allowed_roles):
            raise ForbiddenException(
                f"Action forbidden for role '{current_user.role}'. "
                f"Permitted roles: {', '.join(sorted(self.allowed_roles))}"
            )
        return current_user


def require_roles(allowed_roles: List[str]) -> RequireRole:
    """Convenience factory returning a RequireRole dependency."""
    return RequireRole(*allowed_roles)


def validate_csrf(request: Request) -> bool:
    """
    Double-submit CSRF verification for mutating HTTP methods when authenticated via cookies.
    """
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # If request is using cookie session, enforce CSRF token header
        if "access_token" in request.cookies:
            csrf_cookie = request.cookies.get("csrf_token")
            csrf_header = request.headers.get("X-CSRF-Token")
            if not verify_csrf_token(csrf_header, csrf_cookie):
                raise ForbiddenException("CSRF token verification failed or token missing.")
    return True


# -----------------------------------------------------------------------------
# Resource-Based Access Control (ABAC) Helpers
# -----------------------------------------------------------------------------
def check_patient_resource_access(
    patient_id: str, current_user: User, db: Session
) -> Patient:
    """
    Enforces ABAC Patient isolation:
    - PATIENT: Can only access their own patient record.
    - RECEPTIONIST, DOCTOR, OWNER, SYSTEM_ADMIN: Can access patient demographics in clinic.
    - TV_DISPLAY: Strictly forbidden from accessing individual patient data.
    """
    if current_user.role == "TV_DISPLAY":
        raise ForbiddenException("Public waiting display clients cannot access patient records.")

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        from app.core.exceptions import NotFoundException
        raise NotFoundException("Patient", patient_id)

    # Scoped tenancy check
    if patient.clinic_id != current_user.clinic_id:
        raise ForbiddenException("Access denied to patient from another clinic facility.")

    # Patient isolation check
    if current_user.role == "PATIENT":
        is_own_record = (patient.user_id == current_user.id) or (patient.phone == current_user.phone)
        if not is_own_record:
            raise ForbiddenException("Access denied: Patients are strictly restricted to their own medical data.")

    return patient


def check_clinical_records_access(current_user: User) -> None:
    """
    Enforces strict clinical PHI boundaries (Special Rules 2.3 & Role Specifications):
    - DOCTOR: Permitted to access and document clinical consultations and prescriptions.
    - RECEPTIONIST: Strictly forbidden from clinical consultation notes (Special Rule 2.3).
    - OWNER: Administrative access only; no unrestricted clinical record access.
    - SYSTEM_ADMIN: Technical maintenance only; no clinical record access.
    - TV_DISPLAY: Public display only; strictly forbidden.
    - PATIENT: Directly accessing raw doctor cabin clinical endpoints is forbidden.
    """
    if current_user.role != "DOCTOR":
        raise ForbiddenException(
            f"Access to clinical consultation records is restricted to licensed DOCTORS. "
            f"Role '{current_user.role}' is not authorized to access clinical PHI."
        )
