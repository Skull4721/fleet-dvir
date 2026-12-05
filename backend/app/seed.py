"""Create demo users and trucks if the database is empty.

  python -m app.seed

Demo password for every account comes from SEED_PASSWORD (default below).
Never run this against a real production database.
"""

import os

from sqlalchemy import select

from .db import SessionLocal
from .models import User, Vehicle
from .security import hash_password

USERS = [
    ("manager@demo.fleet", "Morgan Manager", "manager"),
    ("mechanic@demo.fleet", "Mike Mechanic", "mechanic"),
    ("driver@demo.fleet", "Dana Driver", "driver"),
    ("driver2@demo.fleet", "Drew Driver", "driver"),
]

VEHICLES = [
    ("T101", "1XKYDP9X5PJ123401", "Kenworth", "T680", 2023, 182_400),
    ("T102", "3AKJHHDR7NSMN1402", "Freightliner", "Cascadia", 2022, 241_950),
    ("T103", "1FUJHHDR4MLMH1403", "Freightliner", "Cascadia", 2021, 318_220),
    ("T104", "4V4NC9EH8PN601404", "Volvo", "VNL 760", 2023, 99_870),
    ("T105", "1XPBD49X7ND751405", "Peterbilt", "579", 2022, 205_330),
]


def main() -> None:
    password = os.environ.get("SEED_PASSWORD", "demo-password-123")
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            print("Database already has users; skipping seed.")
            return
        pw_hash = hash_password(password)
        db.add_all(User(email=e, full_name=n, role=r, password_hash=pw_hash) for e, n, r in USERS)
        db.add_all(
            Vehicle(unit_number=u, vin=v, make=mk, model=md, year=y, odometer=o)
            for u, v, mk, md, y, o in VEHICLES
        )
        db.commit()
    print("Seeded demo data. Log in as:")
    for email, _, role in USERS:
        print(f"  {role:<9} {email}  /  {password}")


if __name__ == "__main__":
    main()
