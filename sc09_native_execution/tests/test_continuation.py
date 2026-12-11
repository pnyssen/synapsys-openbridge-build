"""Tests for the ported Delegated Continuation Router successor gate."""

from sc09_native_execution.continuation import Condition, route_continuation


def test_pass_with_no_conditions_continues():
    decision = route_continuation("PASS")
    assert decision.continue_main_path is True
    assert decision.status == "CONTINUE"


def test_hold_verdict_blocks_even_with_no_conditions():
    decision = route_continuation("HOLD")
    assert decision.continue_main_path is False
    assert decision.status == "HOLD_AFFECTED_TRANSACTION"


def test_invalid_verdict_string_fails_closed_to_hold():
    """'ambiguous result' at the continuation layer: a verdict string the
    router doesn't recognise must never be treated as permissive."""
    decision = route_continuation("MAYBE")
    assert decision.continue_main_path is False
    assert decision.status == "HOLD"


def test_pass_with_conditions_blocking_condition_blocks():
    cond = Condition("found a gap", "IN_SCOPE_BLOCKING")
    decision = route_continuation("PASS_WITH_CONDITIONS", (cond,))
    assert decision.continue_main_path is False
    assert decision.blocking_conditions == (cond,)


def test_pass_with_conditions_non_blocking_routes_and_continues():
    cond = Condition("adjacent improvement noted", "ADJACENT_IMPROVEMENT")
    decision = route_continuation("PASS_WITH_CONDITIONS", (cond,))
    assert decision.continue_main_path is True
    assert decision.status == "ROUTE_CONDITIONS_AND_CONTINUE"
    assert decision.routed_conditions == (cond,)


def test_unknown_condition_classification_fails_closed_to_blocking():
    cond = Condition("weirdly classified", "NOT_A_REAL_CLASS")
    decision = route_continuation("PASS", (cond,))
    assert decision.continue_main_path is False


def test_router_never_grants_authority():
    """The live router's own output always carries authority_created:false,
    d009_authorises:false -- this module has no field for self-granted
    authority at all, which is the structural equivalent of that guarantee."""
    decision = route_continuation("PASS")
    assert not hasattr(decision, "authority_created")
    assert not hasattr(decision, "d009_authorises")
