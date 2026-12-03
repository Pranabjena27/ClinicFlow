"""
Health Check Schemas
"""

from typing import Dict
from pydantic import BaseModel, Field


class ComponentStatus(BaseModel):
    status: str = Field(description="Operational status: healthy, degraded, or down")
    details: str = Field(description="Contextual diagnostic message")


class HealthCheckData(BaseModel):
    service: str = "ClinicFlow Backend API"
    version: str = "1.0.0"
    environment: str = "development"
    timezone: str = "Asia/Kolkata"
    clinic_name: str = "Kalinga Multi-Specialty Health Centre"
    database: ComponentStatus
    components: Dict[str, ComponentStatus]

