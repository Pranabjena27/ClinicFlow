"""
API v1 Router Aggregator
"""

from fastapi import APIRouter
from app.api.v1.endpoints import (
    appointments,
    auth,
    consultations,
    doctors,
    health,
    notifications,
    owner,
    patients,
    prescriptions,
    queues,
    rbac_demo,
    specialties,
    tv_displays,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router, tags=["Health & Diagnostics"])
api_v1_router.include_router(auth.router)
api_v1_router.include_router(rbac_demo.router)
api_v1_router.include_router(specialties.router)
api_v1_router.include_router(doctors.router)
api_v1_router.include_router(owner.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(patients.router)
api_v1_router.include_router(appointments.router, prefix="/appointments", tags=["Appointments"])
api_v1_router.include_router(consultations.router, prefix="/consultations", tags=["Clinical Consultations & EMR"])
api_v1_router.include_router(prescriptions.router, prefix="/prescriptions", tags=["Digital Prescriptions"])
api_v1_router.include_router(tv_displays.router)
api_v1_router.include_router(queues.router)
api_v1_router.add_api_websocket_route("/ws/queue", queues.queue_websocket_endpoint)


