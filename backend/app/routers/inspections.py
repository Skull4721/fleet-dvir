from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import false, select
from sqlalchemy.orm import Session, selectinload

from .. import domain, services
from ..db import get_db
from ..errors import NotFound
from ..models import Inspection, User
from ..schemas import ChecklistItemOut, InspectionCreate, InspectionOut
from ..security import get_current_user, require

router = APIRouter(prefix="/inspections", tags=["inspections"])


@router.get("/checklist", response_model=list[ChecklistItemOut])
def checklist(_: User = Depends(get_current_user)) -> list[ChecklistItemOut]:
    return [ChecklistItemOut(code=i.code, label=i.label, severity=i.severity)
            for i in domain.CHECKLIST]


@router.post("", response_model=InspectionOut, status_code=status.HTTP_201_CREATED)
def submit(body: InspectionCreate, db: Session = Depends(get_db),
           driver: User = Depends(require("inspection:create"))) -> Inspection:
    return services.submit_inspection(db, driver, body)


def _scope(query, user: User):
    """Drivers see only their own inspections; mechanics and managers see all."""
    if domain.can(user.role, "inspection:read_all"):
        return query
    if domain.can(user.role, "inspection:read_own"):
        return query.where(Inspection.driver_id == user.id)
    return query.where(false())


@router.get("", response_model=list[InspectionOut])
def list_inspections(
    vehicle_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Inspection]:
    query = (
        select(Inspection)
        .options(selectinload(Inspection.items), selectinload(Inspection.defects))
        .order_by(Inspection.created_at.desc())
        .limit(limit)
    )
    if vehicle_id is not None:
        query = query.where(Inspection.vehicle_id == vehicle_id)
    return list(db.scalars(_scope(query, user)))


@router.get("/{inspection_id}", response_model=InspectionOut)
def get_inspection(inspection_id: int, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)) -> Inspection:
    inspection = db.scalar(_scope(select(Inspection).where(Inspection.id == inspection_id), user))
    if inspection is None:
        # 404 (not 403) so drivers can't probe which IDs exist.
        raise NotFound(f"inspection {inspection_id} not found")
    return inspection
