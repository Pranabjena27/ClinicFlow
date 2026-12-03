"""
Pydantic v2 Schemas for Waiting Room TV Display Configuration
Supports Owner-managed multi-doctor filtering, layout modes, and announcements.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class TVLayoutMode(str, Enum):
    SINGLE_DOCTOR = "SINGLE_DOCTOR"
    TWO_DOCTORS = "TWO_DOCTORS"
    MULTI_COLUMN = "MULTI_COLUMN"


class TVDisplayConfigCreate(BaseModel):
    screen_code: str = Field(..., min_length=2, max_length=50, description="Unique screen code e.g. LOBBY-MAIN")
    display_name: str = Field(..., min_length=2, max_length=120, description="Human-readable TV screen location name")
    layout_mode: TVLayoutMode = Field(default=TVLayoutMode.MULTI_COLUMN)
    visible_doctor_ids: List[str] = Field(
        default_factory=list,
        description="List of doctor IDs visible on this TV; empty list displays all active clinic doctors",
    )
    announcement_text: Optional[str] = Field(default=None, max_length=1000)
    announcement_enabled: bool = Field(default=False)
    show_masked_patient_name: bool = Field(default=True)
    is_active: bool = Field(default=True)


class TVDisplayConfigUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    layout_mode: Optional[TVLayoutMode] = None
    visible_doctor_ids: Optional[List[str]] = None
    announcement_text: Optional[str] = Field(default=None, max_length=1000)
    announcement_enabled: Optional[bool] = None
    show_masked_patient_name: Optional[bool] = None
    is_active: Optional[bool] = None


class TVDisplayConfigResponse(BaseModel):
    id: str
    clinic_id: str
    screen_code: str
    display_name: str
    layout_mode: TVLayoutMode
    visible_doctor_ids: List[str] = Field(default_factory=list)
    announcement_text: Optional[str] = None
    announcement_enabled: bool
    show_masked_patient_name: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
