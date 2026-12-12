"""Tests for canary_adapter.CanarySeenIds -- the atomic, durable
replacement for invocation-canary's in-process `sd.seen` set."""

from __future__ import annotations

import threading

from sc09_native_execution.canary_adapter import CanarySeenIds
from sc09_native_execution.claim_ledger import AtomicClaimLedger, LocalFixtureBackend


def _new_adapter(tmp_path, holder="lane-D007"):
    backend = LocalFixtureBackend(tmp_path / "canary_claims")
    ledger = AtomicClaimLedger(backend)
    return CanarySeenIds(ledger, holder)


def test_fresh_invocation_id_not_seen_then_seen_after_add(tmp_path):
    seen = _new_adapter(tmp_path)
    assert seen.has("inv-fresh-1") is False
    seen.add("inv-fresh-1")
    assert seen.has("inv-fresh-1") is True


def test_has_itself_atomically_marks_seen_matching_live_add_then_verify_order(tmp_path):
    """The live node calls has() then add() for a NEW invocation; both
    must agree the id is now claimed for any third caller."""
    seen_caller = _new_adapter(tmp_path)
    seen_third_party = CanarySeenIds(seen_caller._ledger, "lane-rival")

    assert seen_caller.has("inv-2") is False
    seen_caller.add("inv-2")
    assert seen_third_party.has("inv-2") is True


def test_replay_of_same_invocation_id_refused(tmp_path):
    seen = _new_adapter(tmp_path)
    seen.add("inv-replay-1")

    seen_again = CanarySeenIds(seen._ledger, "lane-D007")
    assert seen_again.has("inv-replay-1") is True


def test_durability_across_simulated_redeploy(tmp_path):
    """'Durable across redeploys' demonstration: the live sd.seen set is
    in-process ($getWorkflowStaticData), so a NEW process (simulated here
    by constructing a brand-new CanarySeenIds/AtomicClaimLedger wrapping
    the SAME backend directory, as a redeployed workflow would reconnect
    to the same durable store) must still see the earlier claim -- see
    test_regression_original_defects.py for the contrasting case where an
    in-memory-only set does NOT survive this."""
    backend_dir = tmp_path / "canary_claims_durable"
    ledger_before_redeploy = AtomicClaimLedger(LocalFixtureBackend(backend_dir))
    seen_before = CanarySeenIds(ledger_before_redeploy, "lane-D007")
    seen_before.add("inv-durable-1")

    # Simulated redeploy: fresh Python objects, same backing store.
    ledger_after_redeploy = AtomicClaimLedger(LocalFixtureBackend(backend_dir))
    seen_after = CanarySeenIds(ledger_after_redeploy, "lane-D007")
    assert seen_after.has("inv-durable-1") is True


def test_concurrent_has_calls_for_same_invocation_id_exactly_one_false(tmp_path):
    """Closes the narrower has-then-add race the live code's own comment
    flags: with the atomic adapter, concurrent has() calls for the SAME
    new invocation_id must yield exactly one False (the winner, who then
    proceeds) and all others True (already seen) -- not two or more
    Falses, which would mean two callers both believed themselves first."""
    backend = LocalFixtureBackend(tmp_path / "canary_claims_race")
    ledger = AtomicClaimLedger(backend)
    n_threads = 12
    barrier = threading.Barrier(n_threads)
    results = [None] * n_threads

    def worker(i):
        seen = CanarySeenIds(ledger, f"lane-{i}")
        barrier.wait()
        results[i] = seen.has("inv-race-1")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(False) == 1, f"expected exactly one winner, got {results}"
    assert results.count(True) == n_threads - 1
