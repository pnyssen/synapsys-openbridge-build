# HANDOVER — Navigator cloud execution candidate (for the SynapSys Claude lane)
Written 2026-12-12 by Claude (Nyssen/Form). Read README.md for design; this file is the state and the traps.

## Where everything is
- Code: repo pnyssen/synapsys-openbridge-build, branch `claude/project-thread-xhj7ar`, draft PR #78, folder `candidate-skills/synapsys-navigator-cloud-execution`. Pin by commit; file hashes are in the Working Memory manifest `05_AI_RETURNS_HASHED/WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001/RETURNS/RETURN_CLAUDE_NYSSEN_NAVIGATOR_CLOUD_EXECUTION_FILE_MANIFEST_20261212_v2.md` (SHA-256 299b6e985783181e8523ff485ff130956661e5e7013dc1e24d08d3b186ab9e23).
- Return: same RETURNS folder, `RETURN_CLAUDE_NYSSEN_NAVIGATOR_CLOUD_EXECUTION_DEVELOPMENT_DELTA_20261212_v1.md`, SHA-256 b94909965837db19583ccc040b6b5278bd46009d22eb0856dc19cd2d874d7454. Mission v3 SHA-256 207bd5c3625152c287c67c7f8288cae019e790a83a468cdd42d5e928c16fe779 (raw-byte verified).
- Run: `pip install -r requirements.txt && python3 run_acceptance.py` (48 tests, 9 mutants, fabric suite 93, load 1/3/10/50; needs python3.12+, node optional for interop).

## State (verified by running, not claimed)
Delivered offline. Realised: none. Real unattended independently accepted cycles: 0 of 2. No live adapter, canary, deployment or protected effect exists.

## Steward rulings recorded (tap cards, 2026-12-12)
1. Real cycles run on the **v5b real Work Object pilot** (D007 lineage; RETURN_D007_SC09_WORK_OBJECT_PACKAGE_V5B_OFFLINE_20261212_v1.md). Do not duplicate its runner, register or SharePoint ledger.
2. **D009 holds the acceptance signing key** (public key registered by D007, role D009_ACCEPTOR; steps in README).
3. **Bounded routine automated acceptance allowed** only against criteria hash-registered before the run. Cost caps, scope changes and protected effects stay with the Steward.
4. Phil: the SynapSys Claude lane carries the work on.

## Open items, in order
1. D007 drafts the pilot release (fresh epoch, real Work Object id, RETURNS folder, 2 jobs, caps per v5b return) and registers keys. Owner: D007; Phil signs. Not mine to do.
2. Bind v5b to the acceptance/release contract via `interop/verify_marker.cjs` (vectors prove Python and Node agree). Wiring needs D007 release.
3. D009 challenges: my selector weights (0.5/0.25/0.1/0.15, unvalidated), the Evolve bound, and v5b's builder-authored resolver bound.
4. Gaps not started: V20 2.11.0 Mesh integration; recovery of the original enhanced Hostinger MCP source (not in this repo); commercial/IP outcomes O4–O9 (needs a named qualified candidate; RAPID lead208 is unqualified); A05 artefact transfer and A06 backup/restore on a real isolated target; real VPS headroom.

## Traps
- SQLite ledger is a test double, not the ledger of record (shared SharePoint CAS and the sole-writer Worker are). Do not present it as such.
- Load numbers use a simulated 20 ms adapter and batch acceptance: mechanism only.
- The "real accepted" counter is deliberately 0 for offline fixtures; do not loosen it.
- V7 handoff pack SC09_V7_HANDOFF_PACK_20261212_r4.tgz was not built in this lane (told the D007 thread). Only v5c/v5d source archives exist in project files; not hashed or filed by me.
- gitleaks tripped once on a synthetic test string; `.gitleaksignore` holds the historical fingerprint. Never put secret-looking literals in tests.
- Do not merge PR #78 or edit workflows without a CR (CLAUDE.md change-control rule).

ONE NEXT: D007 drafts the v5b pilot release; then the SynapSys lane runs the two traversals through the engine's acceptance checks. BOUNDARY_OWNER_ACTION
