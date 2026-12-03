"""
Health Check API Endpoint
Probes database and backend service diagnostics.
"""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from app.schemas.common import UnifiedResponse
from app.schemas.health import HealthCheckData
from app.services.health import HealthService

router = APIRouter()


@router.get("/health", response_model=UnifiedResponse[HealthCheckData])
def get_health():
    """Returns the operational status of the API and its underlying subsystems."""
    health_data = HealthService.get_system_health()
    if health_data.database.status != "healthy":
        payload = UnifiedResponse(
            success=False,
            data=health_data,
            message="Database connectivity degraded",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )
    return UnifiedResponse(
        success=True,
        data=health_data,
        message="ClinicFlow subsystems operational",
    )

