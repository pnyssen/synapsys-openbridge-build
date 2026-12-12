"""Adapter wiring AtomicClaimLedger into invocation-canary's own
`seenIds` interface -- CONTROL: SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3
item 3 ("Integrate the atomic conflict-fail claim with the existing
replay... mechanisms").

The live `invocation-canary` (n8n workflow J8zWzWLV5d3kp0MD, node "Verify
Invocation", re-confirmed unchanged this turn: versionCounter 7, inactive)
defines its replay check as a tiny two-method shape:

    const seenIds = {
      has: (k) => Object.prototype.hasOwnProperty.call(sd.seen, 'id:' + k),
      add: (k) => { sd.seen['id:' + k] = Math.floor(Date.now() / 1000); }
    };

...backed by `$getWorkflowStaticData('global')` -- in-process, not durable
across redeploys. `verify()` calls `ctx.seenIds.has(r.invocation_id)` then
`ctx.seenIds.add(r.invocation_id)`, in that order, with nothing atomic
between the two calls -- which is itself a second, narrower race the live
code's own comment (`sd.seen` is "not atomic") already flags.

`CanarySeenIds` below is a Python object with the exact same two-method
shape, so the mapping from "replace this JS object" to "replace this
Python object" is 1:1 and auditable line-for-line against the real node's
code -- not a redesign. It closes both gaps at once: durability (backed by
AtomicClaimLedger, whose production backend is SharePoint `sp_create`, not
in-process memory) and the has-then-add race (collapsed into one atomic
`claim()` call, so there is no window between "checked" and "marked seen"
for a second caller to land in).
"""

from __future__ import annotations

from .claim_ledger import AtomicClaimLedger, ClaimConflict


class CanarySeenIds:
    """Drop-in replacement for invocation-canary's `seenIds` object.
    `has(k)` is answered without a separate read: it attempts the same
    atomic claim `add` would make, and reports whether that claim would
    conflict -- collapsing has-then-add into one atomic operation. This
    means `add()` here is a no-op once `has()` has run for the same key in
    the same check; call `add()` directly (skip `has()`) if the caller
    doesn't need the separate boolean, which mirrors how the ledger's own
    `claim()` is normally used elsewhere in this package."""

    def __init__(self, ledger: AtomicClaimLedger, holder: str, ttl_seconds: float = 3600.0):
        self._ledger = ledger
        self._holder = holder
        self._ttl_seconds = ttl_seconds
        self._claimed_this_call: set[str] = set()

    def has(self, invocation_id: str) -> bool:
        try:
            self._ledger.claim(invocation_id, self._holder, self._ttl_seconds)
        except ClaimConflict:
            return True  # already claimed by someone (possibly a prior call) -- treat as seen
        self._claimed_this_call.add(invocation_id)
        return False

    def add(self, invocation_id: str) -> None:
        if invocation_id in self._claimed_this_call:
            return  # has() already made the atomic claim; nothing further to do
        try:
            self._ledger.claim(invocation_id, self._holder, self._ttl_seconds)
        except ClaimConflict:
            pass  # add() is best-effort idempotent marking, matching the live sd.seen.add semantics
