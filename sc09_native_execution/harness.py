"""Native two-cycle acceptance harness -- CONTROL:
SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3 item 7 ("Prepare the native
two-cycle acceptance harness").

Where tests/test_cycle_integration.py's two-cycle demonstration used an
abstract, self-consistent fixture ExecutionRequest/RouteEntitlement pair
(deliberately preserved unchanged, per this instruction's own "preserve...
the demonstrated two-cycle fixture"), this harness wires the SAME
cycle.run_cycle() orchestrator to the REAL-schema-shaped entitlement layer
in odoo_entitlement.py, using the actual confirmed-live Work Object and
route row shapes (WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001,
CTX-SS, the real SC-09 carrier route RKm9SGtRU0elNB2B). It is a reusable
function, not a one-off script, so a future session (or a real integration
once a CR authorises it) can call it directly against live row data
fetched from Odoo instead of the row dicts below, with no other code
changed.
"""

from __future__ import annotations

import uuid
from typing import Callable, Optional

from .acceptance import ReturnPayload
from .claim_ledger import AtomicClaimLedger, LocalFixtureBackend
from .continuation import Condition
from .cycle import CycleResult, run_cycle
from .execution_journal import ExecutionJournal
from .odoo_entitlement import WorkObjectRecord, build_request_from_work_object, build_route_entitlement_from_odoo


def run_two_cycle_acceptance_harness(
    *,
    work_object_row: dict,
    route_row: dict,
    route_id: str,
    principal: str,
    operation: str,
    target: str,
    service_code: str,
    enforcement_class: str,
    ledger: Optional[AtomicClaimLedger] = None,
    journal: Optional[ExecutionJournal] = None,
    execute_fn: Optional[Callable[[], object]] = None,
    verdict_fn: Optional[Callable[[], tuple[str, tuple]]] = None,
    claim_backend_root=None,
) -> list[CycleResult]:
    """Runs two successive, independent complete cycles through
    cycle.run_cycle(), using entitlement resolved from real Odoo row
    shapes (via odoo_entitlement.py) rather than abstract fixture strings.
    Returns both CycleResults for the caller to inspect; raises nothing
    itself -- a refused/held cycle is a valid, informative result, not an
    exception, matching how cycle.run_cycle() itself behaves.
    """
    if ledger is None:
        if claim_backend_root is None:
            raise ValueError("either `ledger` or `claim_backend_root` must be provided")
        ledger = AtomicClaimLedger(LocalFixtureBackend(claim_backend_root))
    if journal is None:
        journal = ExecutionJournal()
    if execute_fn is None:
        execute_fn = lambda: {"ok": True}
    if verdict_fn is None:
        verdict_fn = lambda: ("PASS", ())

    work_object = WorkObjectRecord.from_row(work_object_row)
    route = build_route_entitlement_from_odoo(
        route_row,
        route_id=route_id,
        principal_allowlist=frozenset({principal}),
        capability_codes=frozenset({"execute"}),
    )

    from .acceptance import ExpectedIdentity

    expected_identity = ExpectedIdentity(
        expected_return=work_object.expected_return_ref or "",
        expected_state_revision=work_object.current_state_revision or 0,
        expected_work_object_id=work_object.work_object_code,
    )
    actual_return_payload = ReturnPayload(
        receipt_id=None,
        expected_return=expected_identity.expected_return,
        consumed_state_revision=expected_identity.expected_state_revision,
        work_object_id=expected_identity.expected_work_object_id,
    )

    results = []
    for _ in range(2):
        invocation_id = f"native-harness-{uuid.uuid4().hex[:12]}"
        request = build_request_from_work_object(
            work_object, principal=principal, operation=operation, target=target,
            service_code=service_code, enforcement_class=enforcement_class,
        )
        result = run_cycle(
            ledger=ledger, journal=journal, invocation_id=invocation_id, holder=principal,
            request=request, route=route, execute_fn=execute_fn,
            expected_identity=expected_identity, verdict_fn=verdict_fn,
            return_payload=actual_return_payload,
        )
        results.append(result)
    return results
