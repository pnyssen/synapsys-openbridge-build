# wm_retrieval (CANDIDATE v0.1.0, 2026-12-19) - built and offline-tested, NOT installed, NOT accepted
Deterministic Working Memory retrieval: path resolution (root-relative first), bounded retries, byte+sha256 verification,
execution receipts, known-failure recovery, operational event log, nine measures (insufficient-evidence aware),
failure-closure rule, propagation record. stdlib only.
- Run tests: `python3 -I -W error -m unittest discover -s tests` ; mutants on copies: `python3 -I tests/mutation_check.py`
- Report: `python3 -I -m wm_retrieval report data/events_20261219.jsonl [--include-recorded]`
- AI sessions today: `python3 -I -m wm_retrieval verify <raw sp_read_bytes json> --bytes N --sha256 H`
- Resolver needs a transport object (read_bytes/list). No MCP-from-Python transport exists in this environment; a Graph or Worker transport is the install gap.
- Event grades: OBSERVED (tool output seen), RECORDED (filed record), RELAYED (claim). Measures and closure use OBSERVED only by default.
