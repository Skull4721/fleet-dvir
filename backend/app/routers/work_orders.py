from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, select
from sqlalchemy.orm import Session, selectinload

from .. import services
from ..db import get_db
from ..models import User, WorkOrder
from ..schemas import WorkOrderOut, WorkOrderTransition
from ..security import require

router = APIRouter(prefix="/work-orders", tags=["work orders"])

WoStatus = Literal["open", "in_progress", "completed", "cancelled"]


@router.get("", response_model=list[WorkOrderOut])
def list_work_orders(
    status: list[WoStatus] = Query(default=["open", "in_progress"]),
    vehicle_id: int | None = None,
    unacknowledged: bool = False,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require("work_order:read")),
) -> list[WorkOrder]:
    priority_first = case((WorkOrder.priority == "high", 0), else_=1)
    query = (
        select(WorkOrder)
        .options(selectinload(WorkOrder.defects), selectinload(WorkOrder.vehicle))
        .where(WorkOrder.status.in_(status))
        .order_by(priority_first, WorkOrder.created_at)
        .limit(limit)
    )
    if vehicle_id is not None:
        query = query.where(WorkOrder.vehicle_id == vehicle_id)
    if unacknowledged:
        query = query.where(WorkOrder.driver_ack_at.is_(None))
    return list(db.scalars(query))


@router.get("/{wo_id}", response_model=WorkOrderOut)
def get_work_order(wo_id: int, db: Session = Depends(get_db),
                   _: User = Depends(require("work_order:read"))) -> WorkOrder:
    return services.get_work_order(db, wo_id)


@router.post("/{wo_id}/transition", response_model=WorkOrderOut)
def transition(wo_id: int, body: WorkOrderTransition, db: Session = Depends(get_db),
               user: User = Depends(require("work_order:read"))) -> WorkOrder:
    # Fine-grained role checks (who may start/complete/cancel) live in the
    # domain state machine, so they're enforced in exactly one place.
    return services.transition_work_order(db, user, wo_id, body.action, body.notes)


@router.post("/{wo_id}/acknowledge", response_model=WorkOrderOut)
def acknowledge(wo_id: int, db: Session = Depends(get_db),
                driver: User = Depends(require("work_order:acknowledge"))) -> WorkOrder:
    return services.acknowledge_work_order(db, driver, wo_id)
