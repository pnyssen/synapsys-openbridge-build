"""Tests for the execution journal: interrupted-execution reconciliation,
ambiguous-outcome handling, and exactly-once consumption."""

import pytest

from sc09_native_execution.execution_journal import ExecutionJournal, InvalidTransition, JournalState


def test_admit_then_execute_then_observe_then_accept_then_consume():
    journal = ExecutionJournal()
    journal.admit("inv-1")
    entry = journal.begin_execution("inv-1")
    assert entry.state == JournalState.EXECUTING
    journal.observe("inv-1", {"result": "ok"})
    journal.accept("inv-1")
    entry, newly_consumed = journal.consume("inv-1")
    assert newly_consumed is True
    assert entry.state == JournalState.CONSUMED


def test_interrupted_execution_reconciles_instead_of_rerunning():
    """'interrupted execution' negative test: a caller crashes after
    OBSERVED but before this process restarts and calls begin_execution
    again for the same invocation_id. It must reconcile against the
    recorded state, not execute a second time."""
    journal = ExecutionJournal()
    journal.admit("inv-1")
    journal.begin_execution("inv-1")
    journal.observe("inv-1", {"result": "ok"})

    entry = journal.begin_execution("inv-1")  # simulated restart, same invocation_id
    assert entry.state == JournalState.OBSERVED  # not reset to EXECUTING


def test_ambiguous_result_is_a_named_state_not_silently_treated_as_success():
    journal = ExecutionJournal()
    journal.admit("inv-1")
    journal.begin_execution("inv-1")
    entry = journal.mark_ambiguous("inv-1")
    assert entry.state == JournalState.AMBIGUOUS


def test_recoverable_failure_allows_retry_execution():
    journal = ExecutionJournal()
    journal.admit("inv-1")
    journal.begin_execution("inv-1")
    journal.mark_recoverable_failure("inv-1")
    entry = journal.begin_execution("inv-1")
    assert entry.state == JournalState.EXECUTING


def test_duplicate_successor_activation_rejected_on_second_consume():
    journal = ExecutionJournal()
    journal.admit("inv-1")
    journal.begin_execution("inv-1")
    journal.observe("inv-1", "ok")
    journal.accept("inv-1")
    journal.consume("inv-1")

    entry, newly_consumed = journal.consume("inv-1")
    assert newly_consumed is False
    assert entry.state == JournalState.CONSUMED


def test_consume_before_accept_is_invalid_transition():
    journal = ExecutionJournal()
    journal.admit("inv-1")
    journal.begin_execution("inv-1")
    journal.observe("inv-1", "ok")
    with pytest.raises(InvalidTransition):
        journal.consume("inv-1")


def test_begin_execution_without_admit_fails_closed():
    journal = ExecutionJournal()
    with pytest.raises(InvalidTransition):
        journal.begin_execution("inv-never-admitted")


def test_double_admit_same_invocation_id_rejected():
    journal = ExecutionJournal()
    journal.admit("inv-1")
    with pytest.raises(InvalidTransition):
        journal.admit("inv-1")
