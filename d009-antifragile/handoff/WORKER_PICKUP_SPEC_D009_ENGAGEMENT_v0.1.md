# Worker pickup spec: D009 engagement outbox and route weights (CANDIDATE, non-authorising)
Binds to MESH_QUEUE_CONTRACT_v2 packet shape (id, from, verb, goal, context, oba_test, sources[{path,sha256}], scope.release_class, expected_return, priority NOW|WATCH, created). Contract file bytes not hash-pinned here: the Worker pins it before use.
The Worker is the only state writer. This lane writes nothing to INBOX, CLAIMED, RETURNS, HEALTH, capsule or TRACE.

## Inputs the Worker may read (all produced by mesh_events.scan_contract / Transport)
1. outbox.jsonl lines: {packet, trigger, decision, ts} or {packet, decision:"REPORT_MALFORMED_TO_WORKER", defects}.
2. Transport.ledger_delta(): {"proposal_only":true,"weights":{route:w}}.
3. learning.jsonl (failure records) and, when present, a register delta file.

## Worker steps (proposed, one cycle)
A. Pin outbox by path + sha256 + bytes before reading; ignore on mismatch.
B. For each decision ADMITTED: queue ONE D009 engagement packet for that (packet id, trigger) with goal prefix "EXECUTOR: d009", sources = the original packet's sources, scope.release_class RC-00 (read-only assurance), priority from the source packet. Idempotency key = sha256([trigger, context, sorted source sha256s]) (same as engagement.Admission); an existing key means no new packet (route-ledger rule: a second packet for the same failure is a defect).
C. REPORT_MALFORMED_TO_WORKER: file the contract's HOLD return with the listed defects; execute nothing.
D. Per-run cap 5 packets (contract rule 9); DEFERRED_RUN_CAP entries carry to the next run. Breaker OPEN: process nothing but sense packets.
E. Route weights: fold ledger_delta into ROUTE_LEDGER_v1 only by the existing rule (success +0.15, failure x0.5, envelope failure no change); the weights in the delta are advisory.
F. Failure records: append a learning delta to the Evolve learning register (existing path), never a new register; owner assignment stays PROPOSED until the Steward confirms.

## Not authorised by this spec
Any install, trigger/schedule edit, Odoo or n8n write, credential, release class change. D007 releases; D009 independently assures; Steward words required for each.
## Tests that define conformance: tests/test_contract_binding.py (9), tests/test_wiring.py (11), tests/test_incident_regression.py (8). Offline, stdlib only.
## Rollback: remove the Worker step; delete d009-antifragile via git revert (rehearsed).
