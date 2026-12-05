from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import domain

VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")  # VINs never use I, O or Q
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

RoleName = Literal["driver", "mechanic", "manager"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ auth
class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: RoleName
    is_active: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth token type, not a secret
    user: UserOut


class UserCreate(BaseModel):
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=2, max_length=120)
    role: RoleName
    password: str = Field(min_length=12, max_length=200)

    @field_validator("email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("not a valid email address")
        return v


# -------------------------------------------------------------- vehicles
class VehicleCreate(BaseModel):
    unit_number: str = Field(min_length=1, max_length=20)
    vin: str
    make: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=40)
    year: int = Field(ge=1980, le=2100)
    odometer: int = Field(default=0, ge=0)

    @field_validator("vin")
    @classmethod
    def valid_vin(cls, v: str) -> str:
        v = v.strip().upper()
        if not VIN_RE.match(v):
            raise ValueError("VIN must be 17 characters (letters except I, O, Q, and digits)")
        return v


class VehicleOut(ORM):
    id: int
    unit_number: str
    vin: str
    make: str
    model: str
    year: int
    odometer: int
    status: str


class DispatchCheckOut(BaseModel):
    vehicle_id: int
    unit_number: str
    status: str
    dispatchable: bool
    reasons: list[str]
    warnings: list[str]


# ----------------------------------------------------------- inspections
class ChecklistItemOut(BaseModel):
    code: str
    label: str
    severity: str


class InspectionItemIn(BaseModel):
    item_code: str
    passed: bool
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def failed_needs_note(self) -> InspectionItemIn:
        if not self.passed and not (self.note or "").strip():
            raise ValueError(f"'{self.item_code}' failed: describe the problem in a note")
        return self


class InspectionCreate(BaseModel):
    vehicle_id: int
    type: Literal["pre_trip", "post_trip"]
    odometer: int = Field(ge=0, le=5_000_000)
    notes: str | None = Field(default=None, max_length=2000)
    items: list[InspectionItemIn]

    @model_validator(mode="after")
    def complete_checklist(self) -> InspectionCreate:
        domain.validate_checklist(i.item_code for i in self.items)
        return self


class InspectionItemOut(ORM):
    item_code: str
    passed: bool
    note: str | None


class DefectOut(ORM):
    id: int
    item_code: str
    severity: str
    description: str
    status: str
    work_order_id: int | None


class InspectionOut(ORM):
    id: int
    vehicle_id: int
    driver_id: int
    type: str
    odometer: int
    notes: str | None
    created_at: datetime
    items: list[InspectionItemOut]
    defects: list[DefectOut]


# ----------------------------------------------------------- work orders
class WorkOrderTransition(BaseModel):
    action: Literal["start", "complete", "cancel"]
    notes: str | None = Field(default=None, max_length=2000)


class WorkOrderOut(ORM):
    id: int
    vehicle_id: int
    unit_number: str
    status: str
    priority: str
    opened_by_id: int
    assigned_to_id: int | None
    repair_notes: str | None
    cancel_reason: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    driver_ack_at: datetime | None
    defects: list[DefectOut]

    @model_validator(mode="before")
    @classmethod
    def flatten_vehicle(cls, data: Any) -> Any:
        if hasattr(data, "vehicle"):  # ORM object
            return {
                **{k: getattr(data, k) for k in cls.model_fields if k != "unit_number"},
                "unit_number": data.vehicle.unit_number,
            }
        return data


# ----------------------------------------------------------------- audit
class AuditOut(ORM):
    id: int
    at: datetime
    actor_id: int | None
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: int
    before: dict[str, Any] | None
    after: dict[str, Any] | None
