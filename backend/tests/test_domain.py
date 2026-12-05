"""Pure business-rule tests: no database, no web framework."""

from datetime import UTC, datetime, timedelta

import pytest

from app import domain
from app.domain import (
    CHECKLIST,
    ChecklistError,
    PermissionDenied,
    Role,
    TransitionError,
    VehicleStatus,
    WorkOrderStatus,
)

ALL_CODES = [i.code for i in CHECKLIST]


class TestChecklist:
    def test_complete_checklist_is_valid(self):
        domain.validate_checklist(ALL_CODES)

    def test_missing_item(self):
        with pytest.raises(ChecklistError, match="not answered: service_brakes"):
            domain.validate_checklist(ALL_CODES[1:])

    def test_duplicate_item(self):
        with pytest.raises(ChecklistError, match="more than once"):
            domain.validate_checklist([*ALL_CODES, "tires"])

    def test_unknown_item(self):
        with pytest.raises(ChecklistError, match="unknown"):
            domain.validate_checklist([*ALL_CODES, "cupholder"])

    def test_defects_take_severity_from_checklist(self):
        defects = domain.defects_from_results(
            [("tires", False, "steer tire cut"), ("horn", False, None), ("steering", True, None)]
        )
        assert [(d.item_code, d.severity) for d in defects] == [
            ("tires", "critical"),
            ("horn", "minor"),
        ]
        assert defects[1].description == "Horn"  # falls back to the label


class TestPermissions:
    @pytest.mark.parametrize(
        "role, permission, allowed",
        [
            (Role.DRIVER, "inspection:create", True),
            (Role.MECHANIC, "inspection:create", False),
            (Role.MANAGER, "inspection:create", False),
            (Role.DRIVER, "vehicle:write", False),
            (Role.MANAGER, "vehicle:write", True),
            (Role.MECHANIC, "work_order:work", True),
            (Role.DRIVER, "work_order:work", False),
            (Role.MANAGER, "work_order:cancel", True),
            (Role.MECHANIC, "work_order:cancel", False),
            (Role.DRIVER, "audit:read", False),
            (Role.MANAGER, "audit:read", True),
        ],
    )
    def test_matrix(self, role, permission, allowed):
        assert domain.can(role, permission) is allowed

    def test_unknown_permission_is_a_bug_not_a_denial(self):
        with pytest.raises(KeyError):
            domain.can(Role.MANAGER, "vehicle:wirte")


class TestWorkOrderStateMachine:
    def test_happy_path(self):
        s = domain.next_work_order_status("open", "start", "mechanic", None)
        assert s == WorkOrderStatus.IN_PROGRESS
        s = domain.next_work_order_status(s, "complete", "mechanic", "Replaced brake chamber")
        assert s == WorkOrderStatus.COMPLETED

    def test_cannot_complete_without_starting(self):
        with pytest.raises(TransitionError, match="cannot complete a work order that is open"):
            domain.next_work_order_status("open", "complete", "mechanic", "done done")

    def test_complete_requires_notes(self):
        with pytest.raises(TransitionError, match="Add a note saying what was repaired"):
            domain.next_work_order_status("in_progress", "complete", "mechanic", "ok")

    @pytest.mark.parametrize("status", ["completed", "cancelled"])
    def test_terminal_states(self, status):
        for action, role in (("start", "mechanic"), ("cancel", "manager")):
            with pytest.raises(TransitionError):
                domain.next_work_order_status(status, action, role, "some notes")

    def test_roles_enforced(self):
        with pytest.raises(PermissionDenied):
            domain.next_work_order_status("open", "start", "driver", None)
        with pytest.raises(PermissionDenied):
            domain.next_work_order_status("open", "cancel", "mechanic", "duplicate WO")

    def test_unknown_action(self):
        with pytest.raises(TransitionError):
            domain.next_work_order_status("open", "explode", "manager", None)


class TestVehicleStatus:
    def test_rules(self):
        assert domain.vehicle_status([]) == VehicleStatus.IN_SERVICE
        assert domain.vehicle_status(["minor"]) == VehicleStatus.NEEDS_ATTENTION
        assert domain.vehicle_status(["minor", "critical"]) == VehicleStatus.OUT_OF_SERVICE
        assert domain.vehicle_status(["critical"], retired=True) == VehicleStatus.RETIRED


class TestDispatchCheck:
    NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)

    def test_clean_truck(self):
        d = domain.dispatch_check("in_service", [], self.NOW - timedelta(hours=2), self.NOW)
        assert d.dispatchable and d.reasons == [] and d.warnings == []

    def test_critical_defect_blocks(self):
        d = domain.dispatch_check("out_of_service", [("critical", "air leak")],
                                  self.NOW, self.NOW)
        assert not d.dispatchable
        assert d.reasons == ["Open critical defect: air leak"]

    def test_minor_defect_and_stale_inspection_only_warn(self):
        d = domain.dispatch_check("needs_attention", [("minor", "wiper streaks")],
                                  self.NOW - timedelta(days=3), self.NOW)
        assert d.dispatchable
        assert len(d.warnings) == 2

    def test_retired(self):
        assert not domain.dispatch_check("retired", [], None, self.NOW).dispatchable
