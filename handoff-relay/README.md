# Handoff relay (candidate; offline-tested; non-authorising; nothing installed or released)
Goal: Phil stops carrying bytes between Claude lanes, the Worker and the D002/D007/D009 seats. Existing authority and mechanisms only. No new orchestrator.

## What this adds (and nothing else)
- `handoff_relay.py` publisher: any filed candidate or relay brief -> `handoff/<owner>/<id>/` (files, BRIEF.md, SHA256SUMS, MANIFEST.json last) + a per-owner create-only pointer chain `POINTER_<seq>.json` (stable "latest" = highest verified seq; `LATEST.json` is only a convenience mirror). Content-addressed id: identical content = identical id = no new effect.
- `return_landing.py`: owner return found by exact path (never listing RETURNS) and bound by one header line `packet: handoff/<owner>/<id>/MANIFEST.json sha256 <hex>`; statuses PENDING, UNBOUND, BOUND_TO_OTHER, RETURN_PRESENT_VERIFIED, ALREADY_CONSUMED, REVISION_PENDING_REVIEW, UNVERIFIED_NOT_RETRIEVED. Proposal-only: the Worker persists consumption.
- `sink_adapters.py`: FnSink wraps sp_read/sp_write/sp_list (flat names, create-only) or gh api; credentials stay with the caller.
- Recovery: fallback order by the existing route-ledger rule (+0.15 / x0.5, highest weight first); publish continues past a failed sink; resolver verifies every source and takes the highest verified seq (lag reported); `reconcile` repairs lagging sinks create-only; `drain` retries the local outbox; all-sinks-fail keeps the handoff in the outbox.

## Fallback order (read and publish)
1 pinned GitHub folder (seats read it: worked for D009 and D002; commit-pinned) -> 2 Working Memory mirror (create-only in 05_AI_RETURNS_HASHED; Worker reads exact path; Worker cannot reach GitHub) -> 3 local outbox (pending/, retried by drain) -> 4 last resort: verified attachment by a human, once, recorded as a route failure so it is not repeated.

## Watcher spec (reuse, do not build a second watcher)
- Seats served by an API reader: the existing n8n readers already do INBOX packet -> return in RETURNS with no relay (D009 v2 `mqKxtArWQaAx9rgE`, 10 min; observed 2026-12-15). Domain Lane Runner v1 `pnCEHhZWIDaRfrLe` does the same for D001/D008/D011.
- Worker (v5.8 STEP 1h / v5.9): add one rule, exact-path read of each open handoff's `expected_return` (+ declared alternates) and `land()` semantics. It already reads packet `expected_return` by exact path; the only new datum is the manifest sha for binding.
- Owner names a different return path: it must be declared in the manifest `expected_return_alternates` when published (the Worker may not list RETURNS), or stated in the owner's return header and re-published as a new handoff.
- Worker-owned writes unchanged: INBOX, CLAIMED, RETURNS, HEALTH, ledger, capsule, TRACE. This code writes none of them.

## Turn-on: minimum D007 release and keys (one consolidated list)
Keys needed by the relay itself: NONE new. No credential is stored or sent; the publisher refuses credential-like content.
D007 releases (protected effects; each against existing authority; Worker has no part in release):
 R1. Worker pickup change: exact-path return watch from handoff manifests + outbox/ledger_delta consumption (vehicle: the already-filed v5.9 registration packet, one added clause). 
 R2. Lane-reader extension: add the API-servable owners (D002/D004, D007 seat, Hub, Evolve) to a scheduled reader of the Domain Lane Runner pattern, or clone it (n8n change under N8N change control, CR with x_test_evidence and x_rollback_plan). Omit it and returns from those owners stay carried by hand.
 R3 (only for D009 executor admission, not for the relay): D009_ENGAGEMENT_KEY + receipt-seal key issued and custody named, carrier command named, D009 executor in CTX-SS member_ids (existing asks 1 and 5; no key material in files or chat).
Owner asks (exact), each one time:
 D007: R1, R2, R3 above.   Steward (Phil): (a) say yes to publish the open briefs into per-owner pinned folders now (no Odoo, no install); (b) token meter reading (irreducible); (c) rotate the probe token pasted in chat (irreducible); (d) agree exact text of one standing line for each seat: "Read handoff/<owner>/ latest verified pointer, answer with the packet: header line" (candidate only; instruction text is not applied without his agreement).   Navigator/Hub: state_revision and UIQ asks already filed (they travel through the same folders).
Not claimed: no background run observed; nothing installed; seats have not been shown to follow the standing line.

## Limits (honest)
- Fail-closed on a rival or malformed pointer: the chain stops there until a human removes it (tamper-evident, not self-healing).
- Individual write-time checks are redundant by design (readback, folder verify): each alone survives mutation; together they are killed (see run_mutants.py).
- Seats with no write path (custodian, Odoo steward, Codex executor, Phil-as-steward) still need a human or Claude lane to place returns.
- "After" hop counts are modelled from offline proof, not observed.
Run: `python3 -I tests/test_relay.py`; `python3 -I run_mutants.py`; `python3 -I hop_count.py`. Rollback: delete handoff-relay/ (additive).
