"""
Authentication & RBAC Pydantic Schemas
Strictly validated data models for credentials, tokens, registration, and user profiles.
"""

from datetime import date
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials payload for user authentication."""
    identifier: str = Field(..., description="Mobile number or email address", min_length=4, max_length=255)
    password: str = Field(..., description="Plaintext password", min_length=6, max_length=128)


class UserProfileResponse(BaseModel):
    """Sanitized public profile of the authenticated user."""
    id: str
    full_name: str
    email: Optional[str] = None
    phone: str
    role: str
    clinic_id: str
    clinic_name: str
    doctor_id: Optional[str] = None
    patient_id: Optional[str] = None
    patient_uhid: Optional[str] = None
    is_active: bool
    permissions: List[str] = []


class TokenResponse(BaseModel):
    """Metadata response confirming authentication and session cookie issuance."""
    token_type: str = "bearer"
    expires_in_minutes: int = 15
    user: UserProfileResponse
    clinic_id: str
    message: str = "Authentication successful. Secure session cookies established."


class PatientRegistrationRequest(BaseModel):
    """Public self-registration schema for patients."""
    clinic_id: Optional[str] = None
    full_name: str = Field(..., min_length=2, max_length=255)
    gender: str = Field(..., description="MALE, FEMALE, or OTHER")
    phone: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=6, max_length=128)
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = None
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    blood_group: Optional[str] = None
    known_allergies: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None


class StaffUserCreateRequest(BaseModel):
    """Authorized creation of staff accounts (Owner or System Admin only)."""
    full_name: str = Field(..., min_length=2, max_length=255)
    email: Optional[EmailStr] = None
    phone: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(..., description="DOCTOR, RECEPTIONIST, NURSE, TV_DISPLAY, SYSTEM_ADMIN, OWNER")
    # Optional fields required if creating a Doctor profile
    medical_reg_no: Optional[str] = None
    qualification: Optional[str] = None
    room_number: Optional[str] = None
    consultation_fee: Optional[float] = 0.00
    specialty_id: Optional[str] = None


class AccountStatusUpdateRequest(BaseModel):
    """Activation / deactivation payload."""
    is_active: bool = Field(..., description="True to activate, False to deactivate")
    reason: Optional[str] = Field(None, max_length=255)


class PasswordResetRequest(BaseModel):
    """Initiates a password reset flow."""
    identifier: str = Field(..., description="Mobile number or email address")


class PasswordResetConfirm(BaseModel):
    """Completes password reset using cryptographic token."""
    reset_token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=6, max_length=128)


class MFASetupResponse(BaseModel):
    """Multi-factor authentication initialization parameters."""
    enabled: bool = True
    secret: str
    totp_uri: str
    backup_codes: List[str]


class MFAVerifyRequest(BaseModel):
    """MFA verification code."""
    code: str = Field(..., min_length=6, max_length=8)

