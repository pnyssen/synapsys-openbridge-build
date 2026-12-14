# R189 V6C - bounded no-provider release: how D007 issues it (no new carrier, ledger, lock service or signing system)

1. Overlay (D007 supplies; not builder-authored): a JSON file merged into the step config `C` by the assembler when the SC09_CONFIG_OVERLAY env var points at it:
   {"authority": {...release path/sha256/sigPath/sigSha256/namespace/stewardFingerprint, decision path/sha256, odoo url, context, activation, acceptance registry+criteria...},
    "roleBindings": {...}, "trust": {"workerConsumerId": "..."}, "probeTokenSha256": "...", "releaseId": "...", "latestStartUtc": "...", "ledger": {...}, "gates": {"providerAllowed": false, "authReadAllowed": false}}
   `jobs` and `provenance` stay empty for the no-provider release. Rebuild: rebuild-v6c.sh with the overlay -> FINAL step -> `node tools/projection-v6c.cjs FINAL_STEP.js`.
   The projection excludes jobs, provenance and the release/decision path+hash fields, so there is no circular hash.
2. Fill RELEASE_NO_PROVIDER_TEMPLATE_v1.json (all `<<...>>`), set runner.source_projection_sha256 to the projection above, write it with NO trailing newline, record sha256.
3. Steward signs the exact bytes (SSHSIG, ed25519 only): ssh-keygen -Y sign -f <steward_key> -n d007-release189-effect-v1 release.json  -> release.json.sig. Fingerprint expected: SHA256:Xn7YwtCUXHrqJC74A+b9H7XRPza45gos3sii2OWNlE4 (from the R189 template; D009 custody clearance first). The builder never touches the private key.
4. Decision record (D001 approved): {"record_type":"SC09_APPROVED_DECISION_V1","decision":"APPROVED","decision_id":<id>,"release_id":"<id>","release_sha256":"<sha256 of release.json>","scope":"<scope>","approver":"D001"}
5. Install with tools/deploy-v6c.cjs (dry-run, then --execute), then run tools/acceptance-v6c.cjs, then (and only then) file native evidence. Rollback: deploy-v6c.cjs rollback <prestate.json> <TARGET.json> --execute.
6. A provider-egress release is a SEPARATE later release (effects.provider_egress true, jobs A/B bound); nothing here authorises provider spend.