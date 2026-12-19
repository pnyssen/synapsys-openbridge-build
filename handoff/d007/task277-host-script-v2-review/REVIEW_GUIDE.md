# D007 review guide: Task277 host intervention script v2
CANDIDATE, non-authorising. WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001, CHG-2026-795 (no new CR). No host execution before D007 clearance. Verify files with `sha256sum -c SHA256SUMS`.
Replay: `bash run_regression.sh $PWD/task277_host_intervention_v2.sh <synapsys_v20_cumulative_20261217.zip> $PWD/t0_collect_v2.sh` (ABSOLUTE script path). Expect `SUMMARY: pass=14 fail=0`.
Line numbers refer to task277_host_intervention_v2.sh in this folder.

| D007 defect | Where in the script | Tests that cover it (run_regression.sh) |
|---|---|---|
| 1 live/scratch separation, exclusive ownership | name guards L84-88; labels and owned-only cleanup L30-33, L132-133, L137; live only read (`lpg` L91, pg_dump L111) | scratch_name_exists, scratch_not_owned; every scenario asserts no live mutation and no live container removed |
| 2 scratch isolation from production integrations | `--internal` net L132; probes L138-152; cron/mail/fetchmail off L159-160; Odoo on scratch net, cron/workers 0 L172 | isolation_breached (RESTORE_DB must be NOT_RUN); every scenario asserts Odoo only on the isolated net |
| 3 no credential exposure in evidence/logs | no live env read (fake docker records FORBIDDEN); random scratch pw, 0600 env-file L130-131, removed L33; redact + fail-closed rescan L34-40, bundle refused L53 | credential_leak_in_logs (unquoted, quoted, URL, scratch pw, token); bundle grep in every scenario |
| 4 failed restore/upgrade/test/rollback reach final result | 13 gates L26; restore exit L157-158, readback L162; upgrade L173-176; tests L179-183; rollback L186-193; finalize L41-56 (any FAIL or NOT_RUN gives exit 3, INCOMPLETE-only gives 4) | restore_fails, restore_readback_differs, upgrade_fails, tests_fail, rollback_fails, backup_fails |
| 5 complete G2 vs incomplete filestore | filestore backup L113-125 (read-only, no network, file-count cap, manifest); restore compare L163-166; G2 text L45-48 | no_filestore_mount, empty_filestore_dir, filestore_restore_corrupt, happy_path (COMPLETE) |

## Not verified (named)
Only fake docker and `bash -n`. Unverified on the host: odoo image honouring HOST/USER/PASSWORD env; --internal egress block; `docker run --entrypoint tar|sh` on the filestore mount; addons overlay at the live destination; Odoo test summary line format; collector output under the host. Script mutants were not re-run for v2. U5 is 0/7. Package ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411 and collector 01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413 are unchanged.
Working Memory copies: 05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/ (script b8e9fb38...9e52, harness ccde431d...61ae, runner ae9a724f...2d28).
