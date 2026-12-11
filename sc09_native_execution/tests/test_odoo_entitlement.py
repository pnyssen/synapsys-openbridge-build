"""Tests for odoo_entitlement.py against real row SHAPES captured live
this session (the values below are the actual confirmed data, not
invented placeholders):

  x_ss_work_object_register, id=111:
    x_work_object_code = "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"
    x_context_id = [1, "CTX-SS"]
    x_current_state_revision = 149
    x_expected_return_ref = "RETURN_PORTAL_ACCURACY_INVARIANT_V1"
    x_owner_user_id = [5, "Phil Nyssen"]

  x_ss_route_capability_registry, id=123, x_route_external_id="RKm9SGtRU0elNB2B"
    (the real, active SC-09 carrier workflow):
    x_context_id = [1, "CTX-SS"]
    x_target_system = "Governed runtime/projection"
    x_authority_class = "CONTROLLER_NON_VALUE_AUTHORITY"
    x_operation_class = "controller_runtime"
"""

from __future__ import annotations

from sc09_native_execution.odoo_entitlement import (
    WorkObjectRecord,
    build_request_from_work_object,
    build_route_entitlement_from_odoo,
    route_context_numeric_id,
    route_target_system,
)
from sc09_native_execution.resolver import resolve_authority

WORK_OBJECT_ROW = {
    "id": 111,
    "x_work_object_code": "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001",
    "x_context_id": [1, "CTX-SS"],
    "x_current_state_revision": 149,
    "x_expected_return_ref": "RETURN_PORTAL_ACCURACY_INVARIANT_V1",
    "x_owner_user_id": [5, "Phil Nyssen"],
}

SC09_ROUTE_ROW = {
    "id": 123,
    "x_name": "Common Navigator Three-Step Fractal Cycle Adapter v2 — SC-09",
    "x_context_id": [1, "CTX-SS"],
    "x_target_system": "Governed runtime/projection",
    "x_source_system": "SynapSys release control",
    "x_release_id": [112, False],
    "x_service_catalogue_id": [55, "SC-09 Governed Goal Pursuit and Completion"],
    "x_authority_class": "CONTROLLER_NON_VALUE_AUTHORITY",
    "x_operation_class": "controller_runtime",
}

UNPOPULATED_ROUTE_ROW = {
    "id": 1,
    "x_name": "SYNTHETIC DeltaA Target Lock Proof 20260821",
    "x_context_id": False,
    "x_target_system": False,
    "x_authority_class": "",
    "x_operation_class": "",
}


def test_work_object_record_parses_real_row_shape():
    wo = WorkObjectRecord.from_row(WORK_OBJECT_ROW)
    assert wo.work_object_code == "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"
    assert wo.context_numeric_id == 1
    assert wo.current_state_revision == 149
    assert wo.expected_return_ref == "RETURN_PORTAL_ACCURACY_INVARIANT_V1"
    assert wo.owner_user_id == 5


def test_route_context_and_target_parsed_from_real_sc09_route():
    assert route_context_numeric_id(SC09_ROUTE_ROW) == 1
    assert route_target_system(SC09_ROUTE_ROW) == "Governed runtime/projection"


def test_unpopulated_route_fields_parse_as_none_not_zero_or_empty_string():
    """43%/60% of live routes have these fields unset (counted this turn)
    -- must parse as None/absent, never as a falsy-but-valid 0 or ''."""
    assert route_context_numeric_id(UNPOPULATED_ROUTE_ROW) is None
    assert route_target_system(UNPOPULATED_ROUTE_ROW) is None


def test_real_sc09_route_is_authorised_for_its_real_work_object():
    """The actual, live, confirmed-matching case: WO-NAVIGATOR-...-001's
    Context (CTX-SS, id 1) and the real SC-09 carrier route's Context
    (also id 1) match today, using only data that already exists."""
    wo = WorkObjectRecord.from_row(WORK_OBJECT_ROW)
    route = build_route_entitlement_from_odoo(
        SC09_ROUTE_ROW,
        route_id="RKm9SGtRU0elNB2B",
        principal_allowlist=frozenset({"lane-D007"}),
        capability_codes=frozenset({"execute"}),
    )
    request = build_request_from_work_object(
        wo,
        principal="lane-D007",
        operation="controller_runtime",
        target="Governed runtime/projection",
        service_code="SC-09",
        enforcement_class="E1",
    )
    profile = resolve_authority(request, route)
    assert profile.authority_ok is True


def test_route_with_unpopulated_context_fails_closed_for_any_work_object():
    """A route with no x_context_id set must refuse, not default-allow,
    even for a Work Object whose own Context IS set."""
    wo = WorkObjectRecord.from_row(WORK_OBJECT_ROW)
    route = build_route_entitlement_from_odoo(
        UNPOPULATED_ROUTE_ROW,
        route_id="unpopulated-route-1",
        principal_allowlist=frozenset({"lane-D007"}),
        capability_codes=frozenset({"execute"}),
    )
    request = build_request_from_work_object(
        wo, principal="lane-D007", operation="controller_runtime",
        target="Governed runtime/projection", service_code="SC-09", enforcement_class="E1",
    )
    profile = resolve_authority(request, route)
    assert profile.authority_ok is False
    # An unpopulated route's context_allowlist is empty, which
    # resolve_authority treats the same as "route carries no context data
    # to check against" (CONTEXT_MISSING) rather than "checked and found
    # not entitled" (CONTEXT_NOT_ENTITLED) -- both fail closed, but
    # CONTEXT_MISSING is the more precise diagnosis for this case.
    assert profile.refusal_reason == "CONTEXT_MISSING"


def test_work_object_with_no_context_fails_closed():
    wo = WorkObjectRecord.from_row({**WORK_OBJECT_ROW, "x_context_id": False})
    assert wo.context_numeric_id is None
    route = build_route_entitlement_from_odoo(
        SC09_ROUTE_ROW, route_id="RKm9SGtRU0elNB2B",
        principal_allowlist=frozenset({"lane-D007"}), capability_codes=frozenset({"execute"}),
    )
    request = build_request_from_work_object(
        wo, principal="lane-D007", operation="controller_runtime",
        target="Governed runtime/projection", service_code="SC-09", enforcement_class="E1",
    )
    profile = resolve_authority(request, route)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "CONTEXT_MISSING"
