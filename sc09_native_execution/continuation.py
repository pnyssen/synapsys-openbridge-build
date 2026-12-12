"""Successor continuation gate.

Faithfully ports the decision logic read live from `SynapSys Delegated
Continuation Router v1` (n8n workflow Ne3ZdXjPJMZJS49s, node "Classify
Conditions and Route", active) -- not a new design. The real workflow:
accepts a D009 assurance verdict (PASS | PASS_WITH_CONDITIONS | HOLD) and a
list of conditions; an invalid verdict string or a HOLD verdict always
blocks continuation; any condition classified IN_SCOPE_BLOCKING blocks
continuation regardless of the overall verdict; PASS_WITH_CONDITIONS with
only non-blocking conditions continues and routes those conditions
separately. The router itself never grants authority
(`authority_created: false`, `d009_authorises: false` in the live output)
-- it only decides whether the already-accepted return may advance the
main path.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

_ALLOWED_VERDICTS = {"PASS", "PASS_WITH_CONDITIONS", "HOLD"}
_ALLOWED_CLASSIFICATIONS = {
    "IN_SCOPE_BLOCKING",
    "OUT_OF_SCOPE_ROUTABLE",
    "LATER_VALIDATION",
    "ADJACENT_IMPROVEMENT",
}


@dataclass(frozen=True)
class Condition:
    text: str
    classification: str = "IN_SCOPE_BLOCKING"


@dataclass(frozen=True)
class ContinuationDecision:
    status: str
    continue_main_path: bool
    blocking_conditions: tuple[Condition, ...]
    routed_conditions: tuple[Condition, ...]


def route_continuation(verdict: str, conditions: tuple[Condition, ...] = ()) -> ContinuationDecision:
    verdict = verdict.upper()
    if verdict not in _ALLOWED_VERDICTS:
        return ContinuationDecision("HOLD", False, (), ())

    classified = tuple(
        c if c.classification in _ALLOWED_CLASSIFICATIONS else Condition(c.text, "IN_SCOPE_BLOCKING")
        for c in conditions
    )
    blocking = tuple(c for c in classified if c.classification == "IN_SCOPE_BLOCKING")

    if verdict == "HOLD" or blocking:
        return ContinuationDecision("HOLD_AFFECTED_TRANSACTION", False, blocking, ())

    routed = tuple(c for c in classified if c.classification != "IN_SCOPE_BLOCKING")
    status = "ROUTE_CONDITIONS_AND_CONTINUE" if verdict == "PASS_WITH_CONDITIONS" else "CONTINUE"
    return ContinuationDecision(status, True, (), routed)
