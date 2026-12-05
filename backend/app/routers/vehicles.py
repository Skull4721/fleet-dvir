from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..models import User, Vehicle
from ..schemas import DispatchCheckOut, VehicleCreate, VehicleOut
from ..security import require

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.get("", response_model=list[VehicleOut])
def list_vehicles(
    include_retired: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require("vehicle:read")),
) -> list[Vehicle]:
    query = select(Vehicle).order_by(Vehicle.unit_number)
    if not include_retired:
        query = query.where(Vehicle.status != "retired")
    return list(db.scalars(query))


@router.post("", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def create_vehicle(body: VehicleCreate, db: Session = Depends(get_db),
                   actor: User = Depends(require("vehicle:write"))) -> Vehicle:
    return services.create_vehicle(db, actor, **body.model_dump())


@router.get("/{vehicle_id}", response_model=VehicleOut)
def get_vehicle(vehicle_id: int, db: Session = Depends(get_db),
                _: User = Depends(require("vehicle:read"))) -> Vehicle:
    return services.get_vehicle(db, vehicle_id)


@router.get("/{vehicle_id}/dispatch-check", response_model=DispatchCheckOut)
def dispatch_check(vehicle_id: int, db: Session = Depends(get_db),
                   _: User = Depends(require("vehicle:read"))) -> DispatchCheckOut:
    vehicle, decision = services.dispatch_check(db, vehicle_id)
    return DispatchCheckOut(
        vehicle_id=vehicle.id,
        unit_number=vehicle.unit_number,
        status=vehicle.status,
        dispatchable=decision.dispatchable,
        reasons=decision.reasons,
        warnings=decision.warnings,
    )


@router.post("/{vehicle_id}/retire", response_model=VehicleOut)
def retire(vehicle_id: int, db: Session = Depends(get_db),
           actor: User = Depends(require("vehicle:write"))) -> Vehicle:
    return services.retire_vehicle(db, actor, vehicle_id)
