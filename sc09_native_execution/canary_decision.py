"""Admission decision for the corrected invocation-canary flow --
CONTROL: SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3, corrective review
`RETURN_D007_SC09_V3_NATIVE_PATCH_CORRECTIVE_REVIEW_20261211_v1.md`
(SHA-256 `9e7260a685abf31d8a5c7486f6617ccfe97a580fecae5df214d5455dc920ffa7`,
7815 bytes, independently recomputed from the raw bytes this turn, not
merely taken on the filed hash's word).

Ports that review's own "Tested correction (synthetic JS decision, not
applied)" `classify(c)` function line-for-line into Python, so the same
contract is exercised on both sides. The JS original:

    function classify(c) {
      if (c.verified !== true) return "VERIFY_REFUSED";
      if (c.status === 409 || c.status === 412) return "REPLAY";
      if (c.status !== 201 || c.readback !== true || c.identityMatch !== true) return "CLAIM_UNCONFIRMED";
      return "ADMITTED";
    }

This closes C2 from the review (the prior patch draft computed
`claimedJustNow` but never required it -- any non-409/412 status,
including 403/429/500/503 or a missing status, fell through to
`alreadyClaimed = false`, i.e. silently treated as "not seen" and
admitted). Here, every branch other than the two explicit REPLAY codes and
the one explicit fully-confirmed success is CLAIM_UNCONFIRMED -- fail
closed, not fail open.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

ADMITTED = "ADMITTED"
VERIFY_REFUSED = "VERIFY_REFUSED"
REPLAY = "REPLAY"
CLAIM_UNCONFIRMED = "CLAIM_UNCONFIRMED"


@dataclass(frozen=True)
class ClaimOutcome:
    verified: bool
    status: Optional[int]
    readback: bool = False
    identity_match: bool = False


def classify(c: ClaimOutcome) -> str:
    if c.verified is not True:
        return VERIFY_REFUSED
    if c.status == 409 or c.status == 412:
        return REPLAY
    if c.status != 201 or c.readback is not True or c.identity_match is not True:
        return CLAIM_UNCONFIRMED
    return ADMITTED
