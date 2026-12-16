# Return-consumption fixture (CANDIDATE, offline, non-authorising)

Shows a placed D009 return reaching a populated return reference on an `x_ss_dispatch_task` record
(`x_return_ref`, `x_dispatch_status`, `x_returned_at`; `x_task_id` read-only link check), exactly once, with
negative cases failing safe. Reuses the filed STEP 1h harness unmodified (`vendor/`, sha256 85a78282...2ec8, 16631 B,
pinned by test_01). Only the dispatch-record write decision is new (`dispatch_projection.py`).

Run: `python3 -I test_return_to_dispatch_record.py` (19 tests) and `python3 -I vendor/step1h_reference_checker_and_acceptance_tests.py [--mutate]` (16 tests, 10/10 mutants).
No Odoo, n8n, SharePoint or network access. Consumed is not accepted: records move to `review`, never `complete`.
