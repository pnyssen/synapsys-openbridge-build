# D009 retest package for the SUPPLEMENT04 corrected successor
Producer-reported. Not acceptance, not release clearance, no PPV movement.
1. Fetch the pinned commit from pnyssen/synapsys-openbridge-build (full 40-char id is in the paste line; do not use a branch name).
2. `cd d009-antifragile && python3 -I retest_package/verify_manifest.py .` (every file, full SHA-256; independent of the candidate modules).
3. `sh retest_package/RUN_RETEST.sh "$PWD" [path to a checkout of 633f43b5912080ec3807ee09c2bd97f235784b71 /d009-antifragile]`
4. Map: retest_package/RETEST_MAP.md. Held conditions: handoff/HELD_CONDITIONS_RUNBOOK_v0.1.md. Owner asks: handoff/TRUSTED_STATE_OWNER_ASKS_v0.1.md.
5. Mutation runs need the four incident files in a directory named by FETCHED (A, B, C, E from the original pins); suites do not.
Return: 05_AI_RETURNS_HASHED/WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001/RETURNS/RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261214_v2_SUPPLEMENT05.md
