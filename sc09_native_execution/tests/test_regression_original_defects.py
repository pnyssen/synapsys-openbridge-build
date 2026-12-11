"""Original-failure regression tests -- CONTROL:
SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3 item 6 ("original-failure
regression tests").

These encode the two live defects literally (copied from the actual node
code, re-confirmed unchanged this session), run them side-by-side against
the fix, and assert the fix changes the outcome. The point is to prove the
fix matters, not just that the fix's own logic is internally consistent.
"""

from __future__ import annotations

from sc09_native_execution.canary_adapter import CanarySeenIds
from sc09_native_execution.claim_ledger import AtomicClaimLedger, LocalFixtureBackend
from sc09_native_execution.resolver import ExecutionRequest, RouteEntitlement, resolve_authority


def _legacy_authority_ok_stub(route_capability_codes_cover_required: bool) -> bool:
    """Literal behaviour of the live "Resolve Execution Profile" node
    (vi9KRmeiq1o1VdyO), re-confirmed unchanged this turn: inside
    `liveProviders.map`, every route object is built with the line
    `authority_ok:true,` -- a constant, never a function of the request's
    principal, context, target, or the route's own x_context_id /
    x_authority_class. The only thing that currently affects eligibility
    downstream is the separate `required.every(c=>p.route_capability_codes
    .includes(c))` capability-code check in the `eligible` filter -- which
    this stub models via its one parameter, to keep the comparison
    apples-to-apples (both functions asked "is this route eligible given
    its capability codes," and only resolve_authority additionally asks
    about identity/context/target)."""
    return True  # exactly what the live line does, regardless of the parameter


def test_legacy_stub_would_wrongly_authorise_wrong_context_request():
    """Demonstrates the live defect is real and the fix changes behaviour:
    a request for a Context the route is NOT entitled to is wrongly
    authorised by the legacy stub (as production does today) and
    correctly refused by resolve_authority()."""
    route = RouteEntitlement(
        route_id="route-sc09-real-shape",
        principal_allowlist=frozenset({"lane-D007"}),
        context_allowlist=frozenset({"1"}),  # CTX-SS, numeric id 1 -- confirmed live
        operation_class="controller_runtime",
        authority_class="CONTROLLER_NON_VALUE_AUTHORITY",  # confirmed live value, not a value this fixture invented
        allowed_targets=frozenset({"Governed runtime/projection"}),  # confirmed live x_target_system value
        capability_codes=frozenset({"execute"}),
    )
    wrong_context_request = ExecutionRequest(
        principal="lane-D007",
        context_id="999",  # a Context this route is not bound to
        operation="controller_runtime",
        target="Governed runtime/projection",
        service_code="SC-09",
        enforcement_class="E1",
    )

    legacy_result = _legacy_authority_ok_stub(route_capability_codes_cover_required=True)
    fixed_result = resolve_authority(wrong_context_request, route)

    assert legacy_result is True  # the live bug: wrongly permissive
    assert fixed_result.authority_ok is False  # the fix: correctly refuses
    assert fixed_result.refusal_reason == "CONTEXT_NOT_ENTITLED"


def test_legacy_stub_would_wrongly_authorise_unentitled_principal():
    route = RouteEntitlement(
        route_id="route-sc09-real-shape",
        principal_allowlist=frozenset({"lane-D007"}),
        context_allowlist=frozenset({"1"}),
        operation_class="controller_runtime",
        authority_class="CONTROLLER_NON_VALUE_AUTHORITY",
        allowed_targets=frozenset({"Governed runtime/projection"}),
        capability_codes=frozenset({"execute"}),
    )
    forged_request = ExecutionRequest(
        principal="attacker-unlisted",
        context_id="1",
        operation="controller_runtime",
        target="Governed runtime/projection",
        service_code="SC-09",
        enforcement_class="E1",
    )

    assert _legacy_authority_ok_stub(route_capability_codes_cover_required=True) is True
    assert resolve_authority(forged_request, route).authority_ok is False


class _InMemorySeenIds:
    """Literal behaviour of the live invocation-canary replay set:
    `$getWorkflowStaticData('global')`-backed, i.e. a plain dict that
    exists only inside the current process. A redeploy (new process) gets
    a FRESH empty dict -- the live code's own comment calls this out as
    "not durable across redeploys" (gap it names itself, unchanged this
    turn: versionCounter 7)."""

    def __init__(self):
        self._seen: dict[str, int] = {}

    def has(self, invocation_id: str) -> bool:
        return invocation_id in self._seen

    def add(self, invocation_id: str) -> None:
        self._seen[invocation_id] = 1


def test_in_memory_replay_set_loses_state_across_simulated_redeploy():
    """Demonstrates the live durability defect is real: a replayed
    invocation_id is wrongly treated as fresh after a simulated redeploy
    with the legacy in-memory set, but correctly still refused with the
    atomic-ledger-backed adapter (see test_canary_adapter.py's
    test_durability_across_simulated_redeploy for the positive case)."""
    legacy_seen = _InMemorySeenIds()
    legacy_seen.add("inv-legacy-1")
    # Simulated redeploy: a brand-new process gets a brand-new static-data
    # dict -- there is no file, no database, nothing to reconnect to.
    legacy_seen_after_redeploy = _InMemorySeenIds()
    assert legacy_seen_after_redeploy.has("inv-legacy-1") is False  # the live bug: wrongly "not seen"


def test_fixed_adapter_retains_state_across_simulated_redeploy(tmp_path):
    backend_dir = tmp_path / "canary_claims_regression"
    ledger_before = AtomicClaimLedger(LocalFixtureBackend(backend_dir))
    CanarySeenIds(ledger_before, "lane-D007").add("inv-fixed-1")

    ledger_after_redeploy = AtomicClaimLedger(LocalFixtureBackend(backend_dir))
    seen_after = CanarySeenIds(ledger_after_redeploy, "lane-D007")
    assert seen_after.has("inv-fixed-1") is True  # the fix: correctly still "seen"
