"""The 13-case matrix from the corrective review's own synthetic JS test,
ported to Python against canary_decision.classify(). One case per line of
the review's own summary: "verified 201+matching readback admitted;
invalid signature refused; 409/412 replay refused; 403/429/500/503/missing
status/timeout/200 overwrite-or-other-response/201 without readback/201
mismatched readback unconfirmed." = 1 + 1 + 2 + 9 = 13.
"""

from __future__ import annotations

import pytest

from sc09_native_execution.canary_decision import ADMITTED, CLAIM_UNCONFIRMED, REPLAY, VERIFY_REFUSED, ClaimOutcome, classify


def test_verified_201_matching_readback_admitted():
    assert classify(ClaimOutcome(verified=True, status=201, readback=True, identity_match=True)) == ADMITTED


def test_invalid_signature_refused():
    assert classify(ClaimOutcome(verified=False, status=201, readback=True, identity_match=True)) == VERIFY_REFUSED


def test_409_replay_refused():
    assert classify(ClaimOutcome(verified=True, status=409)) == REPLAY


def test_412_replay_refused():
    assert classify(ClaimOutcome(verified=True, status=412)) == REPLAY


@pytest.mark.parametrize(
    "status,readback,identity_match",
    [
        (403, False, False),
        (429, False, False),
        (500, False, False),
        (503, False, False),
        (None, False, False),  # missing status
        (None, False, False),  # timeout -- also surfaces as missing/None status
        (200, False, False),  # overwrite-or-other-response
        (201, False, True),  # 201 without readback
        (201, True, False),  # 201 mismatched readback (readback happened but identity didn't match)
    ],
)
def test_unconfirmed_cases(status, readback, identity_match):
    assert classify(ClaimOutcome(verified=True, status=status, readback=readback, identity_match=identity_match)) == CLAIM_UNCONFIRMED


def test_fail_open_regression_any_unhandled_status_is_unconfirmed_not_admitted():
    """This is the specific regression C2 of the corrective review
    describes: a prior patch draft's `alreadyClaimed = status===409 ||
    status===412` meant any OTHER status (403/429/500/503/missing) fell
    through to `has()` returning False, i.e. silently treated as 'not
    seen' and allowed to proceed -- fail-open. classify() must never
    return ADMITTED for any status other than exactly 201 with both
    readback and identity_match true."""
    for status in (None, 200, 202, 400, 401, 403, 404, 429, 500, 502, 503, 504):
        result = classify(ClaimOutcome(verified=True, status=status, readback=False, identity_match=False))
        assert result != ADMITTED, f"status={status} must not be ADMITTED without confirmed create+readback"
