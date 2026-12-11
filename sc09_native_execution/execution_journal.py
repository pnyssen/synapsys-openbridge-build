"""Durable execution journal with explicit lifecycle states.

ADMITTED -> EXECUTING -> OBSERVED -> ACCEPTED -> CONSUMED, plus
RECOVERABLE_FAILURE and AMBIGUOUS as explicit states rather than silently
treating a timeout as "nothing happened" (the ecosystem's own stated rule,
SYNAPSYS.md section 15: "false Verified claim" is a named regression class
to test against; this module's AMBIGUOUS state exists precisely to avoid
manufacturing a false claim either way).

Interrupted-execution recovery: before starting an execution attempt, a
caller must check whether a journal entry already exists for this
invocation_id. If it does and is already EXECUTING, OBSERVED, ACCEPTED or
CONSUMED, the caller reconciles against that recorded state instead of
re-executing -- this is the "do not assume a timeout means nothing
happened" rule, implemented as a lookup-before-execute discipline rather
than a hope.

CONSUMED is terminal: once reached, an attempt to consume the same entry
again is a no-op that returns the already-recorded consumption, not a
second execution -- this is "Accepted result -> consumed exactly once"
and "duplicate successor activation -> rejected", enforced here at the
journal layer in addition to (not instead of) the acceptance layer's own
receipt_id idempotency (acceptance.py), which is this ecosystem's real,
already-production mechanism for that same property.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class JournalState(str, Enum):
    ADMITTED = "ADMITTED"
    EXECUTING = "EXECUTING"
    OBSERVED = "OBSERVED"
    ACCEPTED = "ACCEPTED"
    CONSUMED = "CONSUMED"
    RECOVERABLE_FAILURE = "RECOVERABLE_FAILURE"
    AMBIGUOUS = "AMBIGUOUS"


class InvalidTransition(Exception):
    pass


_ALLOWED: dict[JournalState, frozenset[JournalState]] = {
    JournalState.ADMITTED: frozenset({JournalState.EXECUTING}),
    JournalState.EXECUTING: frozenset({JournalState.OBSERVED, JournalState.RECOVERABLE_FAILURE, JournalState.AMBIGUOUS}),
    JournalState.OBSERVED: frozenset({JournalState.ACCEPTED, JournalState.RECOVERABLE_FAILURE}),
    JournalState.RECOVERABLE_FAILURE: frozenset({JournalState.EXECUTING}),
    JournalState.AMBIGUOUS: frozenset({JournalState.OBSERVED, JournalState.RECOVERABLE_FAILURE}),
    JournalState.ACCEPTED: frozenset({JournalState.CONSUMED}),
    JournalState.CONSUMED: frozenset(),  # terminal
}


@dataclass
class JournalEntry:
    invocation_id: str
    state: JournalState
    outcome: Optional[Any] = None
    history: list[JournalState] = field(default_factory=list)

    def transition(self, new_state: JournalState, outcome: Optional[Any] = None) -> "JournalEntry":
        if new_state not in _ALLOWED[self.state]:
            raise InvalidTransition(f"{self.state} -> {new_state} not allowed")
        self.history.append(self.state)
        self.state = new_state
        if outcome is not None:
            self.outcome = outcome
        return self


class ExecutionJournal:
    """In-memory for this fixture module; the production equivalent is a
    durable record (the existing `x_ss_service_execution_run` Odoo model
    already fills this role for the accept/consume end of the lifecycle --
    see acceptance.py). This class exists to make the full state machine,
    including the admit/execute/observe steps the live Odoo model doesn't
    itself enforce ordering over, independently testable."""

    def __init__(self):
        self._entries: dict[str, JournalEntry] = {}
        # A single instance-wide lock, not per-invocation_id: this is a
        # fixture-scale structure (admission volume here is not the
        # bottleneck this architecture is concerned with), and a single
        # lock is what actually closes the race found this turn -- see
        # the module-level note below and
        # tests/test_execution_journal_concurrency.py.
        self._lock = threading.Lock()

    def get(self, invocation_id: str) -> Optional[JournalEntry]:
        with self._lock:
            return self._entries.get(invocation_id)

    def admit(self, invocation_id: str) -> JournalEntry:
        with self._lock:
            if invocation_id in self._entries:
                raise InvalidTransition(f"{invocation_id} already admitted")
            entry = JournalEntry(invocation_id, JournalState.ADMITTED)
            self._entries[invocation_id] = entry
            return entry

    def begin_execution(self, invocation_id: str) -> JournalEntry:
        """Reconciliation point: if execution was already attempted,
        return the existing entry instead of allowing a fresh ADMITTED ->
        EXECUTING transition to run twice in parallel for the same
        invocation_id."""
        with self._lock:
            entry = self._entries.get(invocation_id)
            if entry is None:
                raise InvalidTransition(f"{invocation_id} not admitted")
            if entry.state != JournalState.ADMITTED and entry.state != JournalState.RECOVERABLE_FAILURE:
                return entry  # already executing/executed -- caller reconciles, does not re-run
            return entry.transition(JournalState.EXECUTING)

    def observe(self, invocation_id: str, outcome: Any) -> JournalEntry:
        with self._lock:
            entry = self._require(invocation_id)
            return entry.transition(JournalState.OBSERVED, outcome)

    def mark_ambiguous(self, invocation_id: str) -> JournalEntry:
        with self._lock:
            entry = self._require(invocation_id)
            return entry.transition(JournalState.AMBIGUOUS)

    def mark_recoverable_failure(self, invocation_id: str) -> JournalEntry:
        with self._lock:
            entry = self._require(invocation_id)
            return entry.transition(JournalState.RECOVERABLE_FAILURE)

    def accept(self, invocation_id: str) -> JournalEntry:
        with self._lock:
            entry = self._require(invocation_id)
            return entry.transition(JournalState.ACCEPTED)

    def consume(self, invocation_id: str) -> tuple[JournalEntry, bool]:
        """Returns (entry, newly_consumed). newly_consumed is False if this
        entry was already CONSUMED -- the caller must not select or run a
        successor action again in that case.

        FOUND AND FIXED this turn (test_execution_journal_concurrency.py):
        the first draft of this method read `entry.state`, decided
        `newly_consumed`, and transitioned without holding any lock. Two
        threads calling consume() on the same invocation_id at the same
        time could both observe state != CONSUMED and both transition --
        exactly the "duplicate successor activation" failure this method
        exists to prevent, and exactly the kind of race the atomic claim
        ledger (claim_ledger.py) already guards against at the admission
        end of the pipeline but this class, pre-fix, did not guard against
        at the consumption end."""
        with self._lock:
            entry = self._require(invocation_id)
            if entry.state == JournalState.CONSUMED:
                return entry, False
            entry.transition(JournalState.CONSUMED)
            return entry, True

    def _require(self, invocation_id: str) -> JournalEntry:
        entry = self._entries.get(invocation_id)
        if entry is None:
            raise InvalidTransition(f"{invocation_id} not admitted")
        return entry
