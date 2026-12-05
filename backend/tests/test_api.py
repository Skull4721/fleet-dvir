"""End-to-end API tests against PostgreSQL."""

import pytest
from conftest import PASSWORD, checklist_payload

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")


# ------------------------------------------------------------------ auth
class TestAuth:
    def test_login_and_me(self, client, users):
        r = client.post("/auth/login", json={"email": "DANA@test.io ", "password": PASSWORD})
        assert r.status_code == 200
        token = r.json()["access_token"]
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.json()["role"] == "driver"

    @pytest.mark.parametrize("email, password", [
        ("dana@test.io", "wrong-password"),
        ("nobody@test.io", PASSWORD),
    ])
    def test_bad_login_same_message(self, client, users, email, password):
        r = client.post("/auth/login", json={"email": email, "password": password})
        assert r.status_code == 401
        assert r.json()["detail"] == "Invalid email or password"

    def test_requires_token(self, client):
        assert client.get("/vehicles").status_code == 401
        bad = {"Authorization": "Bearer not.a.jwt"}
        assert client.get("/vehicles", headers=bad).status_code == 401

    def test_deactivated_user_loses_access_immediately(self, client, auth, users):
        assert client.get("/vehicles", headers=auth["driver"]).status_code == 200
        r = client.post(f"/users/{users['driver'].id}/deactivate", headers=auth["manager"])
        assert r.status_code == 200
        assert client.get("/vehicles", headers=auth["driver"]).status_code == 401

    def test_manager_cannot_deactivate_self(self, client, auth, users):
        r = client.post(f"/users/{users['manager'].id}/deactivate", headers=auth["manager"])
        assert r.status_code == 409


# ------------------------------------------------------------------ RBAC
@pytest.mark.parametrize(
    "role, method, path, expected",
    [
        ("driver", "post", "/vehicles", 403),
        ("mechanic", "post", "/vehicles", 403),
        ("driver", "get", "/audit", 403),
        ("mechanic", "get", "/audit", 403),
        ("manager", "get", "/audit", 200),
        ("driver", "get", "/users", 403),
        ("manager", "get", "/users", 200),
        ("mechanic", "post", "/inspections", 403),
        ("manager", "post", "/inspections", 403),
    ],
)
def test_rbac_matrix(client, auth, truck, role, method, path, expected):
    body = checklist_payload(truck.id) if path == "/inspections" else {
        "unit_number": "X1", "vin": "1XKYDP9X5PJ111111", "make": "Mack", "model": "Anthem",
        "year": 2024,
    }
    r = getattr(client, method)(path, headers=auth[role], **({"json": body} if method == "post" else {}))
    assert r.status_code == expected, r.text


# -------------------------------------------------------- inspection flow
def test_clean_inspection_keeps_truck_in_service(client, auth, truck):
    r = client.post("/inspections", headers=auth["driver"], json=checklist_payload(truck.id))
    assert r.status_code == 201, r.text
    assert r.json()["defects"] == []
    v = client.get(f"/vehicles/{truck.id}", headers=auth["driver"]).json()
    assert v["status"] == "in_service"
    assert v["odometer"] == 100_250
    wos = client.get("/work-orders", headers=auth["mechanic"]).json()
    assert wos == []


def test_full_defect_to_repair_lifecycle(client, auth, truck):
    # 1. Driver finds a critical and a minor defect.
    payload = checklist_payload(truck.id, {"service_brakes": "Air leak at rear chamber",
                                           "wipers": "Passenger wiper streaking"})
    r = client.post("/inspections", headers=auth["driver"], json=payload)
    assert r.status_code == 201, r.text
    assert {d["severity"] for d in r.json()["defects"]} == {"critical", "minor"}

    # 2. Truck is out of service and cannot be dispatched.
    check = client.get(f"/vehicles/{truck.id}/dispatch-check", headers=auth["manager"]).json()
    assert check["status"] == "out_of_service"
    assert check["dispatchable"] is False
    assert "Air leak at rear chamber" in check["reasons"][0]

    # 3. One high-priority work order holding both defects is waiting for the shop.
    wos = client.get("/work-orders", headers=auth["mechanic"]).json()
    assert len(wos) == 1 and wos[0]["priority"] == "high" and len(wos[0]["defects"]) == 2
    wo_id = wos[0]["id"]

    # 4. Mechanic can't skip straight to complete, or complete without notes.
    bad = client.post(f"/work-orders/{wo_id}/transition", headers=auth["mechanic"],
                      json={"action": "complete", "notes": "Fixed it all up"})
    assert bad.status_code == 409
    assert client.post(f"/work-orders/{wo_id}/transition", headers=auth["mechanic"],
                       json={"action": "start"}).json()["status"] == "in_progress"
    assert client.post(f"/work-orders/{wo_id}/transition", headers=auth["mechanic"],
                       json={"action": "complete", "notes": "ok"}).status_code == 409

    # 5. Drivers can't do mechanic work.
    assert client.post(f"/work-orders/{wo_id}/transition", headers=auth["driver"],
                       json={"action": "complete",
                             "notes": "I fixed it myself"}).status_code == 403

    # 6. Mechanic completes the repair; truck goes back in service.
    done = client.post(f"/work-orders/{wo_id}/transition", headers=auth["mechanic"],
                       json={"action": "complete",
                             "notes": "Replaced rear brake chamber and wiper blade"})
    assert done.status_code == 200
    assert {d["status"] for d in done.json()["defects"]} == {"resolved"}
    check = client.get(f"/vehicles/{truck.id}/dispatch-check", headers=auth["manager"]).json()
    assert check["status"] == "in_service" and check["dispatchable"] is True

    # 7. Next driver acknowledges the repair, once.
    assert client.post(f"/work-orders/{wo_id}/acknowledge",
                       headers=auth["driver2"]).status_code == 200
    assert client.post(f"/work-orders/{wo_id}/acknowledge",
                       headers=auth["driver2"]).status_code == 409

    # 8. Every step is in the audit trail, in order.
    trail = client.get("/audit", headers=auth["manager"],
                       params={"entity_type": "work_order", "entity_id": wo_id}).json()
    assert [e["action"] for e in reversed(trail)] == [
        "work_order.opened",
        "work_order.start",
        "work_order.complete",
        "work_order.acknowledged",
    ]
    vehicle_trail = client.get("/audit", headers=auth["manager"],
                               params={"entity_type": "vehicle", "entity_id": truck.id}).json()
    assert [(e["before"]["status"], e["after"]["status"]) for e in reversed(vehicle_trail)] == [
        ("in_service", "out_of_service"),
        ("out_of_service", "in_service"),
    ]


def test_minor_defect_only_needs_attention(client, auth, truck):
    payload = checklist_payload(truck.id, {"horn": "Horn weak"})
    client.post("/inspections", headers=auth["driver"], json=payload)
    check = client.get(f"/vehicles/{truck.id}/dispatch-check", headers=auth["driver"]).json()
    assert check["status"] == "needs_attention"
    assert check["dispatchable"] is True
    assert check["warnings"] == ["Open minor defect: Horn weak"]


def test_manager_cancel_dismisses_defects(client, auth, truck):
    client.post("/inspections", headers=auth["driver"],
                json=checklist_payload(truck.id, {"tires": "Thought it was low, gauge was off"}))
    wo_id = client.get("/work-orders", headers=auth["manager"]).json()[0]["id"]
    r = client.post(f"/work-orders/{wo_id}/transition", headers=auth["manager"],
                    json={"action": "cancel", "notes": "Re-checked: pressure is fine"})
    assert r.json()["status"] == "cancelled"
    assert r.json()["defects"][0]["status"] == "dismissed"
    assert client.get(f"/vehicles/{truck.id}", headers=auth["manager"]).json()["status"] == "in_service"


# ------------------------------------------------------------ validation
def test_incomplete_checklist_rejected(client, auth, truck):
    payload = checklist_payload(truck.id)
    payload["items"].pop()
    assert client.post("/inspections", headers=auth["driver"], json=payload).status_code == 422


def test_failed_item_requires_note(client, auth, truck):
    payload = checklist_payload(truck.id)
    payload["items"][0]["passed"] = False
    assert client.post("/inspections", headers=auth["driver"], json=payload).status_code == 422


def test_odometer_cannot_go_backwards(client, auth, truck):
    r = client.post("/inspections", headers=auth["driver"],
                    json=checklist_payload(truck.id, odometer=99_000))
    assert r.status_code == 409


def test_bad_vin_rejected(client, auth):
    r = client.post("/vehicles", headers=auth["manager"], json={
        "unit_number": "T999", "vin": "1XKYDP9X5PJ12340O", "make": "Mack", "model": "Anthem",
        "year": 2024})
    assert r.status_code == 422


def test_retired_truck_cannot_be_inspected(client, auth, truck):
    assert client.post(f"/vehicles/{truck.id}/retire", headers=auth["manager"]).status_code == 200
    r = client.post("/inspections", headers=auth["driver"], json=checklist_payload(truck.id))
    assert r.status_code == 409


# ------------------------------------------------------------- data scoping
def test_drivers_only_see_their_own_inspections(client, auth, truck):
    mine = client.post("/inspections", headers=auth["driver"],
                       json=checklist_payload(truck.id)).json()
    assert client.get("/inspections", headers=auth["driver2"]).json() == []
    assert client.get(f"/inspections/{mine['id']}", headers=auth["driver2"]).status_code == 404
    assert len(client.get("/inspections", headers=auth["mechanic"]).json()) == 1


# ---------------------------------------------------------- audit integrity
@pytest.mark.parametrize("sql", [
    "UPDATE audit_log SET action = 'tampered'",
    "DELETE FROM audit_log",
    "TRUNCATE audit_log",
])
def test_audit_log_is_append_only_at_the_database_level(client, auth, truck, db, sql):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    client.post("/inspections", headers=auth["driver"], json=checklist_payload(truck.id))
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(text(sql))
    assert db.execute(text("SELECT count(*) FROM audit_log")).scalar() > 0
