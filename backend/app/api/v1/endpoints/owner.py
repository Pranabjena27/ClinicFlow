"""
Owner Dashboard API Endpoints
Covers:
- Screen 1: Daily, Weekly, and Monthly Operational Reports + Permitted CSV/JSON Export (zero PHI)
- Screen 2: Clinic Profile, Timings, Queue Policies, Appointment Limits, Language Defaults,
  Waiting Room Settings, Notification Preferences, and Receptionist/Staff Account Management.

Strict RBAC: Only OWNER, CLINIC_OWNER, SYSTEM_ADMIN, ADMIN may access management reports & settings.
"""

from datetime import date
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import RequireRole, validate_csrf
from app.database.session import get_db
from app.models.auth import User
from app.schemas.common import UnifiedResponse
from app.schemas.owner import (
    ClinicProfileResponse,
    ClinicProfileUpdate,
    ClinicSettingsResponse,
    ClinicSettingsUpdate,
    OwnerFullSettingsResponse,
    OwnerOperationalReportResponse,
    ReportPeriod,
    StaffAccountCreate,
    StaffAccountResponse,
    StaffAccountUpdate,
)
from app.services.audit import log_audit_event
from app.services.owner_service import OwnerService

router = APIRouter(prefix="/owner", tags=["Clinic Owner Administration & Reports"])

OWNER_ROLES = ("OWNER", "SYSTEM_ADMIN", "CLINIC_OWNER", "ADMIN")


def _get_client_ip(request: Optional[Request]) -> str:
    if request and request.client:
        return request.client.host
    return "127.0.0.1"


# ---------------------------------------------------------------------------
# Screen 1: Operational Reports (Daily / Weekly / Monthly + Export)
# ---------------------------------------------------------------------------

@router.get(
    "/reports",
    response_model=UnifiedResponse[OwnerOperationalReportResponse],
    summary="Generate Daily, Weekly, or Monthly operational clinic report from DB records",
)
def get_operational_report(
    response: Response,
    period: ReportPeriod = Query(default="DAILY"),
    target_date: Optional[date] = Query(default=None),
    doctor_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    report = OwnerService.generate_operational_report(
        db=db,
        clinic_id=current_user.clinic_id,
        period=period,
        target_date=target_date,
        doctor_id=doctor_id,
    )
    return UnifiedResponse(
        success=True,
        data=report,
        message=f"{period.title()} operational report generated successfully.",
    )


@router.get(
    "/reports/export",
    summary="Export permitted aggregate operational report (CSV or JSON) with audit log",
)
def export_operational_report(
    request: Request,
    period: ReportPeriod = Query(default="DAILY"),
    target_date: Optional[date] = Query(default=None),
    doctor_id: Optional[str] = Query(default=None),
    export_format: Literal["csv", "json"] = Query(default="csv"),
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
):
    report = OwnerService.generate_operational_report(
        db=db,
        clinic_id=current_user.clinic_id,
        period=period,
        target_date=target_date,
        doctor_id=doctor_id,
    )

    log_audit_event(
        db,
        action="OWNER_REPORT_EXPORTED",
        resource_type="OperationalReport",
        resource_id=f"{period}:{report.start_date.isoformat()}:{report.end_date.isoformat()}",
        user_id=current_user.id,
        user_role=current_user.role,
        client_ip=_get_client_ip(request),
        clinic_id=current_user.clinic_id,
        details={
            "period": period,
            "start_date": report.start_date.isoformat(),
            "end_date": report.end_date.isoformat(),
            "doctor_id": doctor_id,
            "format": export_format,
        },
    )
    db.commit()

    filename_base = f"clinicflow-{period.lower()}-report-{report.start_date.isoformat()}"
    if export_format == "csv":
        csv_text = OwnerService.export_report_csv(report)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename_base}.csv"',
                "Cache-Control": "no-store, no-cache, must-revalidate, private",
            },
        )

    return JSONResponse(
        content=report.model_dump(mode="json"),
        headers={
            "Content-Disposition": f'attachment; filename="{filename_base}.json"',
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
        },
    )


# ---------------------------------------------------------------------------
# Screen 2: Clinic Profile, Timings & Settings
# ---------------------------------------------------------------------------

@router.get(
    "/settings",
    response_model=UnifiedResponse[OwnerFullSettingsResponse],
    summary="Retrieve Clinic Profile, Timings, Queue Policies, Limits, Languages, Waiting Room & Notifications",
)
def get_owner_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
):
    settings_bundle = OwnerService.get_full_settings(db=db, clinic_id=current_user.clinic_id)
    return UnifiedResponse(
        success=True,
        data=settings_bundle,
        message="Clinic settings and profile retrieved.",
    )


@router.patch(
    "/clinic-profile",
    response_model=UnifiedResponse[ClinicProfileResponse],
    summary="Update clinic profile, address, opening/closing timings, and working days",
)
def update_clinic_profile(
    payload: ClinicProfileUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
    _csrf: bool = Depends(validate_csrf),
):
    updated = OwnerService.update_clinic_profile(
        db=db,
        clinic_id=current_user.clinic_id,
        payload=payload,
        current_user=current_user,
        client_ip=_get_client_ip(request),
    )
    return UnifiedResponse(
        success=True,
        data=updated,
        message="Clinic profile and timings updated successfully.",
    )


@router.patch(
    "/settings",
    response_model=UnifiedResponse[ClinicSettingsResponse],
    summary="Update queue policies, appointment limits, language defaults, waiting room & notification preferences",
)
def update_clinic_settings(
    payload: ClinicSettingsUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
    _csrf: bool = Depends(validate_csrf),
):
    updated = OwnerService.update_clinic_settings(
        db=db,
        clinic_id=current_user.clinic_id,
        payload=payload,
        current_user=current_user,
        client_ip=_get_client_ip(request),
    )
    return UnifiedResponse(
        success=True,
        data=updated,
        message="Operational clinic settings saved.",
    )


# ---------------------------------------------------------------------------
# Screen 2: Receptionist & Staff Account Management
# ---------------------------------------------------------------------------

@router.get(
    "/staff",
    response_model=UnifiedResponse[List[StaffAccountResponse]],
    summary="List clinic receptionist, nurse, TV display, and admin accounts",
)
def list_staff_accounts(
    role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
):
    staff = OwnerService.list_staff_accounts(
        db=db, clinic_id=current_user.clinic_id, role_filter=role
    )
    return UnifiedResponse(success=True, data=staff, message="Staff accounts retrieved.")


@router.post(
    "/staff",
    response_model=UnifiedResponse[StaffAccountResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new receptionist or administrative staff account",
)
def create_staff_account(
    payload: StaffAccountCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
    _csrf: bool = Depends(validate_csrf),
):
    created = OwnerService.create_staff_account(
        db=db,
        clinic_id=current_user.clinic_id,
        payload=payload,
        current_user=current_user,
        client_ip=_get_client_ip(request),
    )
    return UnifiedResponse(
        success=True,
        data=created,
        message=f"Staff account '{created.full_name}' created successfully.",
    )


@router.patch(
    "/staff/{user_id}",
    response_model=UnifiedResponse[StaffAccountResponse],
    summary="Update receptionist/staff profile details or toggle active status",
)
def update_staff_account(
    user_id: str,
    payload: StaffAccountUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(*OWNER_ROLES)),
    _csrf: bool = Depends(validate_csrf),
):
    updated = OwnerService.update_staff_account(
        db=db,
        clinic_id=current_user.clinic_id,
        user_id=user_id,
        payload=payload,
        current_user=current_user,
        client_ip=_get_client_ip(request),
    )
    return UnifiedResponse(
        success=True,
        data=updated,
        message=f"Staff account '{updated.full_name}' updated.",
    )
