# Fleet DVIR & Maintenance Work Orders

A full-stack app that replaces paper driver vehicle inspection reports (DVIRs). Drivers inspect trucks from their phone, defects open repair work orders automatically, and **a truck with an open safety-critical defect is blocked from dispatch until a mechanic signs off the repair.** Every change is recorded in an audit log that the database itself refuses to edit or delete.

| Driver: inspection on a phone | Manager/mechanic: dispatch check |
|---|---|
| ![Driver inspection](docs/driver-inspection.png) | ![Dispatch check](docs/fleet-dispatch-check.png) |

The audit log after one real defect-to-repair cycle, clicked through in a browser against the live API and database:

![Audit log](docs/audit-log.png)

## The problem

Carriers have to keep inspection reports and show that defects affecting safe operation were repaired before the truck runs again. On paper or in disconnected apps, defects get lost between the driver and the shop, trucks get dispatched with open brake or tire problems, and the paper trail falls apart in an audit. This app connects the whole loop: **inspect → defect → work order → repair → driver sign-off**, with a tamper-proof record of who did what and when.

## Features

- **Mobile-first inspection checklist** based on the parts DVIRs must cover (brakes, steering, tires, lights, coupling devices and more). Every item must be answered, and every failed item needs a note.
- **Automatic work orders.** Failed items become defects grouped into one work order. A critical defect makes it high priority and puts the truck **out of service**.
- **Dispatch check endpoint.** `GET /vehicles/{id}/dispatch-check` returns go/no-go with reasons (critical defects) and warnings (minor defects, no inspection in 24 hours).
- **Work-order state machine:** `open → in_progress → completed`, or cancelled by a manager. Invalid moves are rejected, and completing or cancelling requires notes.
- **Driver acknowledgment** of completed repairs.
- **Role-based access control** for 3 roles, enforced on the server.
- **Append-only audit log.** A PostgreSQL trigger blocks `UPDATE`, `DELETE` and `TRUNCATE` on `audit_log`, even from a SQL prompt.

## Architecture

```mermaid
flowchart LR
    B["React SPA<br/>(Vite, mobile-first)"] -->|JWT bearer| A["FastAPI<br/>routers → services → domain rules"]
    A -->|SQLAlchemy 2.0| P[(PostgreSQL 16<br/>CHECK constraints, row locks,<br/>audit trigger)]
    M[Alembic migrations] --> P
```

The code is layered so the rules are testable on their own:

| Layer | File | Knows about |
|---|---|---|
| Domain rules | `backend/app/domain.py` | Pure Python only: checklist, permission matrix, state machine, dispatch rules |
| Services | `backend/app/services.py` | One function = one transaction (change + audit entries commit together) |
| HTTP | `backend/app/routers/*` | Request/response shapes and auth dependencies only |
| Schema | `backend/migrations/versions/0001_initial.py` | Hand-written SQL: constraints, partial index, trigger |

### Data model

```mermaid
erDiagram
    users ||--o{ inspections : submits
    vehicles ||--o{ inspections : "inspected in"
    inspections ||--|{ inspection_items : contains
    inspections ||--o{ defects : finds
    vehicles ||--o{ work_orders : "repaired by"
    work_orders ||--|{ defects : groups
    users ||--o{ audit_log : "acted in"
```

### Who can do what

| Action | Driver | Mechanic | Manager |
|---|:-:|:-:|:-:|
| Submit inspection | ✅ | | |
| See inspections | own only | all | all |
| Start / complete repair | | ✅ | |
| Cancel work order | | | ✅ |
| Acknowledge repair | ✅ | | |
| Add / retire trucks, manage users | | | ✅ |
| Read audit log | | | ✅ |

The permission matrix lives in one dictionary (`domain.PERMISSIONS`). Endpoints declare what they need with `Depends(require("vehicle:write"))`. The user's role is re-read from the database on every request, so deactivating someone cuts off access immediately, not when their token expires.

## Production-readiness details (interview talking points)

- **The database enforces the rules too.** CHECK constraints mean a completed work order must have repair notes, a failed item must have a note, and VINs must be valid. Bad data can't get in even if someone bypasses the API.
- **Concurrency.** Status changes take `SELECT … FOR UPDATE` row locks, so two mechanics clicking at the same moment can't corrupt a work order.
- **Audit entries share the transaction** with the change they describe, so there's never a change without a record, or a record of a change that rolled back.
- **Tamper-proof history** from the database trigger, with a test that proves `UPDATE`, `DELETE` and `TRUNCATE` all fail.
- **Auth hygiene.** PBKDF2-SHA256 with 600k iterations, constant-time comparison, the same error and similar timing for unknown email vs. wrong password, and a startup failure if `JWT_SECRET` is weak or missing.
- **No ID probing.** A driver asking for another driver's inspection gets 404, not 403.
- **Tests hit real PostgreSQL** (a service container in CI). Each test runs in a rolled-back transaction, so tests are isolated and fast.
- **CI checks migrations** apply, roll back and re-apply cleanly on every push.

## Run it locally

Requires Docker.

```bash
cp .env.example .env          # then put a real random JWT_SECRET in it
make up                       # postgres + api + web
make seed                     # demo users and 5 trucks (prints logins)
```

- Web app: http://localhost:5173
- API docs (Swagger UI): http://localhost:8000/docs

Demo logins (password `demo-password-123`; it and the `dvir`/`dvir` database login are local development defaults only, so never reuse them on a real server): `driver@demo.fleet`, `mechanic@demo.fleet`, `manager@demo.fleet`.

**Try the full loop:** as the driver, fail "Service brakes" → as the manager, open Fleet and see the truck blocked → as the mechanic, start and complete the work order → the truck is back in service → as the driver, acknowledge the repair → as the manager, read the audit log.

## Tests

```bash
# Business rules only: no database needed
cd backend && pip install -r requirements-dev.txt && pytest tests/test_domain.py

# Everything, against the Postgres container
make up && make test-backend

# Frontend unit tests
cd frontend && npm install && npm test
```

## Measuring numbers for your resume

- **Test count and coverage:** the CI log prints both (`--cov-fail-under=85` is enforced).
- **Endpoints:** count them at `/docs`.
- **Defect-to-repair time:** the audit log has timestamps for `work_order.opened` and `work_order.complete`, so you can query the average after running a demo week of data.

## Next steps

- Photo upload for defects (S3 presigned URLs)
- Offline-first PWA so drivers can inspect with no signal and sync later
- Refresh tokens / httpOnly cookie sessions
- Deploy: API on AWS ECS Fargate or Render, Postgres on RDS, web on S3 + CloudFront
