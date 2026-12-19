# CANDIDATE change request for D007: Goal persistence invariant, minimum turn-on
Status: CANDIDATE, not submitted. Authority: Phil requirement 2026-12-19 04:01Z (persist Goals as an enforced property of
the existing Navigator, SC-09 carrier, Work Objects, Worker). This request grants nothing and changes nothing until D007 releases.
Work Object: WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001. Related (reused, not duplicated): sc09 failure mechanism return
20261219_RET_GEN_claude-code-sc09-carrier-worker-failure-mechanism_v0.1.md (C1 to C5), handoff relay R1/R2.

## Release items (each a protected effect; in this order, each independently releasable and reversible)
| # | Change | Target | x_test_evidence (offline today) | x_rollback_plan | Readback |
|---|---|---|---|---|---|
| G1 | Add the exact-path candidate pickup clause: read `GP_CANDIDATE_*.json` named in a handoff manifest, apply worker_intake rules, use items only within held authority | Worker prompt (v5.9 packet, one added clause; or v5.10) | `worker_intake` 9 reject/accept paths, 42 tests, 41/41 mutants killed | revert to prior prompt fingerprint (v5.8 1a615302 / v5.9 current) | Worker QUEUE_GATE.json records candidate sha256 consumed, count of items considered |
| G2 | Event-driven FULL run: trigger when a verified candidate or landed return exists, or worker_actionable > 0 | Scheduled trigger (Steward/D007 owned) | AT10 offline (successive cycles, no human input) | disable the added trigger; schedule returns to 18:23 + "Run queue." | 2 consecutive observed FULL runs each admission to execution to return consumption to NEXT |
| G3 | Read-only state adapter: canonical sources to `goal_persistence_state/v1` (reads only: Odoo x_ss_*, WM packets, ROUTE_LEDGER, QUEUE_GATE) | n8n read workflow or entitled lane; READ ONLY | adapter NOT built; mapping proposed in WORKER_CANDIDATE_CONTRACT.md | delete workflow / disable | one candidate whose `input_state_sha256` equals sha256 of the adapter output re-derived by D009 |
| G4 | SC-09 return allowlist from Worker-written list + INBOX read branch (from sibling return C4) | n8n RKm9SGtRU0elNB2B update_workflow | not duplicated here | re-activate versionId 0a9a1741-033f-41c1-bca5-c8135ec5bc30 | get_workflow node hashes + one execution consuming an allowlisted return |
G1 and G2 are the minimum. G3 is required for a native run of any test. G4 is needed only for AT04/AT10 on the n8n carrier path.

## Boundaries preserved
Worker alone writes Capsule/TRACE/queue; D007 releases protected effects; D009 independent; Context rights and funding limits are
checker inputs, not grants. No Odoo or n8n write, no external collaborator communication, no credential or key introduced.
Token meter UNKNOWN: funding findings are "unknown stays unknown", not asserted.

## Not claimed
Nothing installed, no native execution, no D009 retest, no productive-cycle claim. Pointer 56 vs Odoo revision, UIQ C171 stale, probe
credential X-D007-Systems-Integration unchanged and out of scope.
