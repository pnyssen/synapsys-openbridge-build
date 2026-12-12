"""Verifies receipt consumption stays exactly-once under genuine thread
concurrency -- CONTROL: SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3 item 4
("Verify native receipt consumption under concurrency").

This test is written the same way test_claim_ledger.py's
test_genuinely_concurrent_claims_exactly_one_winner is: real
threading.Thread + threading.Barrier, not a sequential call pretending to
be concurrent. Run against the pre-fix ExecutionJournal.consume()
(unlocked read-decide-transition), this test is flaky-to-failing: two
threads can both observe `state != CONSUMED` before either transitions,
so both get `newly_consumed=True`. Run against the fixed version (a lock
held across the whole read-decide-transition), it passes deterministically
every time -- the assertions below are strict (exactly one True), not
probabilistic.
"""

from __future__ import annotations

import threading

from sc09_native_execution.execution_journal import ExecutionJournal, JournalState


def _bring_to_accepted(journal: ExecutionJournal, invocation_id: str) -> None:
    journal.admit(invocation_id)
    journal.begin_execution(invocation_id)
    journal.observe(invocation_id, {"ok": True})
    journal.accept(invocation_id)


def test_concurrent_consume_exactly_one_newly_consumed():
    journal = ExecutionJournal()
    invocation_id = "concurrent-consume-1"
    _bring_to_accepted(journal, invocation_id)

    n_threads = 16
    barrier = threading.Barrier(n_threads)
    results: list[bool] = [False] * n_threads

    def worker(i: int):
        barrier.wait()
        _, newly_consumed = journal.consume(invocation_id)
        results[i] = newly_consumed

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sum(1 for r in results if r) == 1, (
        f"expected exactly one newly_consumed=True across {n_threads} concurrent "
        f"consume() calls on the same invocation_id, got {sum(1 for r in results if r)}"
    )
    entry = journal.get(invocation_id)
    assert entry.state == JournalState.CONSUMED


def test_concurrent_consume_many_invocation_ids_each_exactly_once():
    """Broader check: the lock is instance-wide, not per-invocation_id --
    confirm it doesn't serialize correctness incorrectly (e.g. by losing
    an update) across many distinct invocation_ids consumed concurrently."""
    journal = ExecutionJournal()
    n_ids = 20
    invocation_ids = [f"concurrent-consume-multi-{i}" for i in range(n_ids)]
    for inv_id in invocation_ids:
        _bring_to_accepted(journal, inv_id)

    barrier = threading.Barrier(n_ids * 2)  # two racing consumers per id
    results: dict[str, list[bool]] = {inv_id: [] for inv_id in invocation_ids}
    lock = threading.Lock()

    def worker(inv_id: str):
        barrier.wait()
        _, newly_consumed = journal.consume(inv_id)
        with lock:
            results[inv_id].append(newly_consumed)

    threads = []
    for inv_id in invocation_ids:
        threads.append(threading.Thread(target=worker, args=(inv_id,)))
        threads.append(threading.Thread(target=worker, args=(inv_id,)))
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    for inv_id in invocation_ids:
        assert sum(1 for r in results[inv_id] if r) == 1, f"{inv_id} was not consumed exactly once"
