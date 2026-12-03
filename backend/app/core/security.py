"""
ClinicFlow Security & Cryptography Module
Implements Argon2id password hashing (Rule 2.1), fallback verification,
JWT access & refresh tokens, and double-submit CSRF protection.
"""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import struct
import time
import uuid
from typing import Any, Dict, Optional
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
import bcrypt
from jose import JWTError, jwt
from app.core.config import settings

# Argon2id configuration per Rule 2.1:
# time cost 3, memory cost 64 MB (65536 KB), parallelism 4
argon2_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """
    Hashes a plaintext password using Argon2id with strict parameters:
    m=65536 (64 MB), t=3, p=4.
    """
    return argon2_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifies a plaintext password against stored hash.
    Supports Argon2id natively, with fallback verification for bcrypt hashes.
    """
    if not hashed_password or not plain_password:
        return False

    # Check for Argon2id hash prefix
    if hashed_password.startswith("$argon2"):
        try:
            return argon2_hasher.verify(hashed_password, plain_password)
        except (VerifyMismatchError, VerificationError):
            return False

    # Check for bcrypt hash prefix ($2a$, $2b$, $2y$)
    if hashed_password.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(
                plain_password.encode("utf-8"), hashed_password.encode("utf-8")
            )
        except Exception:
            return False

    return False


def create_access_token(
    data: Dict[str, Any], expires_delta: Optional[timedelta] = None
) -> str:
    """
    Generates a short-lived JWT access token (default 15 minutes).
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "iat": now, "type": "access"})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(
    data: Dict[str, Any], expires_delta: Optional[timedelta] = None
) -> str:
    """
    Generates a longer-lived JWT refresh token (default 7 days) with unique jti for rotation tracking.
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update(
        {
            "exp": expire,
            "iat": now,
            "type": "refresh",
            "jti": to_encode.get("jti") or uuid.uuid4().hex,
        }
    )
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_password_reset_token(user_id: str, clinic_id: Optional[str] = None) -> str:
    """Generates a dedicated single-purpose password reset JWT (never usable as access token)."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=15)
    payload = {
        "sub": user_id,
        "clinic_id": clinic_id,
        "type": "password_reset",
        "action": "password_reset",
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def hash_token(raw_token: str) -> str:
    """Returns a SHA-256 hex digest for storing refresh or reset tokens at rest."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_totp_secret() -> str:
    """Generates a 160-bit Base32 TOTP secret per RFC 4226/6238."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def compute_totp(secret_b32: str, counter: int) -> str:
    """Computes a 6-digit RFC 6238 TOTP code for a given Base32 secret and time step counter."""
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1000000
    return f"{code_int:06d}"


def verify_totp(secret_b32: str, code: str, window: int = 1) -> bool:
    """Verifies a 6-digit TOTP code across [-window, +window] 30-second steps using constant-time compare."""
    if not secret_b32 or not code or len(code) != 6 or not code.isdigit():
        return False
    current_step = int(time.time() // 30)
    for offset in range(-window, window + 1):
        expected = compute_totp(secret_b32, current_step + offset)
        if hmac.compare_digest(expected, code):
            return True
    return False


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Decodes and validates a JWT token. Returns None if invalid or expired.
    """
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        return payload
    except JWTError:
        return None


def generate_csrf_token() -> str:
    """
    Generates a high-entropy cryptographically secure CSRF token.
    """
    return secrets.token_urlsafe(32)


def verify_csrf_token(header_token: Optional[str], cookie_token: Optional[str]) -> bool:
    """
    Validates CSRF double-submit token using constant-time comparison.
    """
    if not header_token or not cookie_token:
        return False
    return hmac.compare_digest(header_token, cookie_token)
