"""
User Account Model and Role Enum
"""

from enum import Enum
from app.models.auth import User, UserRole as UserRoleModel

class UserRole(str, Enum):
    """System RBAC role enumeration."""
    OWNER = "OWNER"
    DOCTOR = "DOCTOR"
    RECEPTIONIST = "RECEPTIONIST"
    NURSE = "NURSE"
    PATIENT = "PATIENT"
    TV_DISPLAY = "TV_DISPLAY"
    SYSTEM_ADMIN = "SYSTEM_ADMIN"

__all__ = ["User", "UserRole", "UserRoleModel"]
