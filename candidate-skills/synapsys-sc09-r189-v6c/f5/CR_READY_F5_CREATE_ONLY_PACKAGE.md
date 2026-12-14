# CR-ready package: F5 create-only filing for the D009 durable caller and worker (CANDIDATE, not applied)

Builder: claude_code. Non-authorising. Nothing in this package has been applied to n8n. Applying it is a protected effect: it needs a change request with x_test_evidence and x_rollback_plan populated BEFORE update_workflow, D007 release, and an independent reviewer who is not the builder.

## Scope (exactly two workflows)
- Caller WJxW3ouIYJ2CTMgh "D007 Reusable Durable D009 Assurance Caller v1", active version 339ea424-0a4d-4edc-b062-cff85393e4d5 (versionCounter 42).
- Worker 5HAmg7T5MnldLiGj "D007 Reusable Durable D009 Assurance Worker v1", active version dcc06a65-2457-40ee-a198-86e18f6402c4 (versionCounter 25).
Not in scope: core 7N5mIIiAbGWoFsS2, runner fgpAZxvmZ93T6aSI, any credential, any Odoo record, activation state. No node credential binding changes.

## Change (deterministic, anchored; builder aborts on any non-unique anchor)
Caller: (1) node 2 upload URLs overwrite=true -> overwrite=false; (2) node 5 refuses LOOKUP_UNVERIFIED_NO_LAUNCH unless the return and dispatch lookups are 200 or 404.
Worker: (3) node 3 builds its own create-only upload URL and readback URL from validated work object and expected-return names (the live worker trusts return_upload_url from the payload); (4) node 4 neverError + fullResponse; (5) new nodes 4B readback GET and 4C verify (FILED, ALREADY_FILED_IDENTICAL, or refusal on foreign bytes, mismatch or unverified readback) before the terminal node.
Known behaviour change: a dispatch receipt older than 15 minutes can no longer be overwritten; a stale re-dispatch fails closed. Stale takeover is handled by the strict claim path, not by this delta.

## Procedure for D007 (all steps outside this package are protected)
1. Export both live workflows with get_workflow; confirm versionId equals the two ids above (abort on drift) and record sha256 of each export as PRESTATE.
2. Run: node build-f5-create-only-delta.cjs <caller_live.json> <worker_live.json> <outdir>. Record target hashes. Diff target against prestate: only the nodes above may differ.
3. Run the offline suite: node test-f5-create-only.cjs (57 checks expected, 0 fail).
4. Register the CR: x_test_evidence = items 2-3 plus independent Codex replay; x_rollback_plan = update_workflow with the stored PRESTATE JSON for each workflow (or n8n version restore to 339ea424 and dcc06a65), then get_workflow readback and compare sha256 to PRESTATE.
5. Apply to a non-production copy first if one exists; otherwise apply caller and worker in that order with the workflow inactive-safe sequencing D007 uses today. Do not change active state.
6. Native negative tests under the release: (a) pre-create a foreign file at a test return path, run the worker, expect RETURN_FILE_CONFLICT_FOREIGN_BYTES and the foreign bytes intact; (b) make the lookup return 403 (test identity without read), expect LOOKUP_UNVERIFIED_NO_LAUNCH and no worker launch; (c) re-run an identical return, expect ALREADY_FILED_IDENTICAL; (d) payload carrying a hostile return_upload_url, expect it ignored; (e) readback after a normal filing equals the filed bytes.
7. Rollback drill: apply PRESTATE, readback, hash equal; record execution ids.

## Assumptions not proven natively
SharePoint REST returns a non-2xx status for Files/add overwrite=false when the file exists (the verifier treats every non-2xx via exact readback, so the exact code does not matter). n8n fullResponse text body for the $value readback. The credential W17_SP_WorkingMemory_Filing_Write can read the file back.

## Evidence in this commit
f5/test-f5-create-only.cjs 57/57 against an emulator, including every status in the shared admission_vectors.json (candidate-skills/synapsys-d009-autonomous-dispatch).
