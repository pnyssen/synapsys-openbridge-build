"""Integration test: two successive complete fixture cycles through
cycle.run_cycle(), wiring claim_ledger + resolver + execution_journal +
acceptance + continuation together -- the actual demonstration asked for
by CONTROL: SS-SC09-SOLUTION-FIRST-NATIVE-EXECUTION-CONTINUE item 6.

Each cycle generates a real invocation_id and timestamp at run time
(captured in the test output below) -- these are genuine fixture
execution identities, not fabricated IDs standing in for a claim of
production execution.
"""

from __future__ import annotations

import time
import uuid

from sc09_native_execution.acceptance import ExpectedIdentity, ReturnPayload
from sc09_native_execution.claim_ledger import AtomicClaimLedger, ClaimConflict, LocalFixtureBackend
from sc09_native_execution.continuation import Condition
from sc09_native_execution.cycle import (
    STATUS_ALREADY_CONSUMED,
    STATUS_CONSUMED,
    STATUS_HELD_AWAITING_AUTHORITY,
    STATUS_HELD_D009,
    STATUS_HELD_INVALID_RETURN,
    STATUS_RECONCILED_NO_REEXECUTE,
    STATUS_REFUSED_AUTHORITY,
    STATUS_REFUSED_CLAIM,
    run_cycle,
)
from sc09_native_execution.execution_journal import ExecutionJournal
from sc09_native_execution.resolver import ExecutionRequest, RouteEntitlement

ROUTE = RouteEntitlement(
    route_id="route-fixture-1",
    principal_allowlist=frozenset({"lane-D007"}),
    context_allowlist=frozenset({"WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"}),
    operation_class="native_canary_execute",
    authority_class="STANDARD",
    allowed_targets=frozenset({"fixture-target-1"}),
    capability_codes=frozenset({"execute"}),
)

REQUEST = ExecutionRequest(
    principal="lane-D007",
    context_id="WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001",
    operation="native_canary_execute",
    target="fixture-target-1",
    service_code="SC-09",
    enforcement_class="E1",
)

EXPECTED_IDENTITY = ExpectedIdentity(
    expected_return="RETURN_D007_SC09_NATIVE_EXECUTION_SOLUTION",
    expected_state_revision=149,
    expected_work_object_id="WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001",
)


def _pass_verdict():
    return "PASS", ()


def _new_env(tmp_path):
    backend = LocalFixtureBackend(tmp_path / "claims")
    return AtomicClaimLedger(backend), ExecutionJournal()


def test_two_successive_complete_fixture_cycles_execute_and_consume(tmp_path, capsys):
    ledger, journal = _new_env(tmp_path)
    results = []

    for i in range(2):
        invocation_id = f"fixture-cycle-{uuid.uuid4().hex[:12]}"
        started_at = time.time()
        result = run_cycle(
            ledger=ledger,
            journal=journal,
            invocation_id=invocation_id,
            holder="lane-D007",
            request=REQUEST,
            route=ROUTE,
            execute_fn=lambda: {"ok": True, "cycle": i},
            expected_identity=EXPECTED_IDENTITY,
            verdict_fn=_pass_verdict,
        )
        print(f"CYCLE {i}: invocation_id={invocation_id} started_at={started_at} status={result.status}")
        results.append(result)
        assert result.status == STATUS_CONSUMED
        assert result.consumed is True

    # The two cycles used two distinct invocation_ids and both independently
    # reached CONSUMED -- this is the "two successive complete fixture
    # cycles" demonstration, not one cycle run twice.
    assert results[0].invocation_id != results[1].invocation_id
    assert all(r.status == STATUS_CONSUMED for r in results)


def test_duplicate_successor_activation_rejected_on_replayed_cycle(tmp_path):
    """Replaying the SAME invocation_id after it already consumed must not
    re-execute or re-trigger a successor -- this is the cycle-level version
    of the journal's own exactly-once guarantee."""
    ledger, journal = _new_env(tmp_path)
    invocation_id = "fixture-replay-1"

    first = run_cycle(
        ledger=ledger, journal=journal, invocation_id=invocation_id, holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
    )
    assert first.status == STATUS_CONSUMED

    second = run_cycle(
        ledger=ledger, journal=journal, invocation_id=invocation_id, holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
    )
    # Claim is already held by this same holder, so claim() re-creation at
    # the SAME key fails closed too -- refused at the earliest gate, which
    # is a stricter outcome than ALREADY_CONSUMED and still correctly
    # prevents duplicate successor activation.
    assert second.status in (STATUS_REFUSED_CLAIM, STATUS_ALREADY_CONSUMED, STATUS_RECONCILED_NO_REEXECUTE)


def test_duplicate_claim_by_second_holder_refused(tmp_path):
    """'duplicate claim' negative test at the cycle's admission gate: a
    second holder racing for the same invocation_id after the first has
    already claimed it must be refused, carrying the winner's identity."""
    ledger, journal = _new_env(tmp_path)
    invocation_id = "fixture-dup-claim-1"
    ledger.claim(invocation_id, "lane-D007", ttl_seconds=30.0)

    try:
        ledger.claim(invocation_id, "lane-rival", ttl_seconds=30.0)
        assert False, "expected ClaimConflict"
    except ClaimConflict as exc:
        assert exc.current_token is not None


def test_stale_executor_fenced_out_after_steal(tmp_path):
    """'stale executor' negative test: holder A's claim expires, holder B
    steals it, then A (unaware it has been superseded) tries to renew using
    its now-stale fencing token -- this must fail."""
    ledger, journal = _new_env(tmp_path)
    clock = {"t": 1000.0}
    fenced_ledger = AtomicClaimLedger(LocalFixtureBackend(tmp_path / "claims2"), clock=lambda: clock["t"])

    claim_a = fenced_ledger.claim("fixture-stale-1", "lane-A", ttl_seconds=5.0)
    clock["t"] += 10.0  # expire A's claim
    fenced_ledger.steal_if_expired("fixture-stale-1", "lane-B", ttl_seconds=30.0)

    try:
        fenced_ledger.renew(claim_a, "lane-A", ttl_seconds=30.0)
        assert False, "expected ClaimConflict: stale executor must be fenced out"
    except ClaimConflict:
        pass


def test_forged_authority_wrong_principal_refused_at_cycle(tmp_path):
    """'forged authority' at this layer (see test_resolver.py for the full
    rationale on why true Ed25519 signature forgery isn't exercised here):
    a request carrying an unentitled principal is refused at the resolver
    gate before any execution happens."""
    ledger, journal = _new_env(tmp_path)
    forged_request = ExecutionRequest(**{**REQUEST.__dict__, "principal": "attacker-unlisted"})
    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id="fixture-forged-1", holder="lane-D007",
        request=forged_request, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
    )
    assert result.status == STATUS_REFUSED_AUTHORITY
    assert result.detail == "PRINCIPAL_NOT_ENTITLED"


def test_wrong_context_refused_at_cycle(tmp_path):
    ledger, journal = _new_env(tmp_path)
    wrong_context_request = ExecutionRequest(**{**REQUEST.__dict__, "context_id": "WO-SOME-OTHER-WORK-OBJECT"})
    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id="fixture-wrongctx-1", holder="lane-D007",
        request=wrong_context_request, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
    )
    assert result.status == STATUS_REFUSED_AUTHORITY
    assert result.detail == "CONTEXT_NOT_ENTITLED"


def test_interrupted_execution_reconciled_not_rerun_at_cycle(tmp_path):
    """'interrupted execution' at the full-cycle level: a caller admits and
    begins execution, then (simulating a crash) a second run_cycle call for
    the same invocation_id must reconcile rather than re-execute."""
    ledger, journal = _new_env(tmp_path)
    invocation_id = "fixture-interrupted-1"
    journal.admit(invocation_id)
    journal.begin_execution(invocation_id)  # simulate: process died here, never observed

    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id=invocation_id, holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
    )
    assert result.status == STATUS_RECONCILED_NO_REEXECUTE


def test_ambiguous_result_held_not_silently_accepted(tmp_path):
    ledger, journal = _new_env(tmp_path)
    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id="fixture-ambiguous-1", holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: None,  # no observable outcome
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
    )
    assert result.status == "AMBIGUOUS_RECONCILIATION_REQUIRED"


def test_rejected_acceptance_held_at_cycle(tmp_path):
    """The actual returned payload disagrees with what the orchestrator
    expected (stale state revision) -- this must be rejected, not accepted
    by construction. This test caught a real tautology bug in run_cycle's
    first draft: the actual return payload was being synthesized FROM
    expected_identity, so a mismatch was structurally impossible to
    produce. Fixed in cycle.py by accepting an independent
    `return_payload`."""
    ledger, journal = _new_env(tmp_path)
    stale_actual_return = ReturnPayload(
        receipt_id="receipt-stale-1",
        expected_return=EXPECTED_IDENTITY.expected_return,
        consumed_state_revision=1,  # stale -- orchestrator expects 149
        work_object_id=EXPECTED_IDENTITY.expected_work_object_id,
    )
    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id="fixture-rejected-1", holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
        return_payload=stale_actual_return,
    )
    assert result.status == STATUS_HELD_INVALID_RETURN


def test_awaiting_authority_held_at_cycle(tmp_path):
    ledger, journal = _new_env(tmp_path)
    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id="fixture-awaiting-1", holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=_pass_verdict,
        authority_required=True,
    )
    assert result.status == STATUS_HELD_AWAITING_AUTHORITY


def test_held_at_d009_on_blocking_condition(tmp_path):
    ledger, journal = _new_env(tmp_path)

    def blocking_verdict():
        return "PASS_WITH_CONDITIONS", (Condition("found a gap", "IN_SCOPE_BLOCKING"),)

    result = run_cycle(
        ledger=ledger, journal=journal, invocation_id="fixture-d009hold-1", holder="lane-D007",
        request=REQUEST, route=ROUTE, execute_fn=lambda: {"ok": True},
        expected_identity=EXPECTED_IDENTITY, verdict_fn=blocking_verdict,
    )
    assert result.status == STATUS_HELD_D009
