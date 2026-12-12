"""Independent acceptance validation.

Faithfully ports the decision logic actually read live from `Universal
Service Return Validator v1` (n8n workflow NJuSTx6uk40jntq8, node "Validate
Structured Return", active, versionCounter 22) -- not a new design. The
real workflow checks three independent things before anything is accepted:
identity match (expected_return / expected_state_revision /
expected_work_object_id all present and matching the payload), whether this
exact receipt_id was already validated as valid before (duplicate ->
replay the original decision, never reprocess), and whether the run
requires human authority before any successor transition (authority_required
-> awaiting_authority, no auto-continuation even if the return itself is
otherwise valid).

Only the identity/duplicate/authority-gating core is ported here; the full
workflow also runs an extensive Goal-to-Value field/semantic policy check
(benefit/asset state machine, E2-required fields) specific to this
ecosystem's governance schema, which this fixture module does not need to
duplicate to exercise the acceptance contract under test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ExecutionRun:
    run_id: str
    receipt_ref: Optional[str]
    return_valid: bool
    authority_required: bool


@dataclass(frozen=True)
class ReturnPayload:
    receipt_id: str
    expected_return: str
    consumed_state_revision: int
    work_object_id: str


@dataclass(frozen=True)
class ExpectedIdentity:
    expected_return: str
    expected_state_revision: int
    expected_work_object_id: str


@dataclass(frozen=True)
class AcceptanceDecision:
    run_id: str
    valid: bool
    duplicate: bool
    target_state: str  # "accepted" | "awaiting_authority" | "held"
    hold_reason: Optional[str]


def validate_return(
    run: ExecutionRun,
    payload: ReturnPayload,
    expected: ExpectedIdentity,
) -> AcceptanceDecision:
    duplicate = bool(
        payload.receipt_id and run.receipt_ref and run.receipt_ref == payload.receipt_id and run.return_valid
    )
    if duplicate:
        return AcceptanceDecision(run.run_id, True, True, "accepted", None)

    expected_return_match = bool(expected.expected_return) and payload.expected_return == expected.expected_return
    state_revision_match = payload.consumed_state_revision == expected.expected_state_revision
    work_object_match = bool(expected.expected_work_object_id) and payload.work_object_id == expected.expected_work_object_id
    identity_valid = expected_return_match and state_revision_match and work_object_match

    if not identity_valid:
        faults = []
        if not expected_return_match:
            faults.append("EXPECTED_RETURN_MISMATCH")
        if not state_revision_match:
            faults.append("STATE_REVISION_MISMATCH")
        if not work_object_match:
            faults.append("WORK_OBJECT_MISMATCH")
        return AcceptanceDecision(run.run_id, False, False, "held", "Return rejected: " + ", ".join(faults))

    if run.authority_required:
        return AcceptanceDecision(
            run.run_id, True, False, "awaiting_authority",
            "Validated Service return requires human authority before protected transition.",
        )

    return AcceptanceDecision(run.run_id, True, False, "accepted", None)
