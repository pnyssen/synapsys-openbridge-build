# Task277 v3.2.1: inventory script hardening after D007 CLEAR (producer return, candidate, not independent)
D007 CLEAR on the main script stands unchanged: v3.2 script sha256 5c14c094e810b4af297d9bb2748636bf3966ffb0cb35235e86af74af997a1cec (return RETURN_D007_CHAT2_TASK277_V3_2_C04_REREVIEW_20261219_v1.md, 2822 B, 56848c70...896f, readback match checked by me). The main script is NOT changed. No host execution, release or acceptance is claimed; U5 stays 0 of 7.

## D007 V4 limits and the fix (inventory script v2)
- Private exclusive output: the script now creates a new directory with mktemp -d (0700, atomic, unique), so there is no check-then-create race and no overwrite. The file is t0_inventory.txt (0600) inside it.
- Incomplete evidence rejected: any failed or empty docker inspect, an image id not matching sha256:<hex>, a malformed module row, a duplicate module row, a psql failure or zero rows all exit 3 and remove the directory.
- Every write is checked, the temp file removed, and the final file re-read and its hash re-verified before success. It still reads only POSTGRES_USER (never a password) and does only docker ps, docker inspect -f (names, ids), and one SELECT.
- Not enforced by the script: that all six modules appear (P05 and P06 may legitimately be absent); D007 reconciles that.

## Evidence (producer, fake docker)
Full replay again because the fake docker changed: v2 14, v3 36, v3.1 22, v3.2 12 = 84 PASS, plus inventory v2 10 PASS (happy path, no rows, six rejection cases, one-private-dir, missing parent dir): 94 PASS, 0 FAIL. Inventory mutants 4 of 6 killed; i5 and i6 survive as equivalent (explained in the mutation file).

## Files (R = 05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/)
- CANDIDATE_TASK277_V3_2_1_INVENTORY_READONLY_SCRIPT_V2_20261219_v1.sh.txt 3689 61699bb3b02ab41f15f8dceaee867a03f764d6e5ab587c6768a271eb38841107
- CANDIDATE_TASK277_V3_2_1_INVENTORY_TEST_V2_20261219_v1.sh.txt 2955 27d08e452be97f6faa6dbcbde29d95698fe9694fa5257205a3d8e244e7fd4731
- CANDIDATE_TASK277_V3_2_1_FAKE_DOCKER_20261219_v1.sh.txt 10966 858860282a5febf6525ffecd02115c6ca105667a170fa305bff08ec7f1664615
- CANDIDATE_TASK277_V3_2_1_INVENTORY_MUTATION_RESULTS_20261219_v1.txt 679 99c8097c214b5264f4a27e54429f35be74e9e2f879a9cd4a0e25310b60377d7d
- EVIDENCE_TASK277_V3_2_1_REGRESSION_CONSOLE_RAW_20261219_v1.txt 4611 df6f1774f3fc972aea0fdc5f6c1f083c5dc4266d1224e88d03ecb650c36e573c
The v3.2 inventory script (b7dda87f...) is superseded by v2 for custodian use. The v3.2 main-script runners are still current except the fake docker (use the V3_2_1 one).

## Custodian use
bash t0_inventory_readonly.sh <parent dir> (rename the file; run on the host as the user who can run docker). Return the printed WROTE path, INVENTORY_SHA256 and the file contents. D007 verifies the hash and completeness, reconciles all eight predicates, and pins the authorised predicate file. Open owner items: CHG-795 text (D007) and approval as uid 5 (Phil); fresh G2; custodian run; D009; D007 release.
