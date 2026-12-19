# Task277 host script v3: custodian prerequisites, evidence bundle, acceptance criteria, residual assumptions
CANDIDATE. Not cleared. Do not run before D007 clearance. No production deployment, no installation of the V20 application, no N1-N3 patch.

## Prerequisites before a custodian run
1. D007 has reviewed this folder (hashes in SHA256SUMS) and issued clearance for the custodian run only.
2. Work dir on the VPS holds exactly: synapsys_v20_cumulative_20261217.zip (ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411), t0_collect_v2.sh (01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413), task277_host_intervention_v3.sh. At least 6 GB free.
3. Custodian has docker, tar, sha256sum, python3, unzip, sed, find, grep; docker access to the live odoo:* and postgres:* containers.
4. D007 confirms or replaces the T0 predicates (default list is in the script; override file via T0_PREDICATES_FILE, its sha256 is logged).
5. Command: bash task277_host_intervention_v3.sh <workdir>. Overrides: ODOO_CT PG_CT DB ADDONS_DIR ODOO_IMAGE PG_IMAGE FILESTORE_MAX_FILES.
6. Return the bundle path and sha256 even on exit 3 or 4. Do not edit the bundle. CHG-2026-795 scope approval, D009 signer and D007 release are separate and still open (U5 0/7).

## Exit codes
0 all 17 gates PASS and bundle verified. 3 any FAIL or NOT_RUN, or bundle invalid or refused. 4 only INCOMPLETE gates (for example T0 evidence, filestore, or a probe that cannot discriminate) and the bundle valid. QUALIFICATION_EVIDENCE=PASS is evidence only, never release or acceptance.

## Expected evidence bundle (task277_return_bundle_RUN.tar.gz, mode 0600; root evidence_RUN/, mode 0700 before archiving)
RESULT.txt (18 gate lines, G2_RECOVERY, QUALIFICATION_EVIDENCE); SHA256SUMS (every other file); run.log; p0_containers.txt, p0_odoo_mounts.json; p1_verify.txt, p1_t0_collect_v2.md, p1_t0_modules.txt, p1_t0_images.txt, p1_t0_predicates_used.txt, p1_t0_predicate_results.txt, p1_prestate_modules.txt; p2_* (dump and tar errors, backup sha256, live filestore manifest); p3_isolation.txt; p4_restore.log, p4_modules_restored.txt, p4_neutralise_readback.txt, p4_filestore_manifest_restored.sha256, p4_func_baseline.txt(.log); p5_upgrade.log, p5_modules_after.txt, p5_evolve_model.txt; p6_native_tests.log, p6_test_summary.txt, p6_func_upgraded.txt(.log); p7_restore.log, p7_modules_rolledback.txt, p7_func_rolledback.txt(.log), p7_func_diff.txt. A sidecar task277_return_bundle_RUN.tar.gz.result.txt is written next to the archive. Backups stay on the host (g2_backup_RUN) and are not in the bundle.

## Recovery and rollback acceptance criteria (all must hold; none is claimed yet)
G2: pg_dump non-empty; addons tgz; filestore tar with sha256 manifest equal live vs restored; ORM read of up to 50 attachments with ok=sampled, bad=0, missing=0 and at least one attachment present. If no attachments exist the result is INCOMPLETE, not PASS.
Rollback: second restore into a new scratch DB equals prestate module versions; restored addons tree hash equals live; neutralisation verified; Odoo starts on the rolled-back DB with the restored addons, exit 0, zero ERROR or CRITICAL lines; FUNC lines (module versions and states, evolve model presence, counts) equal the pre-upgrade baseline; the upgraded probe differs from baseline (so the probe can tell the two apart); attachments readable if they were readable at baseline.
Neutralisation: zero active ir_cron, ir_mail_server, fetchmail_server rows, zero queued outgoing mail, zero non-disabled payment providers, read back before every scratch Odoo start.

## Residual native host assumptions (all unverified; first host run is the test)
1. Official odoo image honours HOST, USER, PASSWORD env and the `odoo shell` command reads the probe from stdin and runs it.
2. ir.attachment.raw and checksum (sha1) behave as in standard Odoo for store_fname attachments; data_dir layout is /var/lib/odoo/filestore/<db>.
3. docker --internal blocks egress; docker run --entrypoint tar|sh reads the filestore mount read-only.
4. Table and column names: ir_cron.active, ir_mail_server.active, fetchmail_server.active, mail_mail.state, payment_provider.state. If payment_provider exists without a state column the run fails closed.
5. Odoo prints "N failed, M error(s) of K tests"; ERROR/CRITICAL log format " ERROR " / " CRITICAL ".
6. latest_version strings of synapsys_migration_load and synapsys_v19_reference end in 0.3.0 and 0.8.0; synapsys_base and synapsys_platform rows exist with state uninstalled. A different representation produces FAIL or INCOMPLETE, not PASS.
7. The probe is a bounded behavioural sample, not a full functional acceptance.
8. Evidence redaction patterns are generic; unknown secret formats are not detectable.
