# Task277 host script: v2 to v3 change summary
CANDIDATE, non-authorising. WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001, CHG-2026-795. No new CR, no new Work Object. Producer verification is not D007 or D009 assurance. v3 has never run on the host.
Baseline: v2 script b8e9fb38f683a543bddcebed10c04a506c0f553c387405e93a639adf1dae9e52 at pinned commit c565ce6d6f35e0313d4fb2b089e5ef59ba6d359d (folder handoff/d007/task277-host-script-v2-review/; the mandate names it task277-host-script-v2).
Unchanged inputs: cumulative package ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411, collector t0_collect_v2.sh 01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413. N1-N3 patch not applied. Live is still only read.

## Preserved v2 controls (replayed by the unchanged v2 runner, 14 of 14)
sha-gated inputs; package VERIFY; live names and scratch names guarded; per-run ownership label and owned-only cleanup; separate scratch Postgres on a private --internal network with egress probes; no live credential read; random scratch password in a 0600 env-file; restore exit status; module readback; upgrade and native-test result parsing; addons tree rollback comparison; G2 filestore manifest comparison; exit codes 0 pass, 3 fail, 4 incomplete.

## Changes
| Area | v2 | v3 |
|---|---|---|
| Gates | 13 | 18: T0 split into T0_COLLECTION and T0_QUALIFICATION; new NEUTRALISE, FILESTORE_FUNCTIONAL, ROLLBACK_FUNCTIONAL, EVIDENCE_BUNDLE |
| Neutralisation | updates ran once, exit codes ignored, no readback | applied and read back (cron, mail servers, fetchmail, queued mail, payment providers) before every scratch Odoo start; unverifiable is a failure |
| Evidence handling | one in-place redaction pass; a grep error counted as clean | redaction canary, scan errors fail closed, extra patterns (private key, JWT, AWS key id), stage copy rescanned, archive extracted and rescanned, modes 0700 and 0600 |
| Packaging and exit | manifest and tar failures could still exit 0 | manifest non-empty and complete, archive extracted and verified; any failure deletes the bundle and exits nonzero |
| T0 | collector marker was reported as T0 PASS | collection is evidence only; qualification needs explicit predicates; missing evidence is INCOMPLETE |
| Filestore | file manifest equality | restored copy mounted into scratch Odoo; attachments read through the ORM and checked against their stored checksum |
| Rollback | module versions and addons tree hash | plus a functional probe on the rolled-back DB with the restored addons, compared with the pre-upgrade baseline, and proven able to tell upgraded from baseline |
| G2 | COMPLETE on manifest equality | COMPLETE also needs functional attachment readback |
| Tests | 14 scenarios | the same 14 unchanged, plus 29 new |

## Harness changes
fake_docker.sh is extended (additive; v2 behaviours unchanged) so the unchanged v2 runner still gives 14 of 14. run_regression.sh is byte-identical to v2 (`ae9a724f...2d28`). New: run_regression_v3.sh (29 scenarios with tar, sha256sum and sed shims for packaging and redaction failures) and run_all.sh.

UPDATE 2: added run_regression_v3.sh scenarios v3_a01 x2, v3_a02 x3, v3_a08, v3_a09 (total 36) and fake_docker interrupt_shell injection; script task277_host_intervention_v3.sh UNCHANGED (sha ac9076b1...4d16).
