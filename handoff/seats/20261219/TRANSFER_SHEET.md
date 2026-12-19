# Seat transfer sheet, 2026-12-19 (candidate, non-authorising)

Status: **0 of 3 transfers verified.** A transfer counts as verified only when the seat's return file is read back by exact path and sha256 and `return_intake.py` prints MATCH. Nothing below claims D007 release or D009 assurance.

| # | Seat | Paste into the seat | Return file the seat must produce | Where it should land |
|---|---|---|---|---|
| T1 | D007 | MSG_T1_D007_BUNDLE.txt (SC-09 + Worker v5.9 combined bundle (4 parts)) | `RETURN_D007_SC09_WORKER_TASK277_BUNDLE_20261219_v1.md` | `05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/RETURN_D007_SC09_WORKER_TASK277_BUNDLE_20261219_v1.md` |
| T2 | D007 | MSG_T2_D007_TASK277_V3.txt (Task277 host script v3 review (no run authorised)) | `RETURN_D007_TASK277_HOST_SCRIPT_V3_REVIEW_20261219_v1.md` | `05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/RETURN_D007_TASK277_HOST_SCRIPT_V3_REVIEW_20261219_v1.md` |
| T3 | D009 | MSG_T3_D009_KIT.txt (SC-09 INBOX route-state evidence kit seq 4) | `RETURN_D009_SC09_INBOX_ROUTE_STATE_CHALLENGE_20261219_v1.md` | `MESH_QUEUE/RETURNS/RETURN_D009_SC09_INBOX_ROUTE_STATE_CHALLENGE_20261219_v1.md` |

Each message is self-contained: pinned commit, public raw URLs with bytes and sha256, exact commands with expected output, the return name, the packet header line, and the sha256 line format. No attachment and no Working Memory access are needed. The seat needs either a shell with internet, or (D009 only) the numbered paste parts.

## T1 - D007 (SC-09 + Worker v5.9 combined bundle (4 parts))
Copy-paste block A (seat can fetch URLs). Message sha256 `0ef875ad1e5642beb6a7a0a0c18f9afd09bc225d96196fd9cf01105312bf5a4d`:
```
Fetch https://raw.githubusercontent.com/pnyssen/synapsys-openbridge-build/claude/project-thread-2emi7i/handoff/seats/20261219/MSG_T1_D007_BUNDLE.txt , confirm its sha256 is 0ef875ad1e5642beb6a7a0a0c18f9afd09bc225d96196fd9cf01105312bf5a4d, then follow it exactly. Return one file as it specifies.
```
Copy-paste block B (seat cannot fetch): paste the whole file `handoff/seats/20261219/MSG_T1_D007_BUNDLE.txt` (11326 bytes).

When the seat answers, save its return as `RETURN_D007_SC09_WORKER_TASK277_BUNDLE_20261219_v1.md` and run:
```
python3 -I handoff/seats/20261219/return_intake.py --transfer T1 --file <path to return> --sha256 <sha256 the seat reported>
```

## T2 - D007 (Task277 host script v3 review (no run authorised))
Copy-paste block A (seat can fetch URLs). Message sha256 `958293c6f196a84e067e79e2b774e49e9391913850c374498a8af7d6b57709cb`:
```
Fetch https://raw.githubusercontent.com/pnyssen/synapsys-openbridge-build/claude/project-thread-2emi7i/handoff/seats/20261219/MSG_T2_D007_TASK277_V3.txt , confirm its sha256 is 958293c6f196a84e067e79e2b774e49e9391913850c374498a8af7d6b57709cb, then follow it exactly. Return one file as it specifies.
```
Copy-paste block B (seat cannot fetch): paste the whole file `handoff/seats/20261219/MSG_T2_D007_TASK277_V3.txt` (7934 bytes).

When the seat answers, save its return as `RETURN_D007_TASK277_HOST_SCRIPT_V3_REVIEW_20261219_v1.md` and run:
```
python3 -I handoff/seats/20261219/return_intake.py --transfer T2 --file <path to return> --sha256 <sha256 the seat reported>
```

## T3 - D009 (SC-09 INBOX route-state evidence kit seq 4)
Copy-paste block A (seat can fetch URLs). Message sha256 `00ea5775221aa75f544224880b6029d01d1efe4d70375d4fd12f70771aead8e2`:
```
Fetch https://raw.githubusercontent.com/pnyssen/synapsys-openbridge-build/claude/project-thread-2emi7i/handoff/seats/20261219/MSG_T3_D009_KIT.txt , confirm its sha256 is 00ea5775221aa75f544224880b6029d01d1efe4d70375d4fd12f70771aead8e2, then follow it exactly. Return one file as it specifies.
```
Copy-paste block B (seat cannot fetch): paste the whole file `handoff/seats/20261219/MSG_T3_D009_KIT.txt` (10998 bytes).
For D009 without internet, after block B paste these parts in order, one message each:
- `PASTE_T3_PART_1_OF_5.txt` sha256 `c9e58313c71e9c5daab342a4f0081f575ee3d57c80c19d04daff83d4a1e2213f` (10518 bytes)
- `PASTE_T3_PART_2_OF_5.txt` sha256 `cc9c50fc96767d8e617669d2333ec42702d8cea25dd62b955bcae6f1eef17fbe` (9383 bytes)
- `PASTE_T3_PART_3_OF_5.txt` sha256 `2674c80828608fa013dce6bbd7bb3dae1686da4a786fe49a1490d9188da8944c` (10396 bytes)
- `PASTE_T3_PART_4_OF_5.txt` sha256 `f8ef6072bc5e4eb10dcf0f7e87cbe72bb1fb800498b470c56e227b85a766e7c4` (10246 bytes)
- `PASTE_T3_PART_5_OF_5.txt` sha256 `98dbad9bdf0b193ca11649efe14027034c6ec64931c87da0b10c2848f8ff4750` (9012 bytes)
Limit: the 231 KB original n8n export cannot be pasted, so A01 replay against it is NOT_RUN on this path.

When the seat answers, save its return as `RETURN_D009_SC09_INBOX_ROUTE_STATE_CHALLENGE_20261219_v1.md` and run:
```
python3 -I handoff/seats/20261219/return_intake.py --transfer T3 --file <path to return> --sha256 <sha256 the seat reported>
```

Hash only (if the seat gave no hash): `python3 -I return_intake.py --hash-only --file <path>`. MATCH checks name, byte hash, first-line packet header, one verdict per required section. It does not judge the verdict.

Not in the repo on purpose: synapsys_v20_cumulative_20261217.zip (sha256 ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411). The repo is public and the zip is SynapSys code; T2 regression replay by D007 is NOT_RUN unless D007 holds the zip. Your call whether to deliver it by another route.
