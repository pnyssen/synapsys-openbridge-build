"""Tests for the ported Universal Service Return Validator acceptance
contract: identity match, duplicate/idempotency replay, authority gating."""

from sc09_native_execution.acceptance import ExecutionRun, ExpectedIdentity, ReturnPayload, validate_return

EXPECTED = ExpectedIdentity(
    expected_return="RETURN_D007_SC09_NATIVE_EXECUTION_SOLUTION",
    expected_state_revision=149,
    expected_work_object_id="WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001",
)


def _matching_payload(receipt_id="receipt-1"):
    return ReturnPayload(
        receipt_id=receipt_id,
        expected_return=EXPECTED.expected_return,
        consumed_state_revision=EXPECTED.expected_state_revision,
        work_object_id=EXPECTED.expected_work_object_id,
    )


def test_matching_identity_accepted():
    run = ExecutionRun(run_id="run-1", receipt_ref=None, return_valid=False, authority_required=False)
    decision = validate_return(run, _matching_payload(), EXPECTED)
    assert decision.valid is True
    assert decision.duplicate is False
    assert decision.target_state == "accepted"


def test_rejected_acceptance_on_identity_mismatch():
    """'rejected acceptance' negative test: wrong expected_return."""
    run = ExecutionRun(run_id="run-1", receipt_ref=None, return_valid=False, authority_required=False)
    bad = _matching_payload()
    bad = ReturnPayload(**{**bad.__dict__, "expected_return": "SOME_OTHER_RETURN"})
    decision = validate_return(run, bad, EXPECTED)
    assert decision.valid is False
    assert decision.target_state == "held"
    assert "EXPECTED_RETURN_MISMATCH" in decision.hold_reason


def test_wrong_context_state_revision_mismatch_held():
    run = ExecutionRun(run_id="run-1", receipt_ref=None, return_valid=False, authority_required=False)
    bad = _matching_payload()
    bad = ReturnPayload(**{**bad.__dict__, "consumed_state_revision": 1})
    decision = validate_return(run, bad, EXPECTED)
    assert decision.valid is False
    assert "STATE_REVISION_MISMATCH" in decision.hold_reason


def test_authority_required_holds_awaiting_authority_not_auto_continued():
    run = ExecutionRun(run_id="run-1", receipt_ref=None, return_valid=False, authority_required=True)
    decision = validate_return(run, _matching_payload(), EXPECTED)
    assert decision.valid is True
    assert decision.target_state == "awaiting_authority"


def test_lost_acknowledgement_reconciled_via_duplicate_receipt_no_reprocessing():
    """'lost acknowledgement' negative test: the caller resends the same
    receipt_id after never seeing the original reply. The run already
    recorded that receipt as validated -- the real production idempotency
    path must replay that decision, not reprocess (which, combined with
    continuation, is exactly what prevents duplicate successor activation)."""
    run = ExecutionRun(run_id="run-1", receipt_ref="receipt-1", return_valid=True, authority_required=True)
    decision = validate_return(run, _matching_payload("receipt-1"), EXPECTED)
    assert decision.duplicate is True
    assert decision.valid is True
    assert decision.target_state == "accepted"  # not awaiting_authority again -- replayed, not reprocessed


def test_duplicate_requires_receipt_match_not_just_prior_valid_run():
    """A different receipt_id on an otherwise-valid-looking run is NOT a
    duplicate -- it must go through full identity/authority evaluation."""
    run = ExecutionRun(run_id="run-1", receipt_ref="receipt-OLD", return_valid=True, authority_required=False)
    decision = validate_return(run, _matching_payload("receipt-NEW"), EXPECTED)
    assert decision.duplicate is False
    assert decision.valid is True
    assert decision.target_state == "accepted"
