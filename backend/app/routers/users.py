from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..models import User
from ..schemas import UserCreate, UserOut
from ..security import hash_password, require

router = APIRouter(prefix="/users", tags=["users"])
manager = require("user:manage")


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(manager)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.role, User.full_name)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: Session = Depends(get_db),
                actor: User = Depends(manager)) -> User:
    return services.create_user(db, actor, body.email, body.full_name, body.role,
                                hash_password(body.password))


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate(user_id: int, db: Session = Depends(get_db), actor: User = Depends(manager)) -> User:
    return services.set_user_active(db, actor, user_id, active=False)


@router.post("/{user_id}/activate", response_model=UserOut)
def activate(user_id: int, db: Session = Depends(get_db), actor: User = Depends(manager)) -> User:
    return services.set_user_active(db, actor, user_id, active=True)
