# D009 antifragile evidence transport (candidate, offline-tested, not released)
Files: evidence_transport.py (routes, fallback, verify, dedup, materialise, learning records), engagement.py (idempotent scoped budgeted admission), tests/test_incident_regression.py (permanent incident regression: real 4 pinned files via live GitHub, WM route injected 403).
Run: `python3 -I tests/test_incident_regression.py` (LIVE=0 FETCHED=<dir> for offline).
Rollback: `git revert <commit>`; directory is additive, no existing file touched.
Status: candidate/tested. Not installed in D009's seat; D007 releases protected effects. Learning records are JSONL in the existing return format, route to the Evolve learning register (no new register).
Antifragility claim is limited to measured attempts 2->1 on the second traversal in the fixture.
