# Goal persistence invariant (candidate; offline-tested; non-authorising; nothing installed or released)

Requirement (Phil, 2026-12-19): every active incomplete Goal has an executing action, a scheduled eligible action, a
verified external dependency, or an attributable authority boundary; where it does not, governed recovery starts
through the existing cycle. Not carried by instructions or conversation memory.

## What this adds (and nothing else)
- `goal_persistence/checker.py`: a pure function `check(state, now)` over canonical state. It classifies each Goal as
  EXECUTING, SCHEDULED, EXTERNAL_DEPENDENCY, AUTHORITY_BOUNDARY, or VIOLATION (plus COMPLETE_VERIFIED, CLOSED_VERIFIED,
  NOT_ACTIVE), lists findings, and emits recovery items. Each item names an EXISTING pathway (`checker.PATHWAYS`):
  resume from checkpoint, exact-path return consumption (Worker STEP 1h), route-ledger next route, declare boundary,
  reopen and require evidence, close and redeploy, schedule eligible action, reconsider Goal, D007 release request.
- `goal_persistence/handoff.py`: how the output reaches the Worker. Create-only, content-addressed candidate file;
  the Worker reads that exact path, recomputes sha256, checks expiry and that its own held state hashes to
  `input_state_sha256`, then MAY use the recovery items under its own existing authority. The candidate states
  `NON_AUTHORISING_CANDIDATE` and `writes: none`; the checker never writes Capsule, TRACE or queue state.
- `goal_persistence/gate.py`: the operational gate. Offline-fixture results can never open it.
- `goal_persistence/sim.py` + `fixtures.py`: OFFLINE FIXTURE runtime that stands in for the Worker/lanes so the ten tests
  run offline. It is not the runtime and its evidence is labelled `offline-fixture`.
- No new controller, queue, scheduler or state writer. Admission of a new Goal is data only (AT07 proves the code is unchanged).

## Invariant rules worth knowing
- A stalled lease (heartbeat older than policy) does NOT satisfy EXECUTING; it is a violation routed to resume from the last
  valid checkpoint. Effects are idempotent by key, so a crash between effect and checkpoint never doubles an effect.
- A dependency satisfies the invariant only with owner, expected path and a dispatch receipt (path+sha256) and not past due.
  Past due: next route via the route ledger (never a new packet for the same failure); routes exhausted: attributable boundary.
- A producer completion claim never closes a Goal. Closure needs every required evidence kind bound by path+sha256 and an
  acceptor independent of every producer, with acceptance evidence bound by path+sha256. Otherwise FALSE_COMPLETION and reopen.
- A boundary satisfies the invariant only with all six attribution fields and named affected work; it holds that work only.
  Idle eligible unaffected work next to a boundary is itself a violation.
- Protected effects (release_required, funding) are routed to D007/owner; the fixture never self-grants.
- Idempotency: recovery key = hash(goal, code, subject, state fingerprint); keys in `recovery_ledger` are suppressed.

## Test status (honest)
| Layer | Result |
|---|---|
| Unit + acceptance suites (`run_tests.py`) | 43 tests, root and uid 65534 |
| Ten acceptance tests, offline-fixture (`run_acceptance.py`) | 10/10 |
| Mutation check (`run_mutants.py`, on copies) | 42/42 killed |
| Ten acceptance tests, native-observed | NOT RUN (0/10) |
| D007 release / independent D009 assurance | NOT OBTAINED |
| Operational | NO |

## Not built / open (do not read as done)
1. State adapter from live canonical sources (Odoo x_ss_work_object_register / x_ss_dispatch_task, packets, ROUTE_LEDGER,
   QUEUE_GATE.json, capsule) into `goal_persistence_state/v1`. Odoo is not in this lane; field mapping in
   `WORKER_CANDIDATE_CONTRACT.md` is PROPOSED and unverified against live rows.
2. Worker pickup clause and trigger (needs D007 CR: `D007_CHANGE_REQUEST.md`).
3. Native runs and D009 retest (`D009_TEST_BRIEF.md`).
Run: `python3 -I run_tests.py`, `python3 -I run_acceptance.py out.json <now>`, `python3 -I run_mutants.py`. Rollback: delete `goal-persistence/` (additive).
