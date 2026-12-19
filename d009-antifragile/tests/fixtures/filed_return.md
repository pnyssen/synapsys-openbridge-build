---
name: 20261219_RET_GEN_claude-code-d009-antifragile-evidence-transport_v0.1
status: CANDIDATE, offline-tested, filed. Not installed, not released, not accepted, not realised.
authority: PROCEED_WITHIN_EXISTING_AUTHORITY; D007 retains protected release; D009 independent execution outstanding.
---
# D009 antifragile evidence transport and engagement admission

## Source (repo pnyssen/synapsys-openbridge-build, branch claude/project-thread-u0cmkp, commit ac24786)
d009-antifragile/evidence_transport.py ce9d4bc7b39ae45faaae48f66b7935c6fb18764898e362cc4424861ab38fdd0d
d009-antifragile/engagement.py 6101cb28245cd0bd15438e7f5bd9528cdf18478c78fdd333a174347cb54a5df7
d009-antifragile/tests/test_incident_regression.py 02d5e8ebfd83a21d8d19b747f8cd49eddc783ab3f4069316341238660bf068a9
d009-antifragile/evidence/test_run_live_20261219.txt e2f12632ddbb55bd4def0ea7358e7e386752e874c518bded4f7cb48e4fa35554
d009-antifragile/README.md 5ff1690a87500602e29fcc2dd4633fd231bac9008edc73a1d182d15491a0a3f0

## Immediate blocker: A, B, C, E retrieved via pinned GitHub (gh api contents, ref=commit), local bytes and SHA-256 recomputed, all match
A d009_standalone_acceptance_20261217.tgz 36355 fec172cf...9e96 (87a9273b)
B d009_package_20261216_v2.tgz 1295660 46629d98...687d (4ecb4494)
C synapsys_v20_cumulative_20261217.zip 1774040 ae2ad30f...8411 (87a9273b)
E brief_addendum_E_20261217.md 1774 d7e5df0c...3df (87a9273b)
Producer acceptance harness NOT executed. Files are in this lane's runtime, not in D009's seat: independent-seat accessibility remains D009's to confirm (its relayed receipt PASS 00:15Z 12-19 is unfiled by D009).

## Tests: `python3 -I tests/test_incident_regression.py` 8/8 pass, live (real four files via live GitHub; WM route injected HTTP 403)
Incident regression: 403 on preferred route, fallback materialises all four with verified bytes/sha and disk readback; wrong hash rejected and not materialised; second acquire is a dedup no-op (0 route calls); corrupted runtime copy recovered; all-routes-fail returns ALL_ROUTES_FAILED naming last-resort attachment, not a HOLD; unavailable route skipped; engagement admission rejects unauthenticated/unknown trigger/no scope, admits once, duplicate no-op across restart, holds at budget.
Mutants: 3 of 4 killed (sha check, route-learning, materialise). Survivor: size check removal, redundant because sha256 implies size; kept as belt-and-braces.

## Resilience vs recovery vs antifragility
Resilience: unavailable route skipped. Recovery: 403 then fallback, work preserved, no duplicate effect. Antifragility (limited, fixture-level): after one 403 the route is demoted, second traversal attempts 2 -> 1. Not demonstrated on production traffic or other dependencies.

## Gaps (not claimed)
Working Memory exact-byte route (sp_read_bytes) and existing authenticated carrier are interface-only adapters, not wired; direct-runtime route not built. Engagement triggers are an admission contract only: no event source wired to Mesh Queue, no n8n/Worker change. Learning records are JSONL here and not yet consumed by the Evolve learning register (owner confirmation needed). Rollback verified by design only (additive dir, git revert ac24786), not executed. No budget/authority evidence beyond admission units. No before/after on real D009 delay.
NEXT: D007 CR for install; D009 independent execution of tests in its seat; wire WM adapter; Worker consumes admission.
