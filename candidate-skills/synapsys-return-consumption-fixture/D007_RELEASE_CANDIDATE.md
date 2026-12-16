# D007 native Worker release candidate: durable return consumption (CANDIDATE, non-authorising, not released)

Successor source identity: see SHA256SUMS in this directory and the git commit named in the filed report (pnyssen/synapsys-openbridge-build, branch claude/project-thread-33ndnd). D009 must execute against exactly those bytes.

## 1. Native contract (read live 2026-12-16 via the read-only Odoo MCP, ir.model.fields on x_ss_dispatch_task)
| Concept | Authoritative native field | Evidence |
|---|---|---|
| dispatch_task_id | NOT a field. It is the Odoo record id (native `id`) carried in the packet | no such field on the model; packet delta (filed return) defines it as an integer record id |
| task_id | equals `x_task_id` (char, id 19346) | live field, char |
| return linkage | `x_return_ref` (char, id 30176, "Return Reference (path + sha256)") | live field, not readonly |
| returned time | `x_returned_at` (datetime, id 30174) | live field |
| status | `x_dispatch_status` (selection, id 19358) | live field |
| `x_evidence_reference` (char, id 19364, "Evidence Reference") | exists, is NOT the return linkage | transport-fabric dispatch_task_mapping.py maps return_linkage to it: STALE against the Steward ruling (x_return_ref, 2026-12-16). Not written by this candidate. Correction owner: the transport-fabric candidate owner, via a normal change |
Not verified: live rows 264/265/276 (a read returned a gateway error twice). V20 MCP has no x_ss_dispatch_task model (it lives in the V19 database); this is recorded, not assumed.

## 2. What changes natively (and what does not)
1. Packet builder (n8n D009 core): optional then required `dispatch_task_id` (integer) and `task_id` (string = x_task_id). CR reference required before any n8n change.
2. Worker prompt STEP 1h (v5.8 plus): the return is recorded as consumed ONLY after (a) one compare-and-swap write of x_return_ref, x_dispatch_status=review, x_returned_at, then (b) an independent re-read showing x_return_ref equal to "<path> sha256 <sha>". Any other outcome leaves it unconsumed. If the record already holds that exact reference, record consumption without writing (this is the crash-window convergence rule).
3. Odoo write must be a single compare-and-swap (transport-fabric pattern: UPDATE ... WHERE x_return_ref IS NULL AND status IN (routed, in_progress), check affected rows), never search-then-write.
No schema change: all fields exist. No new engine, queue or controller. Worker stays the only state writer.

## 3. Migration
Forward: none for data (fields exist, packets without the new fields stay valid and UNLINKED). Backfill, if wanted, is a separate Steward-ruled action. Prestate: Worker prompt v5.7 text and sha256; n8n D009 core export and sha256; snapshot of rows (x_return_ref, x_dispatch_status, x_returned_at, x_task_id) for the canary record only.
## 4. Rollback
Re-import the prestate n8n export; repoint the Worker loader to v5.7; restore the canary record's three fields from the snapshot. Rollback test: after rollback the canary record equals its snapshot byte for byte.
## 5. Recovery tests (offline, passing; evidence in the filed report)
Transaction failure, process kill at four points (mid-transaction, after dispatch commit, before and after consumption commit), restart, concurrent duplicate delivery (8 processes), concurrent different returns on one record (never overwritten, loser stays unconsumed), lost CAS, interrupted acknowledgement, 27 in-memory fault schedules, 14/14 mutants killed, original failure reproduced against b17df899.
## 6. Operational acceptance tests (to run natively under D007, canary on a non-V20 test dispatch record only)
A1 one placed return gives x_return_ref once, status review, no second write on second delivery. A2 kill the Worker run after the Odoo write: next run records consumption with no second write. A3 kill before the write: next run writes once. A4 two simultaneous runs: one write. A5 a conflicting second return never overwrites and raises NEEDS_YOU once. A6 closed record never reopened. A7 rollback restores the snapshot. A8 consumed is not accepted: no PPV, Benefit or Asset change.
## 7. Release requirements (D007) and assurance (D009)
RUN_LOCK, prestate, negative tests on the released surface, canary, rollback, readback, CR reference (N8N rule), and independent D009 executable assurance on the exact SHA256SUMS identity. Nothing here is released, installed or accepted. Native durability is UNOBSERVED until A1 to A8 run natively.
## 8. Known limits
SQLite stands in for the native stores; native Worker consumed-state storage is not SQLite and its real persistence layer is UNVERIFIED. needs_you dedupe is per process in the fixture and resets on restart (a repeat notice after restart is possible). The chain-eligibility function assumes the carrier supplies an ordered task list; the live SC-09 carrier mechanism was not read.

## 9. SC-09 carrier contract (read-only, 2026-12-16) and how consumption releases the next task
Read read-only: n8n workflow 5xooCiCB40ZtWEOM "SC09 Runner v5 reconciling create [CANDIDATE]" (inactive, 0 executions); its Code node "SC09 Step" embeds, hash-checked at load (EMBEDDED_HASH_MISMATCH), the modules sc09-ledger_v5.cjs (13795e54...1c06c), sc09-policy.cjs (e6c34979...d31a), sc09-store-logcas.cjs (5c99a945...ca1). Preflight dAr5VHJXqINhZpOn has one retained execution, 536533, success (manual, 12:48Z). No edit, trigger or activation was made.
The carrier already provides the pieces; no new controller is needed:
- One CAS ledger document per epoch (`<epoch>__LEDGER`), every transition one conditional write; budget in 1e7-nano units (1 cent), epoch cap `slotCount` (USD 5 = 500 units), per-job cap `jobCapNano` 25e7 (USD 0.25); store contract is get/put with create-only atomic file versions (UNVERIFIED on SharePoint).
- `commitReturn` (verified bytes, verifier injected and trusted), `consumeReturn(consumer id)` (same consumer id may resume after a crash; another gets CONSUMED_BY_OTHER), `admitNext` (one next-claim per predecessor; with singleFlight ON, which is the default, it refuses RETURN_NOT_CONSUMED; also budget, closed, blocked, single-flight and duplicate checks).
- Policy approves only Haiku and Sonnet (UNAPPROVED_MODEL otherwise); Steward selection 2026-12-16T12:18Z: Haiku then Sonnet first, Opus joins in cycle two. Opus has no approved price in the carrier policy: cycle two needs a policy change under D007 release (not made here).
Defect found by wiring (same class as the dispatch defect): the ledger's `consumed` marker is independent of the dispatch record, so consuming first would admit the successor (spend) while the dispatch record still shows no return (test w05 reproduces it).
Required order (fixed in carrier/carrier_wiring.cjs, 12 tests plus 4 mutants): commitReturn -> dispatch link observed (LINKED or ALREADY_LINKED_NOOP) -> consumeReturn with a deterministic consumer id -> admitNext. Every step is idempotent, so a replay after death at any point converges: no second dispatch write, one admission. Where this code lives natively (Worker prompt step versus the runner Code node) is NOT decided here: the Worker STEP 1h and the SC09 runner are separate surfaces and D007 must bind the single place that calls the order.
Live dispatch rows (read-only, 2026-12-16T14:57Z): 264 PKT-20261203-NAV-D007-SC09-MANAGED-AGENT-RELEASE2-001, 265 PKT-20261205-NAV-D007-KDA7-MCP-EXECUTOR-RECOVERY-001, 276 PKT-20261213-ARCH-D009-FOUNDATION-ASSURANCE-DELIVERY-001: all routed, x_return_ref and x_evidence_reference empty. The fixture's labels (T1T4, T2T3, TASK275-V20) and the 264/265/276 pairing are illustrative and do not match these live x_task_id values; no filed return in the fixture belongs to these three records.
