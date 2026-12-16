# Change request candidate: Mesh Queue Worker v5.9 detector set
Status: CANDIDATE, NOT SUBMITTED, non-authorising. Worker is the only state writer; D007 releases; D009 assures. This lane writes nothing live.

## Change
Add read-only detection to the Worker's CHECK pass using `worker_v59_detectors.py` (pure functions, no I/O). Detections are written by the Worker to its existing gate/return record as findings; they never accept, release or advance state.
Detectors: NO_CLOSING_VERDICT / NOT_REVIEWED / VERDICT_MISMATCH / FALSE_ACCEPT (T2T3 class); LINK_GAP (routed, no x_return_ref, age >= 3 days, or unaged); CONSUME_BEFORE_LINK / CONSUME_LINK_AFTER / CONSUME_LINK_UNTIMED / CONSUME_NO_DISPATCH; WATCH_OVERFLOW (cap 8); POINTER_STALE / POINTER_REV_MISSING / CAPSULE_STATE_MISMATCH / STATE_HASH_MISMATCH / APPROVED_NOT_CONSUMED.

## Defects it detects (observed 2026-12-16/17)
- v5.8 run 21:23Z: T2T3 had no closing verdict; return_watch 3+11 over cap 8; 16 dispatch rows 262-277 routed with no x_return_ref (last link 2026-11-30).
- Control pointer at rev 51 while state and capsule are rev 56; rev 56 approval recorded in Odoo, no STATE_v57.

## Required Worker inputs (no new access)
QUEUE_GATE.json, return texts, dispatch rows incl. x_return_ref and an observed-at time for it, CURRENT_STATE.json, capsule, pointer text. `return_ref_observed_at` is NEW: without it consume order is reported CONSUME_LINK_UNTIMED, never clean.

## Tests and evidence (offline)
13 unit tests including the two real filed returns (T2T3, T1T4); 12/12 mutants killed (mutants.py). Not run against the live Worker or live rows.

## Install and rollback
Install: D007 places the module beside the v5.8 prompt and adds one CHECK call; a prompt fingerprint change is required (worker_freshness_check --expect-fp).
Rollback: restore the v5.8 prompt and remove the call; detectors hold no state, so nothing else reverts. Verify by gate readback showing the v5.8 prompt id and fp.
Acceptance: first live run reports the three known defects above (and no false clean) and writes no state outside the gate.

## Not claimed
Not installed, not live, not accepted. The kernel's named `pointer_state_check` was not located in any repo or WM listing searched; this module implements one under that name and does not claim to be the original.
