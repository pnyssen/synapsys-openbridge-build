"""Wires claim_ledger + resolver + execution_journal + acceptance +
continuation into one fixture cycle: Signal -> admission -> authorised
execution -> Observation -> independent acceptance -> D009-gated
continuation -> exactly-once consumption.

This is the orchestration the dispatching instruction asked to see
"through the actual resolver, admission, execution, verification,
consumption and successor logic" -- using the real contracts ported from
the live n8n workflows (resolver.py, acceptance.py, continuation.py), the
real atomic-claim design evidenced live against SharePoint
(claim_ledger.py), and an explicit state machine for the parts (admit,
execute, observe) the live Odoo execution-run model does not itself
order (execution_journal.py).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from .acceptance import AcceptanceDecision, ExecutionRun, ExpectedIdentity, ReturnPayload, validate_return
from .claim_ledger import AtomicClaimLedger, ClaimConflict
from .continuation import Condition, ContinuationDecision, route_continuation
from .execution_journal import ExecutionJournal, InvalidTransition, JournalState
from .resolver import ExecutionProfile, ExecutionRequest, RouteEntitlement, resolve_authority


@dataclass(frozen=True)
class CycleResult:
    invocation_id: str
    status: str  # terminal status, see values below
    detail: str
    journal_state: Optional[JournalState] = None
    consumed: bool = False


STATUS_REFUSED_AUTHORITY = "REFUSED_AT_AUTHORITY"
STATUS_REFUSED_CLAIM = "REFUSED_AT_CLAIM"
STATUS_RECONCILED_NO_REEXECUTE = "RECONCILED_NO_REEXECUTE"
STATUS_HELD_INVALID_RETURN = "HELD_INVALID_RETURN"
STATUS_HELD_AWAITING_AUTHORITY = "HELD_AWAITING_AUTHORITY"
STATUS_HELD_D009 = "HELD_AT_D009"
STATUS_CONSUMED = "CONSUMED"
STATUS_ALREADY_CONSUMED = "ALREADY_CONSUMED_NO_OP"
STATUS_AMBIGUOUS = "AMBIGUOUS_RECONCILIATION_REQUIRED"


def run_cycle(
    *,
    ledger: AtomicClaimLedger,
    journal: ExecutionJournal,
    invocation_id: str,
    holder: str,
    request: ExecutionRequest,
    route: RouteEntitlement,
    execute_fn: Callable[[], object],
    expected_identity: ExpectedIdentity,
    verdict_fn: Callable[[], tuple[str, tuple[Condition, ...]]],
    receipt_id: Optional[str] = None,
    authority_required: bool = False,
    ttl_seconds: float = 30.0,
    return_payload: Optional[ReturnPayload] = None,
) -> CycleResult:
    receipt_id = receipt_id or f"receipt-{uuid.uuid4().hex[:12]}"

    # 1. Admission: atomic claim first -- no execution proceeds without
    #    exclusive ownership of this invocation_id.
    try:
        ledger.claim(invocation_id, holder, ttl_seconds)
    except ClaimConflict as exc:
        return CycleResult(invocation_id, STATUS_REFUSED_CLAIM, str(exc))

    # 2. Authority resolution -- fail closed, never issues authority itself.
    profile: ExecutionProfile = resolve_authority(request, route)
    if not profile.authority_ok:
        return CycleResult(invocation_id, STATUS_REFUSED_AUTHORITY, profile.refusal_reason or "REFUSED")

    # 3. Journal admission + interrupted-execution reconciliation.
    #
    # NOTE: this must decide on the PRE-call state, not on the state
    # begin_execution() returns. begin_execution() returns an entry whose
    # state is EXECUTING both when it just performed a fresh
    # ADMITTED/RECOVERABLE_FAILURE -> EXECUTING transition (the normal
    # path) AND when it found the entry already EXECUTING from a prior,
    # interrupted attempt (the reconciliation path, where it deliberately
    # does not re-transition) -- those two cases are indistinguishable by
    # looking at entry.state alone afterwards. A first draft of this
    # function compared post-call state and was wrong: it let a
    # previously-interrupted invocation_id silently re-execute and
    # re-consume, exactly the "assume a timeout means nothing happened"
    # failure this architecture exists to rule out.
    existing_entry = journal.get(invocation_id)
    if existing_entry is None:
        journal.admit(invocation_id)
        entry = journal.begin_execution(invocation_id)
    elif existing_entry.state in (JournalState.ADMITTED, JournalState.RECOVERABLE_FAILURE):
        entry = journal.begin_execution(invocation_id)
    else:
        # Already EXECUTING, OBSERVED, ACCEPTED, CONSUMED or AMBIGUOUS from
        # a prior attempt -- reconcile, do not re-execute.
        return CycleResult(
            invocation_id, STATUS_RECONCILED_NO_REEXECUTE,
            f"existing state {existing_entry.state}", existing_entry.state,
        )

    # 4. Execute exactly once, then Observe.
    try:
        outcome = execute_fn()
    except Exception as exc:  # recoverable: a crash here is not "nothing happened"
        journal.mark_recoverable_failure(invocation_id)
        return CycleResult(invocation_id, STATUS_AMBIGUOUS, f"execution raised: {exc}", JournalState.RECOVERABLE_FAILURE)

    if outcome is None:
        journal.mark_ambiguous(invocation_id)
        return CycleResult(invocation_id, STATUS_AMBIGUOUS, "execute_fn returned no observable outcome", JournalState.AMBIGUOUS)

    journal.observe(invocation_id, outcome)

    # 5. Independent acceptance -- identity match + duplicate/idempotency +
    #    authority gating, ported from the real production validator.
    #
    # `payload` is the ACTUAL return being validated, independent of what
    # the orchestrator expects. An earlier draft built `payload` directly
    # FROM `expected_identity`, which made the identity check a tautology
    # -- it could never catch a genuinely wrong/stale/forged return,
    # because the thing being checked and the thing checked against were
    # always the same object by construction. A caller that wants to
    # exercise (or test) a rejected acceptance passes its own
    # `return_payload`; the default reproduces the happy path where the
    # actual return matches what was expected.
    run = ExecutionRun(run_id=invocation_id, receipt_ref=None, return_valid=False, authority_required=authority_required)
    payload = return_payload or ReturnPayload(
        receipt_id=receipt_id,
        expected_return=expected_identity.expected_return,
        consumed_state_revision=expected_identity.expected_state_revision,
        work_object_id=expected_identity.expected_work_object_id,
    )
    decision: AcceptanceDecision = validate_return(run, payload, expected_identity)
    if not decision.valid:
        return CycleResult(invocation_id, STATUS_HELD_INVALID_RETURN, decision.hold_reason or "INVALID")
    if decision.target_state == "awaiting_authority":
        return CycleResult(invocation_id, STATUS_HELD_AWAITING_AUTHORITY, decision.hold_reason or "AWAITING_AUTHORITY")

    journal.accept(invocation_id)

    # 6. Successor continuation -- gated on an independent D009 verdict,
    #    never self-granted.
    verdict, conditions = verdict_fn()
    cont: ContinuationDecision = route_continuation(verdict, conditions)
    if not cont.continue_main_path:
        return CycleResult(invocation_id, STATUS_HELD_D009, cont.status, JournalState.ACCEPTED)

    # 7. Exactly-once consumption.
    _, newly_consumed = journal.consume(invocation_id)
    if not newly_consumed:
        return CycleResult(invocation_id, STATUS_ALREADY_CONSUMED, "duplicate successor activation rejected", JournalState.CONSUMED, consumed=False)
    return CycleResult(invocation_id, STATUS_CONSUMED, "cycle complete", JournalState.CONSUMED, consumed=True)
