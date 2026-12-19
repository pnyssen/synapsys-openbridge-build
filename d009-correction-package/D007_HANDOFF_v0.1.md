# D007 hand-off: SUPPLEMENT04 correction package (v0.1)
Offline candidate. Nothing installed, nothing released, no PPV movement. D007 retains release; D009 retains independent assurance.
## Source identity
- Repo pnyssen/synapsys-openbridge-build, branch claude/project-thread-u0cmkp, folder d009-antifragile/
- Retest commit (full) 1c3d5c8bd9fa919b22cd53906c2d412be19103bb, tree b41db69203e3833ab6daaecfa43c4088726a842b; MANIFEST sha256 63a539abf52a19967ebca4fcd903b87f82cc0925b3929abeda853a458069a9e5 (90 files with full hashes)
- Baseline 633f43b5912080ec3807ee09c2bd97f235784b71; consolidated delta 3a425556ea8ef01ff7749c174b3936e234797b06
## Installation requirements (none performed)
1. Nothing to install on Odoo or n8n. The code is plain Python 3 (stdlib) and runs wherever the Worker or a D009 seat runs it. No new carrier.
2. Worker integration: consume the engagement outbox JSONL (requests only) and apply ledger_delta; the Worker stays the only state writer.
3. Credential custody (D007): D009_ENGAGEMENT_KEY (token issuer) and the receipt-seal key; name the carrier command.
4. Trusted state to populate (owners): executor identity in the CTX-SS members; token meter reading; Odoo state_revision reconciled with pointer 56; UIQ at the live capsule with a mapping from UIQ ranks to Work Object codes; registered Work Objects beyond the single record; at least one packet beginning "EXECUTOR: d009".
5. Change requests D007 may register (candidates only): (a) Worker native reader adopts return_consumer.completion_gate (T22); (b) make activation_package strict about navigator_binding is a B1 item, not this one.
## Remaining native acceptance conditions
Held T12, T13, T16, T17, T20, T23, T24 and failed-but-owner-bound T02, T15 (provider settlement). Runbook: handoff/HELD_CONDITIONS_RUNBOOK_v0.1.md (inside d009-antifragile). Operational admission cannot succeed on today's real state (HELD_SPEND_UNKNOWN for the steward, REJECT_ACTOR_NOT_ENTITLED for a D009 executor).
## Rollback
git: revert to ac24786 (pre-candidate tree 721944d3c744ec21a02b5fc6c2d7692972250b18, rehearsal ROLLBACK_OK on 3a42555); the successor adds files and edits three modules only.
