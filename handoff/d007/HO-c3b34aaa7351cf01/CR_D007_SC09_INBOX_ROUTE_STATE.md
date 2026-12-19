# D007 change request candidate: SC-09 INBOX route-state sensor (C4 first), Worker gate classification (C1), pickup and trigger (C2, C5)
Status: CANDIDATE. Non-authorising. Nothing applied. Author: claude_code (Step 1 of Phil's V20 recursive mandate, 2026-12-19).
Evidence of the failure mechanism: WM 05_AI_RETURNS_HASHED/20261219_RET_GEN_claude-code-sc09-carrier-worker-failure-mechanism_v0.1.md sha256 30a28075b3f6ad1e5550f6993c86a3b63b248e66dc65cd5bcd619496e5428c6f (note: its C4 wording is superseded here, see 'Correction').
Ask of D007: release C4 under N8N change control and register R1 (C1+C2) via the v5.9 packet. Ask of D009: independent challenge (handoff handoff/d009, same date). Steward authority for C5: reported granted in principle (see C5); D007 release still required.

## C4 (FIRST): additive, read-only INBOX route-state branch on n8n RKm9SGtRU0elNB2B
Purpose: make delivery and return state observable every cycle, so a "success" run reports whether Work Objects can move. Today the 5-minute runs only re-project STATE_v149.
Prestate (exact): workflow RKm9SGtRU0elNB2B, active, 48 nodes, versionId 0a9a1741-033f-41c1-bca5-c8135ec5bc30, getWorkflow export sha256 3756e82204bb1b80a601350eb97339d7f75e8710a4a4a8a8d291998318293cae (231501 B, read 2026-12-19 ~04:00Z). "Verify Live Navigator Cycle" is the terminal node (no outgoing connection).
Change: append 6 nodes and 1+5 connections from n8n/ADDITIVE_PATCH.json (9123 B, sha256 2493e56c46276a1a21c1680ae5feecd3a1d6f4d9541012168d4308162f1b8453): Verify Live Navigator Cycle -> List Open INBOX Packets (SharePoint REST GET, newest 25 files) -> Select Recent INBOX Packets (PKT-*.json within 72 h, max 10) -> Read INBOX Packet (GET) -> Parse INBOX Packet And Return Path (fail closed) -> Check Expected Return Exact Path (GET one exact path per packet, never a RETURNS listing) -> Classify INBOX Route State (spreads the existing Verify output and adds inbox_route_state).
Properties, each verified offline by build_patch.py: all 48 existing nodes byte-identical (0 changed); no existing connection changed; new nodes are GET only (0 write methods); reuses the existing read-only credential W18_SP_WorkingMemory_Audit_Read (id lt9ruoIiqiwvA2Hf), no new credential; new nodes onError=continueRegularOutput and sit after every existing write, so a failure there cannot block the cycle. Load: at most 1 list + 10 reads + 10 exact-path checks per 5-minute cycle.
Not delivered by C4 (stated plainly): it does not dispatch, consume or accept anything and grants no authority. It is the sensor; consumption is the Worker's (R1) and delivery is the relay (C2).
Tests (offline): classifier 5/5 on the real five packets; JS/Python parity; the three Code-node sources as stored in the patched workflow run against a $-shim (6 packets incl. one unparsable: 0 worker_actionable, 5 route_waiting, 1 unaddressed, flips to 1 return_present_unconsumed when a return lands); mutants 7/7 killed. Not tested: inside n8n (no native run in this lane).
Rollback: update_workflow with the prestate export (sha above) or deactivate-free alternative: delete the 6 new nodes and the Verify connection; versionId 0a9a1741 is the restore point. Readback: get_workflow shows 54 nodes and the 48 original node hashes unchanged; next scheduled execution shows inbox_route_state with open_packets >= 5, worker_actionable 0, route_waiting 5 (today's five); Odoo write calls per execution unchanged.
Not changed on purpose: the single-path return allowlist in Normalize Cycle Request / Validate Matched Subordinate Return. That validator embeds portal-specific content checks and is a protected admission path (CHG-2027-062); generalising it would widen protected admission. Consumption of owner returns stays with the Worker by exact path + sha256 (R1). Decision for D007: keep the pin (recommended).

## C1: Worker gate classification (read-only)
Add to QUEUE_GATE.json work_waiting: counts and per-packet class WORKER_ACTIONABLE / ROUTE_WAITING / ROUTE_WAITING_UNMARKED / UNADDRESSED plus needed leg (reference implementation sc09-restore/gate_route_classifier.py sha256 c7656a9d4f5fcd73b27866d382f8922d1396906ab592d13d87597739108962ea, same logic as the n8n core). Vehicle: v5.9 registration packet (one added clause with R1).
## C2: delivery and return legs
Reuse the handoff relay (R1 pickup clause: exact-path read of each open handoff's expected_return with the manifest sha binding; R2 lane-reader extension). No second watcher.
## C3: owners mark packets
Add "EXECUTOR: <lane>" to the four unmarked goals of PKT-20261219-AVALIRA/POWERWELLS/D007/D002 (author: ChatGPT Hub/Navigator). Until then C4 reports them ROUTE_WAITING_UNMARKED.
## C5: STEWARD AUTHORITY DECISION (single item)
Recorded Steward authority (reported, not independently verified by this lane): the coordinator reports that Phil tapped "Yes, on verified returns" on decision card cmsg_011aTYbWFsK9qXNtqGipB49YBpRnp4okRb32iwMP8WmHPQ at about 2026-12-19 04:04Z. The card (04:03:55Z, recommended option 0) is visible to me, but the tap result is not in anything I can read, so D007 should confirm it from the card record before relying on it.
Scope as authorised in principle: a gate run may promote itself to a FULL run for one packet only when (a) a return exists at the packet's exact expected_return path (never a RETURNS listing), (b) its sha256 matches the named value, and (c) it carries the packet: binding header. Otherwise the schedule (18:23 or "Run queue.") is unchanged. This is a Worker prompt change: D007 release is still required, independent D009 assurance applies, and nothing is active until released.

## Target and measurement
Two consecutive observed productive cycles (admission, execution, return consumption, next-action activation) remain 0 of 2. First measurable: inbox_route_state visible in n8n executions within 5 minutes of release; first landed return detected by exact path.
## Boundaries
No Odoo/N8N/canon write by this lane; no external contact; D007 releases, D009 independently assures; Worker is the only state writer.

## Correction
The earlier return proposed generalising the n8n return allowlist. This CR withdraws that: the pin is retained and the sensor is read-only.
