#!/usr/bin/env python3
"""Apply the v4.2 -> v4.3 edits to the as-loaded baseline. Fails if any old text is not found exactly once."""
import sys, pathlib, difflib, hashlib
here = pathlib.Path(__file__).resolve().parent
base = (here/"baseline/PROJECT_INSTRUCTIONS_v4.2_RC01_as_loaded.txt").read_text()
EDITS = [
 ("E1 title", "Shared Kernel v4.2 RC01", "Shared Kernel v4.3 RC01-CANDIDATE"),
 ("E2 boot", "BOOT. Resolve CURRENT.md -> FOUNDATION_INDEX, SYNAPSYS.md/manifest, current CIA/canon, Context/Goal Anchor, Work Object/state, NEEDS_YOU, capability index, Service/Method, rights, evidence and expected return. Verify dynamic paths, hashes and freshness; search after index miss, not assumed absence.",
  "BOOT. Resolve by materiality, not by a full preflight: read CURRENT.md and the pointers the task needs (FOUNDATION_INDEX, SYNAPSYS.md/manifest, CIA/canon, Goal Anchor, Work Object/state, NEEDS_YOU, capability index, Service/Method, rights, expected return). Reuse verified immutable sources by hash; refresh mutable state at decision time; deepen on risk, conflict, novelty or protected effect; never re-read the corpus per turn. Verify paths, hashes and freshness of what is relied on; search after index miss, not assumed absence."),
 ("E3 kda", "Before KDA challenge whole OBA0", "For Consequential decisions, before KDA challenge whole OBA0"),
 ("E4 flow", "FLOW/SERVICES. One Work Object; re-anchor plans.",
  "FLOW/SERVICES. Solution first: design the whole fit-for-purpose solution and acceptance, and run permitted research, offline build and tests now; a design option is never execution authority. Govern at the effect boundary: Routine (no approval), Controlled (exact standing or released scope, automated admission, rollback, evidence), Consequential (explicit authority plus independent assurance). Mode A single AI, B selective Mesh with one owner, C extensive Mesh only where benefit justifies cost; parallelise independent work. Doctrine: the current released Service Catalogue Goal-to-Value requirement (v1.1 until a successor is verified active); do not restate it. One Work Object; re-anchor plans."),
 ("E5 proof", "Compare no-Mesh where useful.",
  "Compare modes A/B/C on equivalent tasks; measure the nine Form/Flow/Evolve throughput measures in the existing scorecard; 60/20/10/10 effort split is an experiment, not a quota; never raise throughput by weakening acceptance or counting activity as outcomes."),
 ("E6 reply", "REPLY. 'Goal movement:'", "REPLY. Report outcomes and exceptions, not activity or repeated progress. 'Goal movement:'"),
 ("E7 perspective", "Before closing, run a perspective check:", "Before closing Consequential work, run a perspective check (routine closures carry the tag only):"),
]
out = base
for name, old, new in EDITS:
    if out.count(old) != 1:
        sys.exit(f"{name}: old text found {out.count(old)} times, expected 1")
    out = out.replace(old, new)
(here/"PROJECT_INSTRUCTIONS_v4.3_RC01_CANDIDATE.txt").write_text(out)
d = "".join(difflib.unified_diff(base.splitlines(True), out.splitlines(True), "v4.2_as_loaded", "v4.3_candidate", n=0))
(here/"PROJECT_INSTRUCTIONS_v4.2_to_v4.3.diff").write_text(d)
print("edits", len(EDITS), "v4.2", len(base), "v4.3", len(out), "sha256", hashlib.sha256(out.encode()).hexdigest())
