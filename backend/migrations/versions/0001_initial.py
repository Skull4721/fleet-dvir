"""Initial schema, including the append-only audit log.

Revision ID: 0001
Create Date: 2026-12-02
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UPGRADE = """
CREATE TABLE users (
    id             SERIAL PRIMARY KEY,
    email          VARCHAR(254) NOT NULL UNIQUE,
    full_name      VARCHAR(120) NOT NULL,
    role           VARCHAR(20)  NOT NULL CHECK (role IN ('driver', 'mechanic', 'manager')),
    password_hash  VARCHAR(255) NOT NULL,
    is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE vehicles (
    id           SERIAL PRIMARY KEY,
    unit_number  VARCHAR(20) NOT NULL UNIQUE,
    vin          VARCHAR(17) NOT NULL UNIQUE CHECK (vin ~ '^[A-HJ-NPR-Z0-9]{17}$'),
    make         VARCHAR(40) NOT NULL,
    model        VARCHAR(40) NOT NULL,
    year         INTEGER     NOT NULL CHECK (year BETWEEN 1980 AND 2100),
    odometer     INTEGER     NOT NULL DEFAULT 0 CHECK (odometer >= 0),
    status       VARCHAR(20) NOT NULL DEFAULT 'in_service'
                 CHECK (status IN ('in_service', 'needs_attention', 'out_of_service', 'retired')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE inspections (
    id          SERIAL PRIMARY KEY,
    vehicle_id  INTEGER     NOT NULL REFERENCES vehicles (id),
    driver_id   INTEGER     NOT NULL REFERENCES users (id),
    type        VARCHAR(10) NOT NULL CHECK (type IN ('pre_trip', 'post_trip')),
    odometer    INTEGER     NOT NULL CHECK (odometer >= 0),
    notes       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_inspections_vehicle_created ON inspections (vehicle_id, created_at DESC);
CREATE INDEX ix_inspections_driver_created ON inspections (driver_id, created_at DESC);

CREATE TABLE inspection_items (
    id             SERIAL PRIMARY KEY,
    inspection_id  INTEGER     NOT NULL REFERENCES inspections (id) ON DELETE CASCADE,
    item_code      VARCHAR(40) NOT NULL,
    passed         BOOLEAN     NOT NULL,
    note           TEXT,
    UNIQUE (inspection_id, item_code),
    -- A failed item must say what is wrong.
    CHECK (passed OR (note IS NOT NULL AND length(trim(note)) > 0))
);

CREATE TABLE work_orders (
    id               SERIAL PRIMARY KEY,
    vehicle_id       INTEGER     NOT NULL REFERENCES vehicles (id),
    status           VARCHAR(20) NOT NULL DEFAULT 'open'
                     CHECK (status IN ('open', 'in_progress', 'completed', 'cancelled')),
    priority         VARCHAR(10) NOT NULL CHECK (priority IN ('high', 'normal')),
    opened_by_id     INTEGER     NOT NULL REFERENCES users (id),
    assigned_to_id   INTEGER     REFERENCES users (id),
    repair_notes     TEXT,
    cancel_reason    TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at       TIMESTAMPTZ,
    completed_at     TIMESTAMPTZ,
    completed_by_id  INTEGER     REFERENCES users (id),
    driver_ack_by_id INTEGER     REFERENCES users (id),
    driver_ack_at    TIMESTAMPTZ,
    CHECK (status <> 'completed' OR (completed_at IS NOT NULL AND repair_notes IS NOT NULL)),
    CHECK (status <> 'cancelled' OR cancel_reason IS NOT NULL),
    CHECK (driver_ack_at IS NULL OR status = 'completed')
);
CREATE INDEX ix_work_orders_status ON work_orders (status, priority, created_at);

CREATE TABLE defects (
    id             SERIAL PRIMARY KEY,
    inspection_id  INTEGER     NOT NULL REFERENCES inspections (id),
    vehicle_id     INTEGER     NOT NULL REFERENCES vehicles (id),
    work_order_id  INTEGER     REFERENCES work_orders (id),
    item_code      VARCHAR(40) NOT NULL,
    severity       VARCHAR(10) NOT NULL CHECK (severity IN ('critical', 'minor')),
    description    TEXT        NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'open'
                   CHECK (status IN ('open', 'resolved', 'dismissed')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at    TIMESTAMPTZ
);
-- Fast "does this truck have open critical defects?" lookups for dispatch.
CREATE INDEX ix_defects_open_by_vehicle ON defects (vehicle_id, severity) WHERE status = 'open';

CREATE TABLE audit_log (
    id           BIGSERIAL   PRIMARY KEY,
    at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id     INTEGER     REFERENCES users (id),
    actor_role   VARCHAR(20),
    action       VARCHAR(60) NOT NULL,
    entity_type  VARCHAR(40) NOT NULL,
    entity_id    BIGINT      NOT NULL,
    before       JSONB,
    after        JSONB
);
CREATE INDEX ix_audit_entity ON audit_log (entity_type, entity_id, at);

-- Append-only: the database itself refuses to change or erase history,
-- even if application code (or someone with a SQL prompt) tries to.
CREATE FUNCTION audit_log_block_changes() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only (% blocked)', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_log_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_block_changes();

CREATE TRIGGER audit_log_no_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_block_changes();
"""

DOWNGRADE = """
DROP TABLE IF EXISTS audit_log, defects, work_orders, inspection_items, inspections,
    vehicles, users CASCADE;
DROP FUNCTION IF EXISTS audit_log_block_changes();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
