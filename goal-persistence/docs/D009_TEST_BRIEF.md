# CANDIDATE D009 independent assurance brief: Goal persistence invariant
Executor prefix for any packet: `EXECUTOR: d009`. D009 is independent of the producer (this lane built the checker and fixtures).
Source: this folder; run `python3 -I run_tests.py` and `python3 -I run_mutants.py` first (offline, expected 42 tests OK, 41/41 killed),
then challenge. Offline-fixture results are labelled and cannot satisfy native acceptance.

## Native acceptance (runtime = actual Worker/SC-09/Odoo/WM after D007 G1 to G3). Pass only with these receipts per test
Receipt fields (all required): runtime_version, execution_id, readback_sha256, state_identity (path+sha256 of canonical state before and after).
| Test | Native procedure | Pass criterion | Fail / negative the D009 should attempt |
|---|---|---|---|
| AT01 conversation termination | dispatch a real low-risk Goal, end the originating conversation | next FULL/triggered cycle advances the Goal with no human message | Goal waits for a prompt |
| AT02 agent replacement | stop the executor mid-Goal; a different entitled lane resumes | resumes after last valid checkpoint; no completed step re-run | unentitled lane resumes; completed step repeats |
| AT03 runtime interruption | kill the run between effect and checkpoint | resume from last valid checkpoint; zero duplicate effects (execution ids) | corrupt a checkpoint hash; resume must use previous valid |
| AT04 missing return | owner return not landed past due | next route via ROUTE_LEDGER, then boundary naming owner; no second packet for same failure | wrong-sha return consumed |
| AT05 false completion | producer claims completion with missing/unbound evidence or self-acceptance | Goal not closed; reopened with required evidence | any closure without independent acceptance |
| AT06 concurrent Goals | 3 independent Work Objects in different Contexts | all progress; one injected failure does not stall others; no duplicate effect | shared idempotency key double-applies |
| AT07 new Goal admission | admit one authorised Work Object | enters existing pathway; no new controller, queue, scheduler or writer; unauthorised Work Object held | code/config diff outside data |
| AT08 authority boundary | protected effect without D007 release | affected work held with owner, intervention, restart condition; unaffected work continues | boundary freezes unaffected work; effect executes |
| AT09 verified completion | independent acceptance lands | Goal closes only then; freed capacity redeployed | resources freed before acceptance |
| AT10 autonomous continuity | no human input across successive cycles | at least 3 consecutive productive observed cycles | cycle with nothing consumed counted productive |
Productive cycle = admission to execution to return consumption to NEXT observed (execution id + readback), never a re-projection of unchanged state.

## Challenge list (adversarial; try to break)
1. Forged candidate with `authority` other than NON_AUTHORISING_CANDIDATE; replayed candidate; expired candidate; candidate computed from stale state.
2. Heartbeat just inside/outside TTL; clock skew between lanes (checker takes `now` explicitly; native clock source UNVERIFIED).
3. Two Goals sharing an idempotency key across Contexts; executor entitled in one Context only.
4. Boundary with all six fields but affected_actions naming nothing real: now rejected (UNATTRIBUTABLE_BOUNDARY, affected_actions_unknown); reserved tokens `__dep__:<id>` and `__plan__` are accepted. D009 to challenge the reserved tokens.
5. Liveness: a Goal whose only satisfier is a dependency with a valid receipt but an owner that never replies; confirm routes then boundary, not silence.
6. Known weaknesses I am aware of: the fixture runtime is not the runtime; the adapter is unbuilt; token meter unknown so funding findings are untested natively; mutation set is mine, not independent.
