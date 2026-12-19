# A03-A09 check of the INBOX route-state sensor and promotion gate (our own run, NOT independent evidence)
Conditions as stated by D009 (Steward-pasted 2026-12-19T09:24Z). Candidate, offline, non-authorising. Native 0.
| ID | Finding | Change | Executable check |
|---|---|---|---|
| A03 sensor authority | none: six added nodes are GET only, no outgoing edge leaves the added set, nothing outside them reads inbox_route_state | none | tests/test_a03_a09.py A03 x2; verify_patch_vs_export (0 originals changed, no write methods) |
| A04 classification | GAP: unknown executor was ROUTE_WAITING; a worker prefix with an owner target_lane was WORKER_ACTIONABLE; an executor/target_lane conflict was routed | new class AMBIGUOUS for all three, never routed or actionable; counted apart | A04 x6; parity.test.js; mutants 10/10 |
| A05 failure handling | GAP: an unparseable packet showed as UNADDRESSED, an invalid return path was read as a placeholder path and reported RETURN_PENDING, and a failed listing was indistinguishable from an empty inbox | new class UNREADABLE; invalid or unreadable return state is RETURN_UNVERIFIED, never pending; listing_state LISTED/UNRESOLVED and evidence_complete flag | nodes_sim.test.js (unreadable row, 503 listing); parity |
| A06 delivery vs consumption | none: sensor reports RETURN_PRESENT_UNCONSUMED only; consumption stays with the Worker rule | none | nodes_sim (200 flips one packet, still unconsumed) |
| A07 return verification | none: unverified returns never promote | none | test_promotion_gate 1-14; A07 x3 |
| A08 context isolation | no gap found in the gate: the binding names manifest path and sha, so identical return bytes cannot serve another packet; a return at another packet's path is ignored. Limit: the ledger key is packet id plus return sha, with no Context field; ids are unique per packet, so cross-Context reuse of one id is not modelled | none | A07A08 x3 |
| A09 recovery | none: write-ahead claim, idempotent effect, atomic receipt | none | tests 10-13; mutants 14/14 |
Residuals: (1) n8n runs no Classify node when the Select node emits zero items, so a silent sensor is not proof of an empty inbox; the run output simply lacks inbox_route_state. (2) A10 to A12 are outside this lane. (3) These checks model the rule; nothing proves the Worker runs it.
Superseded hashes: ADDITIVE_PATCH.json 2493e56c...b8453 and sc09_restore_src.tgz 941f1526...ca13 / 63df5e8c...009de are replaced by the files in this handoff.
