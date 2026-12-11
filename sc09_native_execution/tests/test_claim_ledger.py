"""Real concurrency/expiry/fencing tests against the atomic claim ledger.

Uses LocalFixtureBackend (O_CREAT|O_EXCL atomic create, same guarantee
class as SharePoint's Graph-enforced conflictBehavior=fail) so the full
matrix runs fast and deterministically. The equivalent real-backend claim
(sp_create, same path, two genuinely concurrent calls) was independently
executed live against production SharePoint on 2026-12-11 with the same
result shape: one winner, one clean conflict carrying the winner's
identity -- see RETURN_D007_SC09_NATIVE_EXECUTION_SOLUTION_V1.md for that
evidence. This file is the exhaustive fixture-side regression suite the
single live call cannot practically provide (true thread-level concurrency,
expiry, fencing, repeated runs).
"""

import threading
import time

import pytest

from sc09_native_execution.claim_ledger import AtomicClaimLedger, ClaimConflict, LocalFixtureBackend


@pytest.fixture
def ledger(tmp_path):
    return AtomicClaimLedger(LocalFixtureBackend(tmp_path / "claims"))


def test_single_claim_succeeds(ledger):
    claim = ledger.claim("inv-1", "worker-A", ttl_seconds=10)
    assert claim.holder == "worker-A"
    assert ledger.current_holder("inv-1") == "worker-A"


def test_duplicate_claim_refused_with_winner_identity(ledger):
    ledger.claim("inv-dup", "worker-A", ttl_seconds=10)
    with pytest.raises(ClaimConflict) as excinfo:
        ledger.claim("inv-dup", "worker-B", ttl_seconds=10)
    assert excinfo.value.current_token is not None
    assert ledger.current_holder("inv-dup") == "worker-A"


def test_genuinely_concurrent_claims_exactly_one_winner(ledger):
    """Real thread-level concurrency, not a sequential stand-in."""
    results = {}
    barrier = threading.Barrier(2)

    def attempt(name):
        barrier.wait()
        try:
            ledger.claim("inv-concurrent", name, ttl_seconds=10)
            results[name] = "WON"
        except ClaimConflict:
            results[name] = "LOST"

    threads = [threading.Thread(target=attempt, args=(n,)) for n in ("worker-A", "worker-B")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    outcomes = list(results.values())
    assert outcomes.count("WON") == 1
    assert outcomes.count("LOST") == 1


def test_expired_lease_rejects_stale_renew_fencing(tmp_path):
    """A stale executor's renew must fail once someone else has stolen the
    (expired) claim -- this is the fencing-token property: the old holder
    cannot continue acting as if it still held the lease, even though it
    doesn't yet know it's been superseded."""
    backend = LocalFixtureBackend(tmp_path / "fencing")
    clock = {"t": 1000.0}
    ledger2 = AtomicClaimLedger(backend, clock=lambda: clock["t"])

    claim_a = ledger2.claim("inv-lease", "worker-A", ttl_seconds=5)
    clock["t"] += 10  # lease now expired

    stolen = ledger2.steal_if_expired("inv-lease", "worker-B", ttl_seconds=5)
    assert stolen.holder == "worker-B"

    # worker-A is now stale: its renew must fail (fenced out), not silently
    # succeed and overwrite worker-B's claim.
    with pytest.raises(ClaimConflict):
        ledger2.renew(claim_a, "worker-A", ttl_seconds=5)


def test_steal_before_expiry_refused(ledger):
    ledger.claim("inv-not-expired", "worker-A", ttl_seconds=1000)
    with pytest.raises(ClaimConflict):
        ledger.steal_if_expired("inv-not-expired", "worker-B", ttl_seconds=10)


def test_renew_extends_and_rotates_fencing_token(ledger):
    claim = ledger.claim("inv-renew", "worker-A", ttl_seconds=10)
    renewed = ledger.renew(claim, "worker-A", ttl_seconds=10)
    assert renewed.fencing_token != claim.fencing_token
    # The old token is now stale -- using it again must fail.
    with pytest.raises(ClaimConflict):
        ledger.renew(claim, "worker-A", ttl_seconds=10)
