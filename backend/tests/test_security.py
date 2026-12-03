"""
Security & Token Cryptography Tests
"""

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_token,
)


def test_password_hashing_and_verification():
    raw_pass = "ClinicSecure2026!#"
    hashed = hash_password(raw_pass)
    assert hashed != raw_pass
    assert verify_password(raw_pass, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_jwt_access_token_creation_and_decoding():
    payload = {"sub": "user-1234", "role": "DOCTOR", "clinic_id": "clinic-99"}
    token = create_access_token(payload)
    decoded = decode_token(token)
    assert decoded is not None
    assert decoded["sub"] == "user-1234"
    assert decoded["role"] == "DOCTOR"
    assert decoded["clinic_id"] == "clinic-99"
    assert "exp" in decoded

