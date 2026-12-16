# Return-consumption fixture (CANDIDATE, offline, non-authorising)

Shows a placed D009 return reaching a populated return reference on an `x_ss_dispatch_task` record
(`x_return_ref`, `x_dispatch_status`, `x_returned_at`; `x_task_id` read-only link check), exactly once, with
negative cases failing safe. Reuses the filed STEP 1h harness unmodified (`vendor/`, sha256 85a78282...2ec8, 16631 B,
pinned by test_01). Only the dispatch-record write decision is new (`dispatch_projection.py`).

Run: `python3 -I test_return_to_dispatch_record.py` (19 tests) and `python3 -I vendor/step1h_reference_checker_and_acceptance_tests.py [--mutate]` (16 tests, 10/10 mutants).
No Odoo, n8n, SharePoint or network access. Consumed is not accepted: records move to `review`, never `complete`.

## Recovery correction (2026-12-16, CANDIDATE, offline)
Defect: STEP 1h marks a return consumed before the dispatch record is written, so a failed, dropped or lost write was never retried.
`project()` now commits consumption only when the record is observed (readback) to hold the return reference (`LINKED`, `ALREADY_LINKED_NOOP`);
any other outcome un-consumes the key so the next cycle retries. Table exceptions are contained; dispatch-side `needs_you` is raised once per key;
CAS and the conflicting-return check still prevent overwrite. Vendored harness unchanged.
Run: `python3 -I test_return_to_dispatch_record.py` (19), `python3 -I test_recovery_regression.py` (12), `python3 -I mutate_recovery.py` (10/10 mutants).
Not covered: Phil's filed 23-test corrected candidate and 10 persistent-DB tests (not located in Working Memory listing); no persistent store, no native Worker.

## Durable recovery (2026-12-16)
Persistent SQLite stand-ins (`durable_store.py`, real processes via `durable_worker.py`) and tests: `test_durable_recovery.py` (12, process kills at 4 points, 8-way concurrency),
`test_original_failure_repro.py` (2, original b17df899 projection kept as `original_b17df899_dispatch_projection.py`), `test_chain_trigger.py` (6, next-link eligibility from record state, no controller).
`mutate_recovery.py` now runs 14 mutants over the three test files. Release candidate and native contract findings: `D007_RELEASE_CANDIDATE.md`. Source identity: `SHA256SUMS`.

## Carrier wiring (2026-12-16)
`carrier/`: vendored SC-09 ledger, policy and store modules (verbatim from workflow 5xooCiCB40ZtWEOM, hashes verified against the workflow's embedded hashes), `carrier_wiring.cjs` (commitReturn -> dispatch link observed -> consumeReturn -> admitNext),
`test_carrier_wiring.cjs` (12, `node test_carrier_wiring.cjs`), `mutate_carrier.py` (4 mutants), `live_rows_20261216.json` (read-only snapshot of rows 264/265/276).
