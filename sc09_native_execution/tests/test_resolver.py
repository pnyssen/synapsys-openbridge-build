"""Tests for the corrected authority resolver -- the fix for the live
`authority_ok:true` stub confirmed in vi9KRmeiq1o1VdyO."""

import pytest

from sc09_native_execution.resolver import ExecutionRequest, RouteEntitlement, resolve_authority

ROUTE = RouteEntitlement(
    route_id="route-1",
    principal_allowlist=frozenset({"lane-D007"}),
    context_allowlist=frozenset({"WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"}),
    operation_class="canary_read",
    authority_class="STANDARD",
    allowed_targets=frozenset({"fixture-target-1"}),
    capability_codes=frozenset({"read"}),
)

VALID_REQUEST = ExecutionRequest(
    principal="lane-D007",
    context_id="WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001",
    operation="canary_read",
    target="fixture-target-1",
    service_code="SC-09",
    enforcement_class="E1",
)


def test_correct_request_is_authorised():
    profile = resolve_authority(VALID_REQUEST, ROUTE)
    assert profile.authority_ok is True
    assert profile.refusal_reason is None


def test_unentitled_principal_refused():
    """Stands in for 'forged authority' at this layer: a principal not on
    the route's allowlist is refused exactly as a forged/unrecognised
    identity would be. True cryptographic signature forgery is tested at
    the invocation-canary layer (Ed25519 verification, already read live
    and already fail-closed on SIGNATURE_INVALID) -- not duplicated here,
    since exercising that requires the real signing key, which this lane
    does not and should not hold."""
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "principal": "attacker-unlisted"})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "PRINCIPAL_NOT_ENTITLED"


def test_wrong_context_refused():
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "context_id": "WO-SOME-OTHER-WORK-OBJECT"})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "CONTEXT_NOT_ENTITLED"


def test_wrong_target_refused():
    """This is the exact live defect: the resolver previously had no way
    to reject a route whose target doesn't match what's being requested."""
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "target": "wrong-target"})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "TARGET_NOT_ENTITLED"


def test_wrong_operation_class_refused():
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "operation": "write_protected"})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "OPERATION_CLASS_MISMATCH"


def test_missing_context_fails_closed_not_open():
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "context_id": ""})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "CONTEXT_MISSING"


def test_e2_requires_authority_reference():
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "enforcement_class": "E2"})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "E2_AUTHORITY_REFERENCE_REQUIRED"


def test_e2_refused_even_with_reference_if_route_not_protected():
    bad = ExecutionRequest(**{**VALID_REQUEST.__dict__, "enforcement_class": "E2", "authority_reference": "CHG-2027-999"})
    profile = resolve_authority(bad, ROUTE)
    assert profile.authority_ok is False
    assert profile.refusal_reason == "ROUTE_NOT_AUTHORISED_FOR_E2"


def test_e2_authorised_when_route_is_protected_and_reference_present():
    protected_route = RouteEntitlement(**{**ROUTE.__dict__, "authority_class": "PROTECTED"})
    req = ExecutionRequest(**{**VALID_REQUEST.__dict__, "enforcement_class": "E2", "authority_reference": "CHG-2027-999"})
    profile = resolve_authority(req, protected_route)
    assert profile.authority_ok is True
