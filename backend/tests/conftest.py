"""Test fixtures.

`test_domain.py` needs nothing but Python. Everything else runs against a real
PostgreSQL (the CI workflow starts one as a service container) so the CHECK
constraints, row locks and the audit-log trigger are tested for real.

Each test runs inside a transaction that is rolled back afterwards, so tests
are isolated and the append-only audit table never needs to be truncated.
"""

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-123")
os.environ.setdefault("PASSWORD_ITERATIONS", "1000")  # fast hashing in tests only

PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
def engine():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL not set; skipping database tests")
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(cfg, "head")

    from app.db import engine as app_engine

    return app_engine


@pytest.fixture
def db(engine):
    from sqlalchemy.orm import Session

    connection = engine.connect()
    outer = connection.begin()
    # Service-layer commit() calls release a SAVEPOINT instead of really committing.
    session = Session(bind=connection, join_transaction_mode="create_savepoint",
                      expire_on_commit=False)
    yield session
    session.close()
    outer.rollback()
    connection.close()


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.db import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def users(db):
    from app.models import User
    from app.security import hash_password

    pw = hash_password(PASSWORD)
    people = {
        "manager": User(email="boss@test.io", full_name="Boss", role="manager", password_hash=pw),
        "mechanic": User(email="wrench@test.io", full_name="Wrench", role="mechanic",
                         password_hash=pw),
        "driver": User(email="dana@test.io", full_name="Dana", role="driver", password_hash=pw),
        "driver2": User(email="drew@test.io", full_name="Drew", role="driver", password_hash=pw),
    }
    db.add_all(people.values())
    db.flush()
    return people


@pytest.fixture
def auth(users):
    """auth["driver"] -> headers for that user."""
    from app.security import create_token

    return {k: {"Authorization": f"Bearer {create_token(u)}"} for k, u in users.items()}


@pytest.fixture
def truck(db):
    from app.models import Vehicle

    v = Vehicle(unit_number="T900", vin="1XKYDP9X5PJ900900", make="Kenworth", model="T680",
                year=2023, odometer=100_000, status="in_service")
    db.add(v)
    db.flush()
    return v


def checklist_payload(vehicle_id, failures=None, odometer=100_250, type_="pre_trip"):
    """Full checklist, all passed except {item_code: note} in failures."""
    from app.domain import CHECKLIST

    failures = failures or {}
    return {
        "vehicle_id": vehicle_id,
        "type": type_,
        "odometer": odometer,
        "items": [
            {"item_code": i.code, "passed": i.code not in failures, "note": failures.get(i.code)}
            for i in CHECKLIST
        ],
    }
