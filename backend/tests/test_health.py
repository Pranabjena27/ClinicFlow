"""
Health Endpoint & Diagnostic Verification Tests
Directly verifies health service, models, database connectivity, and response envelope.
"""

from app.api.v1.endpoints.health import get_health
from app.database.session import check_db_connection
from app.main import root_health
from app.schemas.health import HealthCheckData
from app.services.health import HealthService


def test_database_connection_probe():
    """Verify database connection probe returns True."""
    assert check_db_connection() is True


def test_health_service_diagnostics():
    """Verify health service diagnostic aggregations."""
    health_data = HealthService.get_system_health()
    assert isinstance(health_data, HealthCheckData)
    assert health_data.service == "ClinicFlow API"
    assert health_data.timezone == "Asia/Kolkata"
    assert health_data.database.status == "healthy"
    assert "Database engine connection verified" in health_data.database.details
    assert "queue_engine" in health_data.components
    assert health_data.components["queue_engine"].status == "healthy"
    assert health_data.components["websocket_hub"].status == "healthy"
    assert health_data.components["audit_logger"].status == "healthy"


def test_root_health_endpoint():
    """Verify top-level /health endpoint handler."""
    response = root_health()
    assert response.success is True
    assert response.message == "ClinicFlow system operational"
    assert response.data is not None
    assert response.data.database.status == "healthy"
    assert response.meta.timestamp is not None


def test_api_v1_health_endpoint():
    """Verify versioned /api/v1/health endpoint handler."""
    response = get_health()
    assert response.success is True
    assert response.message == "ClinicFlow subsystems operational"
    assert response.data is not None
    assert response.data.clinic_name == "Kalinga Multi-Specialty Health Centre"
    assert response.data.database.status == "healthy"
