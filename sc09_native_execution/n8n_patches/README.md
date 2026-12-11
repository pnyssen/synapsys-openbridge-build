# n8n patch candidates — reviewed text/JSON only, NOT applied

These files are exact, pasteable candidates for two live n8n workflows.
**None of them have been applied.** No `update_workflow`, `activate_workflow`
or `deactivate_workflow` call has been made against either workflow this
session. They are presented per CONTROL:
SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3 item 1 ("convert the
reviewed-text diffs into exact executable n8n workflow patch candidates")
and item 6 ("prepare an executable deployment and rollback mechanism...
including prestate capture").

## Files

- `resolver_prestate_v28.json` — the EXACT current `nodes` array for
  `Universal Service Execution Resolver v1` (`vi9KRmeiq1o1VdyO`), captured
  live via `get_workflow` on 2026-12-11, `versionId
  b7a4f171-0408-489a-9fba-1ef70040cbfe`, `versionCounter 28`. This IS the
  rollback target: re-submitting this exact `nodes` array via
  `update_workflow` restores the workflow to its state before any patch
  below is applied.
- `resolver_patch_candidate.json` — the patched `nodes` array: one new
  node (`Resolve Work Object Context`) and two modified nodes (`Read Live
  Route Capability Registry` gets `x_context_id`/`x_target_system` added
  to its fetched fields; `Resolve Execution Profile`'s `jsCode` replaces
  the `authority_ok:true` stub with a real computation).
- `invocation_canary_prestate_v7.json` — the EXACT current `nodes` array
  for `invocation-canary` (`J8zWzWLV5d3kp0MD`), captured live,
  `versionCounter 7`, inactive. Rollback target for that workflow.
- `invocation_canary_patch_candidate.json` — the patched `nodes` array:
  one new node (`Claim Invocation Record`, an atomic SharePoint-backed
  claim via the Graph `@microsoft.graph.conflictBehavior=fail` pattern
  already used by `sp_create`) and one modified node (`Verify Invocation`'s
  `seenIds` object reads that new node's result instead of
  `$getWorkflowStaticData`).
- `DEPLOYMENT_AND_ROLLBACK.md` — the procedure: pre-deployment checks,
  deployment steps, rollback steps, and the original-failure regression
  tests (`sc09_native_execution/tests/test_regression_original_defects.py`)
  that must still demonstrate the ORIGINAL bug before any deployment is
  considered, so the fix's effect is provable both before and after.

## What applying these would require, that this lane does not do unilaterally

- A CR reference, per this repo's own GitHub/N8N Workflow Change Control
  Rules (CLAUDE.md) — editing/activating a protected production workflow
  is explicitly a CR-gated action, not a `git push`-equivalent one.
- `invocation-canary`'s own filename says `DO NOT ACTIVATE until native
  replay admission` — the patch candidate here is exactly that admission
  mechanism, but applying it (even in draft, inactive form) to the live
  workflow is still a write to a workflow this instruction's own boundary
  ("do not activate protected production workflows without applicable
  release") puts outside unilateral action.
- One unverified assumption, flagged honestly in `DEPLOYMENT_AND_ROLLBACK.md`:
  whether this n8n instance's HTTP Request node (typeVersion 4.2, the same
  version already used throughout both workflows) supports binding a
  `microsoftSharePointOAuth2Api`-typed credential as a generic OAuth2
  auth source for an arbitrary Graph REST call. The credential reference
  pattern itself (id+name only, no secret) is identical to every other
  credential binding already present in these workflows' JSON; whether
  THIS credential TYPE is selectable on a generic HTTP Request node is a
  one-time check in the n8n editor this lane cannot perform via the
  available API tools.
