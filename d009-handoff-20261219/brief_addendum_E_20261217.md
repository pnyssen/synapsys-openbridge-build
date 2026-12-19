---
title: D009 standalone acceptance brief addendum - three-file attach list
work_object_id: WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001
owner_lane: claude_code (builder, not assurer)
created_utc: 2026-12-17T11:42Z
authority_state: CANDIDATE, non-authorising. Nothing sent to D009 by this lane; Phil attaches.
---
Addendum to D009_ACCEPTANCE_BRIEF.md (inside d009_standalone_acceptance_20261217.tgz). The brief named two files. D009 should receive three.

| # | File | Bytes | sha256 |
|---|------|-------|--------|
| 1 | d009_standalone_acceptance_20261217.tgz (brief, rc03 bundle) | 36,355 | fec172cf385b9bf15c4ba84ec6415323b3985b096e6eae41a6c7f86f501f9e96 |
| 2 | d009_package_20261216_v2.tgz (earlier engine, harness, Evolve code, run_all.sh) | 1,295,660 | 46629d98f10e20da2a4913ff884f1cab5e3f86045e28948a6df2cd22c524687d |
| 3 | synapsys_v20_cumulative_20261217.zip (the standalone build as it would be installed: synapsys 2.11.7 + mesh 0.7.0) | 1,774,040 | ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411 |

File 3 identity (from prior filings, not re-derived here): baseline 2.11.0 c218fe5f + delta 68e684c0 gives tree 9256d1bb; odoo commit 1de17cf; 648 offline tests passed by the builder lane; Odoo not installed in that lane; not installed on V20.
Request to D009: assess file 3 as the install candidate; use files 1 and 2 for the candidate rulings, detectors and harness. Return as RETURN_D009_STANDALONE_V20_FFE_ACCEPTANCE_20261217_v1.md in MESH_QUEUE/RETURNS with PASS, FAIL or HOLD per acceptance condition (nine conditions in the tracker 459718a5...12ad27).
Not claimed: builder test counts are not independent; nothing is installed or accepted.
Decision tag: BOUNDARY_OWNER_ACTION. Owner: Phil attaches three files to the D009 seat.
