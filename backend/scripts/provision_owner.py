"""
Safe Production First-Owner Account Provisioning Utility.

Guarantees:
- Never creates a public default admin account or uses development passwords.
- Enforces high-entropy password complexity (>= 12 chars, mixed classes).
- Refuses to silently overwrite or duplicate existing clinic OWNER accounts.
- Wraps clinic creation, default clinic settings, RBAC roles, OWNER user creation,
  and audit logging inside a single atomic SQL transaction.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import getpass
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import hash_password  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.models.auth import Role, User, UserRole  # noqa: E402
from app.models.clinic import Clinic, ClinicSetting  # noqa: E402
from app.services.audit import log_audit_event  # noqa: E402


FORBIDDEN_DEFAULT_PASSWORDS = frozenset(
    {
        "clinicflow@2026",
        "password",
        "password123",
        "admin@123",
        "changeme123",
    }
)

BASELINE_ROLES: tuple[tuple[str, str], ...] = (
    ("OWNER", "Clinic Owner with full operational settings, staff, and analytics privileges"),
    ("DOCTOR", "Licensed Consulting Physician with consultation, EMR, and queue control access"),
    ("RECEPTIONIST", "Front Desk Receptionist for intake, check-in, and queue token dispatch"),
    ("NURSE", "Clinical Triage Nurse for vital signs and queue coordination"),
    ("PATIENT", "Registered Patient with online booking and live token tracking access"),
    ("TV_DISPLAY", "Restricted read-only public waiting room display screen account"),
    ("SYSTEM_ADMIN", "Technical Infrastructure Administrator for maintenance and security ops"),
)


@dataclass(frozen=True)
class ProvisioningResult:
    """Non-secret summary returned after provisioning the initial clinic owner."""

    clinic_id: str
    clinic_name: str
    owner_user_id: str
    owner_phone: str
    owner_email: Optional[str]
    role: str


def validate_owner_password(raw_password: str) -> None:
    """Enforce strong passphrase rules and block known development passwords."""
    if not raw_password or len(raw_password) < 12:
        raise ValueError("Owner password must be at least 12 characters long.")
    if raw_password.strip().lower() in FORBIDDEN_DEFAULT_PASSWORDS:
        raise ValueError("Development or common default passwords are prohibited in production.")
    has_upper = any(c.isupper() for c in raw_password)
    has_lower = any(c.islower() for c in raw_password)
    has_digit = any(c.isdigit() for c in raw_password)
    has_symbol = any(not c.isalnum() for c in raw_password)
    if not (has_upper and has_lower and has_digit and has_symbol):
        raise ValueError(
            "Owner password must include uppercase, lowercase, numeric, and special characters."
        )


def _ensure_roles_exist(db: Session) -> dict[str, Role]:
    """Ensure baseline RBAC roles exist cleanly without duplicating rows."""
    role_map: dict[str, Role] = {}
    for role_name, description in BASELINE_ROLES:
        existing = db.query(Role).filter(Role.name == role_name).first()
        if existing:
            role_map[role_name] = existing
        else:
            role = Role(id=str(uuid.uuid4()), name=role_name, description=description)
            db.add(role)
            db.flush()
            role_map[role_name] = role
    return role_map


def provision_first_owner(
    db: Session,
    *,
    clinic_name: str,
    clinic_reg_no: str,
    clinic_phone: str,
    clinic_address: str,
    owner_name: str,
    owner_phone: str,
    owner_email: Optional[str],
    owner_password: str,
    clinic_email: Optional[str] = None,
) -> ProvisioningResult:
    """
    Atomically initialize clinic baseline records and provision the first OWNER user.
    Refuses execution if an OWNER account already exists for the clinic.
    """
    validate_owner_password(owner_password)

    clean_phone = owner_phone.strip()
    clean_email = (owner_email or "").strip().lower()
    if not clean_phone:
        raise ValueError("owner_phone is required.")
    if not clean_email and not (clinic_email and clinic_email.strip()):
        raise ValueError("owner_email or clinic_email is required for clinic records.")
    resolved_clinic_email = (clinic_email or clean_email).strip().lower()

    clinic = (
        db.query(Clinic)
        .filter(Clinic.registration_number == clinic_reg_no.strip())
        .first()
    )
    if clinic:
        existing_owner = (
            db.query(User)
            .filter(User.clinic_id == clinic.id, User.role == "OWNER")
            .first()
        )
        if existing_owner:
            raise RuntimeError(
                f"Clinic '{clinic.name}' already has a provisioned OWNER account "
                f"({existing_owner.phone}). Refusing automatic overwrite."
            )
    else:
        clinic = Clinic(
            id=str(uuid.uuid4()),
            name=clinic_name.strip(),
            registration_number=clinic_reg_no.strip(),
            phone=clinic_phone.strip(),
            email=resolved_clinic_email,
            address=clinic_address.strip(),
            timezone="Asia/Kolkata",
            is_active=True,
        )
        db.add(clinic)
        db.flush()
        db.add(ClinicSetting(clinic_id=clinic.id))
        db.flush()

    duplicate_user = db.query(User).filter(User.phone == clean_phone).first()
    if duplicate_user:
        raise RuntimeError(f"User with phone '{clean_phone}' already exists.")
    if clean_email and db.query(User).filter(User.email == clean_email).first():
        raise RuntimeError(f"User with email '{clean_email}' already exists.")

    roles_map = _ensure_roles_exist(db)
    owner_user = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        full_name=owner_name.strip(),
        phone=clean_phone,
        email=clean_email,
        hashed_password=hash_password(owner_password),
        role="OWNER",
        is_active=True,
    )
    db.add(owner_user)
    db.flush()

    db.add(
        UserRole(
            id=str(uuid.uuid4()),
            user_id=owner_user.id,
            role_id=roles_map["OWNER"].id,
            clinic_id=clinic.id,
        )
    )

    log_audit_event(
        db=db,
        action="INITIAL_OWNER_PROVISIONED",
        resource_type="User",
        resource_id=owner_user.id,
        user_id=owner_user.id,
        user_role="OWNER",
        clinic_id=clinic.id,
        details={
            "clinic_registration_number": clinic.registration_number,
            "owner_phone": clean_phone,
        },
    )
    db.commit()

    return ProvisioningResult(
        clinic_id=clinic.id,
        clinic_name=clinic.name,
        owner_user_id=owner_user.id,
        owner_phone=owner_user.phone,
        owner_email=owner_user.email,
        role=owner_user.role,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision ClinicFlow's initial production OWNER account.")
    parser.add_argument("--clinic-name", required=True, help="Registered clinic display name")
    parser.add_argument("--clinic-reg-no", required=True, help="Official clinical registration number")
    parser.add_argument("--clinic-phone", required=True, help="Clinic reception phone number")
    parser.add_argument("--clinic-address", required=True, help="Clinic physical street address")
    parser.add_argument("--owner-name", required=True, help="Initial owner full name")
    parser.add_argument("--owner-phone", required=True, help="Initial owner login phone (+91...)")
    parser.add_argument("--owner-email", required=True, help="Initial owner login email")
    args = parser.parse_args()

    env_pw = os.environ.get("OWNER_INITIAL_PASSWORD")
    if env_pw:
        raw_password = env_pw
    else:
        pw1 = getpass.getpass("Enter strong initial OWNER password (>=12 chars, mixed classes): ")
        pw2 = getpass.getpass("Confirm initial OWNER password: ")
        if pw1 != pw2:
            raise SystemExit("ERROR: Passwords do not match.")
        raw_password = pw1

    db = SessionLocal()
    try:
        result = provision_first_owner(
            db,
            clinic_name=args.clinic_name,
            clinic_reg_no=args.clinic_reg_no,
            clinic_phone=args.clinic_phone,
            clinic_address=args.clinic_address,
            owner_name=args.owner_name,
            owner_phone=args.owner_phone,
            owner_email=args.owner_email,
            owner_password=raw_password,
        )
        print(json.dumps(asdict(result), indent=2))
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
