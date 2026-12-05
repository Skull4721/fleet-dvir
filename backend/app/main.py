from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import errors
from .config import settings
from .db import get_db
from .routers import audit, auth, inspections, users, vehicles, work_orders

app = FastAPI(
    title="Fleet DVIR & Maintenance API",
    version="1.0.0",
    description="Driver vehicle inspections, defect tracking and repair work orders "
    "with role-based access and an append-only audit trail.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
errors.register(app)

for module in (auth, users, vehicles, inspections, work_orders, audit):
    app.include_router(module.router)


@app.get("/health", tags=["ops"])
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
