# How checker output reaches the Worker (candidate; exact path + hash)

Single state writer is unchanged: the authorised Worker alone writes Capsule, TRACE and queue state.

1. A read-only run (any entitled lane, or the existing n8n carrier once released) reads canonical state, builds
   `goal_persistence_state/v1`, and runs `python3 -I -m goal_persistence.cli <state.json> --now <ISO> --out-dir <dir>`.
2. CLI creates `GP_CANDIDATE_<evaluatedAt>_<input8>.json` create-only (identical input and time give identical bytes and
   name, so a repeat is a no-op; a differing file at the same name is refused) and prints path + sha256.
3. The path+sha256 is published as a handoff (existing handoff-relay folder/pointer convention, WM mirror
   `05_AI_RETURNS_HASHED/` create-only for the Worker, which cannot reach GitHub).
4. At a FULL run the Worker (STEP 1h exact-path pattern) reads the exact path, recomputes sha256 and applies
   `handoff.worker_intake`: REJECT on unreadable, SHA_MISMATCH, ALREADY_CONSUMED, NOT_JSON, SCHEMA, AUTHORITY_CLAIM, EXPIRED
   (`valid_until`), INPUT_STATE_CHANGED (its held state no longer hashes to `input_state_sha256`: re-run the checker).
   Otherwise CONSIDER: each recovery item is acted on only if the Worker already holds authority for that pathway and
   release class; `protected_effect: true` items go to D007, never executed from the candidate.
5. The Worker records consumption of the candidate sha256 in its own ledger (its write, not ours) and the next cycle's
   checker output suppresses items whose `idempotency_key` is in `recovery_ledger`.

## PROPOSED field mapping (unverified against live rows; adapter not built)
| Canonical source | State field |
|---|---|
| Odoo Work Object / Goal Anchor | goals[].id, context, work_object, status, authority_ref, required_evidence |
| x_ss_dispatch_task (x_dispatch_status, x_task_id, x_return_ref, x_returned_at) | dependencies[] (status, expected_path via packet expected_return, landed) |
| MESH_QUEUE packets (`expected_return`, `EXECUTOR:` prefix) + handoff MANIFEST sha | dependencies[].dispatch_receipt, owner |
| ROUTE_LEDGER_v1.json | dependencies[].routes, route_attempts |
| QUEUE_GATE.json / capsule (RUN_LOCK, checkpoints, consumed_returns) | actions[].status, checkpoint, lease_heartbeat_at, returns_consumed |
| NEEDS_YOU.json items with owner and restart condition | boundaries[] |
| Release classes / D007 release refs | actions[].release_required, release_ref |
| Funding meter (token meter UNKNOWN today) | funding.limit_usd, spent_usd; unknown stays unknown (no funding claim) |
