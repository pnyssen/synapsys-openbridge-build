# CANDIDATE: Task277 D007 review request and custodian run packet (host script v2)
WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001; scope CR CHG-2026-795 preserved, no new CR. Lane claude_code. 2026-12-19. Non-authorising; Phil relays; D007 and D009 own their parts.

## A. D007 review request (read-only, no host effect)
Review these exact files in 05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/ and confirm or reject each of D007's five defects:
- CANDIDATE_TASK277_HOST_INTERVENTION_SCRIPT_V2_20261219_v1.sh.txt  19154 B  sha256 b8e9fb38f683a543bddcebed10c04a506c0f553c387405e93a639adf1dae9e52
- RETURN_CLAUDE_CODE_TASK277_HOST_SCRIPT_V2_CORRECTION_AND_REGRESSION_20261219_v1.md  5871 B  sha256 302a1eea3da8bcd78b7bae75596312406a5c5405a88b683e9a22dfc251a80b78
- harness ccde431d...61ae (5466 B) and runner ae9a724f...2d28 (3515 B) for replay (bash run_regression.sh <ABSOLUTE script path> <zip> <collector>; expect pass=14 fail=0).
Questions for D007: (1) do the five corrections meet your defect statements; (2) is the Docker behaviour assumed in section C acceptable on the host; (3) name any further defect. Return path and sha256 expected from D007.

## B. Custodian run (ONLY after D007 clears v2; run by the custodian, not by this lane)
1. Work dir with exactly two inputs: synapsys_v20_cumulative_20261217.zip (sha ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411) and t0_collect_v2.sh (sha 01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413). The script refuses on any hash mismatch.
2. At least 6 GB free in the work dir. Run: bash task277_host_intervention_v2.sh <workdir>. Live is only read; no production deploy.
3. Return the path and sha256 of task277_return_bundle_RUN.tar.gz and the printed RESULT.txt. Do not edit the bundle. Exit 0 all pass, 3 fail, 4 incomplete (filestore or T0 only).
4. If an exit is 3 or 4, return the bundle anyway: it carries the failing gate.

## C. Assumptions unverified on the host (D007 to confirm or the first run to expose)
Official odoo image reads HOST/USER/PASSWORD env; docker --internal network blocks egress; docker run --entrypoint sh|tar reads the filestore mount read-only; addons overlay mounts at the live destination path; Odoo prints "N failed, M error(s) of K tests".

## D. After the bundle (this lane, eligible once path+sha256 returned)
Verify bundle hash and SHA256SUMS; read dependency compatibility from T0 output; reissue T1 manifest, CR evidence and release request bound to archive ae2ad30f...8411; hand to D007 and D009.

## E. Still open, owners not this lane
U5 0/7: final T0 PASS, T1 manifest, scope-matched approved CHG-2026-795, fresh G2 plus isolated restore, custodian preflight, registered D009 signer, D007 release. N1-N3 patch (7383657d...6ffb6) needs its own D007 CR. Native tests, M1-M9, journeys and two accepted cycles not run. No native execution is claimed.
