"""Use cases. Each public function is one transaction: it validates, changes
data, writes audit entries, and commits — or raises and changes nothing."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, domain
from .errors import Conflict, NotFound
from .models import Defect, Inspection, InspectionItem, User, Vehicle, WorkOrder
from .schemas import InspectionCreate

WO_FIELDS = ("status", "repair_notes", "cancel_reason", "started_at", "completed_at")


def _now() -> datetime:
    return datetime.now(UTC)


def _refresh_vehicle_status(db: Session, actor: User, vehicle: Vehicle) -> None:
    db.flush()
    severities = db.scalars(
        select(Defect.severity).where(Defect.vehicle_id == vehicle.id, Defect.status == "open")
    ).all()
    new_status = domain.vehicle_status(severities, retired=vehicle.status == "retired")
    if new_status != vehicle.status:
        audit.record(
            db, actor, "vehicle.status_changed", "vehicle", vehicle.id,
            before={"status": vehicle.status}, after={"status": str(new_status)},
        )
        vehicle.status = new_status


def get_vehicle(db: Session, vehicle_id: int, lock: bool = False) -> Vehicle:
    vehicle = db.get(Vehicle, vehicle_id, with_for_update=True if lock else None)
    if vehicle is None:
        raise NotFound(f"vehicle {vehicle_id} not found")
    return vehicle


def submit_inspection(db: Session, driver: User, data: InspectionCreate) -> Inspection:
    # Row lock: two inspections on the same truck can't interleave status updates.
    vehicle = get_vehicle(db, data.vehicle_id, lock=True)
    if vehicle.status == domain.VehicleStatus.RETIRED:
        raise Conflict(f"vehicle {vehicle.unit_number} is retired")
    if data.odometer < vehicle.odometer:
        raise Conflict(
            f"odometer {data.odometer} is lower than the last recorded {vehicle.odometer}"
        )

    inspection = Inspection(
        vehicle_id=vehicle.id,
        driver_id=driver.id,
        type=data.type,
        odometer=data.odometer,
        notes=data.notes,
        items=[
            InspectionItem(item_code=i.item_code, passed=i.passed, note=i.note) for i in data.items
        ],
    )
    db.add(inspection)
    db.flush()
    audit.record(
        db, driver, "inspection.submitted", "inspection", inspection.id,
        after={"vehicle_id": vehicle.id, "type": data.type, "odometer": data.odometer,
               "failed_items": [i.item_code for i in data.items if not i.passed]},
    )

    new_defects = domain.defects_from_results((i.item_code, i.passed, i.note) for i in data.items)
    if new_defects:
        critical = any(d.severity == domain.Severity.CRITICAL for d in new_defects)
        work_order = WorkOrder(
            vehicle_id=vehicle.id,
            status=domain.WorkOrderStatus.OPEN,
            priority="high" if critical else "normal",
            opened_by_id=driver.id,
        )
        db.add(work_order)
        db.flush()
        for d in new_defects:
            db.add(
                Defect(
                    inspection_id=inspection.id,
                    vehicle_id=vehicle.id,
                    work_order_id=work_order.id,
                    item_code=d.item_code,
                    severity=d.severity,
                    description=d.description,
                )
            )
        audit.record(
            db, driver, "work_order.opened", "work_order", work_order.id,
            after={"priority": work_order.priority, "defects": [d.item_code for d in new_defects]},
        )

    if data.odometer != vehicle.odometer:
        vehicle.odometer = data.odometer
    _refresh_vehicle_status(db, driver, vehicle)
    db.commit()
    db.refresh(inspection)
    return inspection


def get_work_order(db: Session, wo_id: int, lock: bool = False) -> WorkOrder:
    wo = db.get(WorkOrder, wo_id, with_for_update=True if lock else None)
    if wo is None:
        raise NotFound(f"work order {wo_id} not found")
    return wo


def transition_work_order(
    db: Session, user: User, wo_id: int, action: str, notes: str | None
) -> WorkOrder:
    wo = get_work_order(db, wo_id, lock=True)  # serialize concurrent updates
    new_status = domain.next_work_order_status(wo.status, action, user.role, notes)
    before = audit.snapshot(wo, *WO_FIELDS)
    now = _now()

    if action == "start":
        wo.started_at = now
        wo.assigned_to_id = user.id
    elif action == "complete":
        wo.completed_at = now
        wo.completed_by_id = user.id
        wo.repair_notes = notes.strip() if notes else notes
        for defect in wo.defects:
            if defect.status == "open":
                defect.status = "resolved"
                defect.resolved_at = now
    elif action == "cancel":
        wo.cancel_reason = notes.strip() if notes else notes
        for defect in wo.defects:
            if defect.status == "open":
                defect.status = "dismissed"
                defect.resolved_at = now
    wo.status = new_status

    audit.record(
        db, user, f"work_order.{action}", "work_order", wo.id,
        before=before, after=audit.snapshot(wo, *WO_FIELDS),
    )
    _refresh_vehicle_status(db, user, get_vehicle(db, wo.vehicle_id, lock=True))
    db.commit()
    db.refresh(wo)
    return wo


def acknowledge_work_order(db: Session, driver: User, wo_id: int) -> WorkOrder:
    """Driver signs off that repairs were made (FMCSA requires the next driver
    to review the repair certification)."""
    wo = get_work_order(db, wo_id, lock=True)
    if wo.status != domain.WorkOrderStatus.COMPLETED:
        raise Conflict("only completed work orders can be acknowledged")
    if wo.driver_ack_at is not None:
        raise Conflict("work order already acknowledged")
    wo.driver_ack_by_id = driver.id
    wo.driver_ack_at = _now()
    audit.record(db, driver, "work_order.acknowledged", "work_order", wo.id,
                 after={"driver_ack_at": wo.driver_ack_at.isoformat()})
    db.commit()
    db.refresh(wo)
    return wo


def dispatch_check(db: Session, vehicle_id: int) -> tuple[Vehicle, domain.DispatchDecision]:
    vehicle = get_vehicle(db, vehicle_id)
    open_defects = db.execute(
        select(Defect.severity, Defect.description).where(
            Defect.vehicle_id == vehicle.id, Defect.status == "open"
        )
    ).all()
    last_inspection = db.scalar(
        select(Inspection.created_at)
        .where(Inspection.vehicle_id == vehicle.id)
        .order_by(Inspection.created_at.desc())
        .limit(1)
    )
    decision = domain.dispatch_check(
        vehicle.status, [tuple(row) for row in open_defects], last_inspection, _now()
    )
    return vehicle, decision


def create_vehicle(db: Session, actor: User, **fields) -> Vehicle:
    if db.scalar(select(Vehicle.id).where(
        (Vehicle.unit_number == fields["unit_number"]) | (Vehicle.vin == fields["vin"])
    )):
        raise Conflict("a vehicle with that unit number or VIN already exists")
    vehicle = Vehicle(**fields, status=domain.VehicleStatus.IN_SERVICE)
    db.add(vehicle)
    db.flush()
    audit.record(db, actor, "vehicle.created", "vehicle", vehicle.id,
                 after=audit.snapshot(vehicle, "unit_number", "vin", "make", "model", "year"))
    db.commit()
    db.refresh(vehicle)
    return vehicle


def retire_vehicle(db: Session, actor: User, vehicle_id: int) -> Vehicle:
    vehicle = get_vehicle(db, vehicle_id, lock=True)
    if vehicle.status == domain.VehicleStatus.RETIRED:
        raise Conflict("vehicle is already retired")
    audit.record(db, actor, "vehicle.retired", "vehicle", vehicle.id,
                 before={"status": vehicle.status}, after={"status": "retired"})
    vehicle.status = domain.VehicleStatus.RETIRED
    db.commit()
    db.refresh(vehicle)
    return vehicle


def create_user(db: Session, actor: User, email: str, full_name: str, role: str,
                password_hash: str) -> User:
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("a user with that email already exists")
    user = User(email=email, full_name=full_name, role=role, password_hash=password_hash)
    db.add(user)
    db.flush()
    audit.record(db, actor, "user.created", "user", user.id,
                 after={"email": email, "role": role})
    db.commit()
    db.refresh(user)
    return user


def set_user_active(db: Session, actor: User, user_id: int, active: bool) -> User:
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise NotFound(f"user {user_id} not found")
    if user.id == actor.id and not active:
        raise Conflict("you cannot deactivate your own account")
    audit.record(db, actor, "user.activated" if active else "user.deactivated", "user", user.id,
                 before={"is_active": user.is_active}, after={"is_active": active})
    user.is_active = active
    db.commit()
    db.refresh(user)
    return user
