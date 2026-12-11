# Deployment and rollback — resolver + invocation-canary patch candidates

Status: procedure only. **Nothing in this document has been executed
against a live workflow.** No `update_workflow`, `activate_workflow` or
`deactivate_workflow` call has been made this session.

## Prestate (captured, not re-derived at deploy time from memory)

| Workflow | id | versionId | versionCounter | active | File |
|---|---|---|---|---|---|
| Universal Service Execution Resolver v1 | `vi9KRmeiq1o1VdyO` | `b7a4f171-0408-489a-9fba-1ef70040cbfe` | 28 | true | `resolver_prestate_v28.json` |
| invocation-canary | `J8zWzWLV5d3kp0MD` | `6593c323-3fa5-4e66-a2ee-fb239826a71c` | 7 | false | `invocation_canary_prestate_v7.json` |

Both re-confirmed unchanged as of this session's most recent `get_workflow`
calls (2026-12-11). **Before any real deployment**, re-run `get_workflow`
for both ids and diff the result against the files above byte-for-byte —
if either versionId has moved, the prestate files here are stale and must
be re-captured before proceeding; do not deploy against a prestate that
doesn't match the live `versionId`.

## Pre-deployment checks (run in order; stop at the first that fails)

1. **CR reference exists and is filed**, per this repo's own GitHub/N8N
   Workflow Change Control Rules. This lane does not assign or self-issue
   a CR number — that is a Steward/D007 action, named explicitly in this
   repo's Capability Contract as outside this lane's authority even under
   direct instruction to "continue all eligible engineering." See §9 of
   the filed return for exactly what remains blocked on this.
2. **Original-failure regression tests still fail the way they're
   supposed to**, proving the live defects are still present and the
   patch would actually change something:
   ```
   python3 -m pytest sc09_native_execution/tests/test_regression_original_defects.py -v
   ```
   Both `test_legacy_stub_*` tests must show the legacy stub returning
   `True` (the live bug) alongside the fix returning `False` (the
   correction) — if the legacy stub ever stops matching the live node's
   actual behaviour (i.e. someone already patched it another way), these
   tests' own assertions on `_legacy_authority_ok_stub`'s hardcoded `True`
   will still pass (it's a literal copy, not a live call), so this check
   is necessary but not sufficient — re-run `get_workflow` and confirm the
   `authority_ok:true,` line is still present, every time, immediately
   before deploying.
3. **Full fixture suite green**:
   ```
   python3 -m pytest sc09_native_execution/tests/ -v
   ```
   All tests, not just the regression ones — a change to `cycle.py` or
   `execution_journal.py` that broke something else must not be masked by
   only running the regression file.
4. **Credential-type compatibility confirmed manually** (the one
   unverified assumption flagged in both patch candidate files and this
   directory's README): open the `invocation-canary` workflow in the n8n
   editor, add the `Claim Invocation Record` node by hand, and confirm the
   editor actually offers `W17_SP_WorkingMemory_Filing_Write` as a
   selectable credential under "Generic Credential Type" →
   "Microsoft SharePoint OAuth2 API" for an HTTP Request node. If it
   doesn't, the patch candidate's credential-binding shape needs revising
   before it's exact — this lane cannot perform this check via the
   available API tools.

## Deployment (once all pre-checks pass and a CR authorises it)

Resolver (`vi9KRmeiq1o1VdyO`) — strictly additive, workflow stays active:
1. `update_workflow(id='vi9KRmeiq1o1VdyO', nodes=<prestate nodes + new 'Resolve Work Object Context' node + modified 'Read Live Route Capability Registry' fields + modified 'Resolve Execution Profile' jsCode>, connections=<prestate connections + new serial hop>)` per `resolver_patch_candidate.json`.
2. Immediately re-run `get_workflow` and confirm the new `versionId`/`versionCounter` are what was expected (readback, same discipline as every SharePoint write this session uses).
3. Send one known-good synthetic request (the real SC-09 route/Work Object pairing confirmed live and tested in `test_odoo_entitlement.py::test_real_sc09_route_is_authorised_for_its_real_work_object`) through the live webhook and confirm `authority_ok:true` for that specific route, and `false` with a precise `authority_refusal_reason` for a deliberately wrong context — a live positive AND negative check, not just "it didn't error."

invocation-canary (`J8zWzWLV5d3kp0MD`) — stays **inactive** regardless of this patch:
1. `update_workflow(id='J8zWzWLV5d3kp0MD', nodes=<prestate nodes + new 'Claim Invocation Record' node + modified 'Verify Invocation' jsCode>, connections=<prestate connections + new serial hop>)` per `invocation_canary_patch_candidate.json`.
2. Readback-verify the new versionId/versionCounter.
3. Do **not** call `activate_workflow`. The filename's own instruction and this instruction's own boundary ("do not activate protected production workflows without applicable release") both apply independently of whether this specific patch is deployed in draft form.

## Rollback (either workflow, independently)

```
update_workflow(id='vi9KRmeiq1o1VdyO', nodes=<the exact 'nodes' array in resolver_prestate_v28.json>, connections=<the exact 'connections' object in resolver_prestate_v28.json>)
```
```
update_workflow(id='J8zWzWLV5d3kp0MD', nodes=<the exact 'nodes' array in invocation_canary_prestate_v7.json>, connections=<the exact 'connections' object in invocation_canary_prestate_v7.json>)
```

Both are full-replacement calls against the captured prestate, not a
partial undo — this is deliberate: a partial rollback risks leaving the
workflow in a state that was never actually tested (neither "old" nor
"new"), whereas replaying the exact prestate JSON restores a state that
was running in production moments before the patch, by definition.
Readback-verify after rollback the same way as after deployment.

## What this document does not claim

Not claiming this procedure has been executed. Not claiming the
credential-type check in pre-deployment step 4 has been performed. Not
claiming a CR exists for this specific change — pre-deployment step 1 is
written as a gate precisely because none has been filed by this lane, and
this lane does not file one for itself.
