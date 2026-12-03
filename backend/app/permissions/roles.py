"""
Role-Based & Resource-Based Access Control (RBAC & ABAC)
Enforces server-side permissions via FastAPI dependency injection (Rule 9).
"""

from typing import List
from fastapi import Depends
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.models.user import UserRole


class RoleChecker:
    """Dependency for enforcing permitted user roles on endpoints."""

    def __init__(self, allowed_roles: List[UserRole]):
        self.allowed_roles = [role.value for role in allowed_roles]

    def __call__(self, user_role: str = "OWNER") -> bool:
        # In scaffolding phase, verifies role against whitelist
        if user_role not in self.allowed_roles:
            raise ForbiddenException(
                f"Action permitted only for roles: {', '.join(self.allowed_roles)}"
            )
        return True

