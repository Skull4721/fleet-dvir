"""Business rules, kept free of FastAPI and SQLAlchemy so they are easy to test.

Everything that decides *what is allowed* lives here: the inspection checklist,
the role/permission matrix, the work-order state machine, and how a vehicle's
status and dispatchability are derived from its open defects.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class Role(StrEnum):
    DRIVER = "driver"
    MECHANIC = "mechanic"
    MANAGER = "manager"


class VehicleStatus(StrEnum):
    IN_SERVICE = "in_service"
    NEEDS_ATTENTION = "needs_attention"  # minor defects, still dispatchable
    OUT_OF_SERVICE = "out_of_service"  # critical defect open, must not be dispatched
    RETIRED = "retired"


class Severity(StrEnum):
    CRITICAL = "critical"
    MINOR = "minor"


# --------------------------------------------------------------- checklist
@dataclass(frozen=True)
class ChecklistItem:
    code: str
    label: str
    severity: Severity  # severity of a defect found on this item


# Based on the parts and accessories a driver's vehicle inspection report
# must cover (FMCSA 49 CFR 396.11), plus a few common fleet additions.
CHECKLIST: tuple[ChecklistItem, ...] = (
    ChecklistItem("service_brakes", "Service brakes (incl. trailer brake connections)", Severity.CRITICAL),
    ChecklistItem("parking_brake", "Parking brake", Severity.CRITICAL),
    ChecklistItem("steering", "Steering mechanism", Severity.CRITICAL),
    ChecklistItem("tires", "Tires", Severity.CRITICAL),
    ChecklistItem("wheels_rims", "Wheels and rims", Severity.CRITICAL),
    ChecklistItem("coupling", "Coupling devices / fifth wheel", Severity.CRITICAL),
    ChecklistItem("lights", "Lighting devices and reflectors", Severity.CRITICAL),
    ChecklistItem("air_lines", "Air lines and glad hands", Severity.CRITICAL),
    ChecklistItem("horn", "Horn", Severity.MINOR),
    ChecklistItem("wipers", "Windshield wipers", Severity.MINOR),
    ChecklistItem("mirrors", "Rear vision mirrors", Severity.MINOR),
    ChecklistItem("emergency_equipment", "Emergency equipment (triangles, extinguisher)", Severity.MINOR),
    ChecklistItem("fluid_leaks", "Fluid leaks (oil, coolant, fuel)", Severity.MINOR),
)
CHECKLIST_BY_CODE = {item.code: item for item in CHECKLIST}


class ChecklistError(ValueError):
    pass


def validate_checklist(codes: Iterable[str]) -> None:
    """Every checklist item must be answered exactly once."""
    codes = list(codes)
    unknown = sorted(set(codes) - CHECKLIST_BY_CODE.keys())
    if unknown:
        raise ChecklistError(f"unknown checklist items: {', '.join(unknown)}")
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    if dupes:
        raise ChecklistError(f"checklist items answered more than once: {', '.join(dupes)}")
    missing = [c.code for c in CHECKLIST if c.code not in codes]
    if missing:
        raise ChecklistError(f"checklist items not answered: {', '.join(missing)}")


@dataclass(frozen=True)
class NewDefect:
    item_code: str
    severity: Severity
    description: str


def defects_from_results(results: Iterable[tuple[str, bool, str | None]]) -> list[NewDefect]:
    """(item_code, passed, note) -> defects for every failed item."""
    defects = []
    for code, passed, note in results:
        if not passed:
            item = CHECKLIST_BY_CODE[code]
            defects.append(NewDefect(code, item.severity, note or item.label))
    return defects


# ------------------------------------------------------------- permissions
ALL_ROLES = frozenset(Role)

PERMISSIONS: dict[str, frozenset[Role]] = {
    "vehicle:read": ALL_ROLES,
    "vehicle:write": frozenset({Role.MANAGER}),
    "inspection:create": frozenset({Role.DRIVER}),
    "inspection:read_all": frozenset({Role.MECHANIC, Role.MANAGER}),
    "inspection:read_own": frozenset({Role.DRIVER}),
    "work_order:read": ALL_ROLES,
    "work_order:work": frozenset({Role.MECHANIC}),
    "work_order:cancel": frozenset({Role.MANAGER}),
    "work_order:acknowledge": frozenset({Role.DRIVER}),
    "user:manage": frozenset({Role.MANAGER}),
    "audit:read": frozenset({Role.MANAGER}),
}


def can(role: str, permission: str) -> bool:
    if permission not in PERMISSIONS:
        raise KeyError(f"unknown permission {permission!r}")  # typo guard
    return role in PERMISSIONS[permission]


# ----------------------------------------------------- work-order lifecycle
class WorkOrderStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


TRANSITIONS: dict[tuple[str, str], WorkOrderStatus] = {
    (WorkOrderStatus.OPEN, "start"): WorkOrderStatus.IN_PROGRESS,
    (WorkOrderStatus.IN_PROGRESS, "complete"): WorkOrderStatus.COMPLETED,
    (WorkOrderStatus.OPEN, "cancel"): WorkOrderStatus.CANCELLED,
    (WorkOrderStatus.IN_PROGRESS, "cancel"): WorkOrderStatus.CANCELLED,
}
ACTION_PERMISSION = {
    "start": "work_order:work",
    "complete": "work_order:work",
    "cancel": "work_order:cancel",
}
NOTES_REQUIRED = {"complete", "cancel"}


class TransitionError(Exception):
    """The requested change is not valid from the current state."""


class PermissionDenied(Exception):
    pass


def next_work_order_status(current: str, action: str, role: str, notes: str | None) -> WorkOrderStatus:
    if action not in ACTION_PERMISSION:
        raise TransitionError(f"unknown action '{action}'")
    if not can(role, ACTION_PERMISSION[action]):
        raise PermissionDenied(f"role '{role}' cannot {action} work orders")
    target = TRANSITIONS.get((current, action))
    if target is None:
        raise TransitionError(f"cannot {action} a work order that is {current}")
    if action in NOTES_REQUIRED and len((notes or "").strip()) < 5:
        what = "what was repaired" if action == "complete" else "why it's being cancelled"
        raise TransitionError(f"Add a note saying {what} (at least 5 characters).")
    return target


# ------------------------------------------------------ vehicle status rules
def vehicle_status(open_defect_severities: Iterable[str], retired: bool = False) -> VehicleStatus:
    if retired:
        return VehicleStatus.RETIRED
    severities = set(open_defect_severities)
    if Severity.CRITICAL in severities:
        return VehicleStatus.OUT_OF_SERVICE
    if Severity.MINOR in severities:
        return VehicleStatus.NEEDS_ATTENTION
    return VehicleStatus.IN_SERVICE


@dataclass(frozen=True)
class DispatchDecision:
    dispatchable: bool
    reasons: list[str]  # blockers
    warnings: list[str]  # allowed, but someone should know


INSPECTION_FRESHNESS = timedelta(hours=24)


def dispatch_check(
    status: str,
    open_defects: list[tuple[str, str]],  # (severity, description)
    last_inspection_at: datetime | None,
    now: datetime,
) -> DispatchDecision:
    reasons: list[str] = []
    warnings: list[str] = []
    if status == VehicleStatus.RETIRED:
        reasons.append("Vehicle is retired.")
    for severity, description in open_defects:
        if severity == Severity.CRITICAL:
            reasons.append(f"Open critical defect: {description}")
        else:
            warnings.append(f"Open minor defect: {description}")
    if last_inspection_at is None:
        warnings.append("No inspection on record.")
    elif now - last_inspection_at > INSPECTION_FRESHNESS:
        warnings.append("No inspection in the last 24 hours.")
    return DispatchDecision(dispatchable=not reasons, reasons=reasons, warnings=warnings)
