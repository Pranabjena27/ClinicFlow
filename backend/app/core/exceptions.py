"""
ClinicFlow Domain Exceptions & Error Models
"""

from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status


class ClinicFlowException(HTTPException):
    """Base exception for all ClinicFlow domain errors."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Optional[List[Dict[str, Any]]] = None,
    ):
        super().__init__(
            status_code=status_code,
            detail={"code": code, "message": message, "details": details or []},
        )
        self.code = code
        self.message = message
        self.details = details or []


class UnauthorizedException(ClinicFlowException):
    def __init__(self, message: str = "Invalid or expired authentication credentials"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message=message,
        )


class ForbiddenException(ClinicFlowException):
    def __init__(self, message: str = "Access forbidden for current user role"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message=message,
        )


class NotFoundException(ClinicFlowException):
    def __init__(self, resource: str, identifier: Any):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="RESOURCE_NOT_FOUND",
            message=f"{resource} with identifier '{identifier}' was not found",
        )


class ConflictException(ClinicFlowException):
    def __init__(self, message: str, details: Optional[List[Dict[str, Any]]] = None):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="RESOURCE_CONFLICT",
            message=message,
            details=details,
        )


class BadRequestException(ClinicFlowException):
    def __init__(self, message: str, details: Optional[List[Dict[str, Any]]] = None):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="BAD_REQUEST",
            message=message,
            details=details,
        )


class RateLimitException(ClinicFlowException):
    def __init__(self, retry_after: int = 900, message: Optional[str] = None):
        msg = (
            message
            or f"Too many failed login attempts. Account temporarily locked for {retry_after // 60} minutes."
        )
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="RATE_LIMIT_EXCEEDED",
            message=msg,
            details=[{"retry_after_seconds": retry_after}],
        )

