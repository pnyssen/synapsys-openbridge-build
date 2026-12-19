# wm_retrieval (CANDIDATE v0.1.0, 2026-12-19) - built and offline-tested, NOT installed, NOT accepted
Deterministic Working Memory retrieval: path resolution (root-relative first), bounded retries, byte+sha256 verification,
execution receipts, known-failure recovery, operational event log, nine measures (insufficient-evidence aware),
failure-closure rule, propagation record. stdlib only.
- Run tests: `python3 -I -W error -m unittest discover -s tests` ; mutants on copies: `python3 -I tests/mutation_check.py`
- Report: `python3 -I -m wm_retrieval report data/events_20261219.jsonl [--include-recorded]`
- AI sessions today: `python3 -I -m wm_retrieval verify <raw sp_read_bytes json> --bytes N --sha256 H`
- Resolver needs a transport object (read_bytes/list). No MCP-from-Python transport exists in this environment; a Graph or Worker transport is the install gap.
- Event grades: OBSERVED (tool output seen), RECORDED (filed record), RELAYED (claim). Measures and closure use OBSERVED only by default.
- EXECUTION GATE (v0.3, CANDIDATE): `wm_retrieval/execution_gate.py` rejects a return that claims NOT_RETRIEVED / UNAVAILABLE / HOLD / NOT_FILED / BOUNDARY without an attempt ledger. Run: `python3 -I -m unittest tests.test_execution_gate`; mutants: `python3 -I tests/mutation_gate.py`; check a file: `python3 -I wm_retrieval/execution_gate.py FILE` (exit 2 = rejected). Clause: `data/EXECUTION_GATE_CLAUSE_v1.txt`; patch candidate: `data/EXECUTION_GATE_PATCH_CANDIDATE_20261219_v1.json`. Not installed, not accepted.
