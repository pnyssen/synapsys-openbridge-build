# synapsys-mesh-traversal-harness (CANDIDATE, offline)

One Goal moving through Mesh Signal -> Navigator -> Mesh Engine -> Services / Methods / Patterns -> Mesh Health, on the
shared V20 conformance engine. Not canon, not a release, not D009 assurance. No Odoo, n8n, Worker, SharePoint or host call.

## What it is not
No parallel registry, engine or proof kernel. `engine_pin/` is an unmodified, hash-pinned, read-only copy of five modules and the
registry from `pnyssen/synapsys-odoo` `synapsys_mesh/` at commit `ea637f2b87168dec19c40b2632f880e49d0d5c81` (branch
`claude/project-thread-4tyui7`, owned by the Form thread; never written from here). `PIN.json` holds the SHA-256 of each file;
`Engine()` raises `EngineDrift` on any byte difference. Point `MESH_ENGINE_DIR` at a live checkout to re-run against newer engine
source; drift is then reported, not silently accepted. Any engine change needed is specified back to the Form thread, not made here.

## Structural versus executable
- Structural hop: a registry REL (69) between Nouns (28), checked by the engine's own `edge_findings`; `executes` is always False.
- Executable movement: a Verb (27) at a Kinematic kind. Only the 12 K-12 Verbs can move; the other 15 are relation grammar and are HELD (VB2).
- Verdicts: PASS, HELD (INCOMPLETE only; persists, grants nothing), REFUSED (any FAIL).

## Run
    python3 -I -m pytest -q test_traversal.py     # 38 tests
    python3 -I mutation_check.py                  # 27 mutants (21 engine, 6 harness), each must be killed
    python3 -I traverse.py report.json            # full Goal traversal report

## Fixtures are simulated
Releases, D009 challenges and Steward verifies in fixtures are labelled SIMULATED and prove the machinery only. A protected package
with no release holds at `release`. Nothing here is Delivered natively or Realised (Outcomes/Benefits remain UNOBSERVED).

## Native dependencies not met here
D007 release and executor install; native load/readback of the 28 Nouns and 27 Verb envelopes (V20 module lacks this source);
D009 executed qualification; Worker qualification; D002/D004 rulings (SEM11, R-K3, VB2 verbs, observed-value field, Benefit and reuse rules).
