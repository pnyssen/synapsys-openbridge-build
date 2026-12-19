# Seat stop-early defect: classification, candidate remedy, test evidence (2026-12-19, v1)

Work Object WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001. Control hash 05eed082058af940634e45e4028d8eda4bba66f7d737a17e167338f6893ca2c3. Lane: claude_code (build only).
State: BUILT, OFFLINE-TESTED. NOT INSTALLED, NOT RELEASED, NOT ACCEPTED, NOT TRIED ON ANY SEAT. No project instruction, standing instruction file, Odoo, n8n, Worker or pointer was changed. Standing text below is a CANDIDATE for Phil to agree by exact text and hash.

## 1. Answer
The stops are not one defect. They fall in three groups, and only the third is a retrieval problem.
1. D009 (4 of 4 stops) stops at the same point: everything is retrieved and checked, then it ends its turn without attempting to run code. Observed on the filed EXEC-GATE retest, the seq 6 run, the first TX-002 pass, and (14:15Z) the v57 kit pass, where all parts matched, live state matched, and the seat said only that it "had not completed the transfer". Its own sensor probe showed Python 3.13, node, disk writes and subprocess work in that sandbox, so this is behaviour, not capability. No attempt was recorded at the stop.
2. D007 chat 1 finished every part but marked the replay and independent recomputation NOT_RUN with no attempt stated, and used HOLD for release dockets in a form the gate would reject.
3. D007 chat 2 and the earlier Task277 v2/v3 starts: "session terminated" and NOT_RETRIEVED while SharePoint's own copy matched every time. Cause not established (see 3, C1).
Nothing in the system forces a stop to carry evidence: EXEC-GATE-V1 is built but not installed, and when run on an excerpt of the filed D009 EXEC-GATE retest return the gate ACCEPTS it (the gate does not know NOT_RUN, PARTIAL or UNVERIFIED). The remedy below has three parts, all within what Claude controls: (a) a short cover file per seat that puts hard steps first and makes a stop leave a partial file; (b) a standing seat text SEAT-OP-V1; (c) an intake checker that wraps the unchanged gate, rejects a stop with no tool-attempt ledger and no named observed blocker, and returns a resume point. A silent stop cannot be prevented from this side, so the practical forcing mechanism is the resume line (section 6).

## 2. Evidence read (all exact paths relative to the WM root, read this session)
R = 05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/
- R RETURN_D007_CHAT1_RELEASE_20261219_v1.md (read by sp_read; 6033 B, 7c2db2d4... per D009's retrieval receipt).
- R RETURN_D009_EXECUTION_GATE_RETEST_20261219_v1.md (read by sp_read; sha not recomputed here).
- R RETURN_CLAUDE_CODE_SEAT_DELIVERY_LESSONS_20261219_v1.md; R SEAT_START_20261219/ start files (D007 chat 2 STEPS v2 read by sp_read_bytes now: 9306 B, b4db9494...940ec, MATCH to Phil's value); D009_START v2; D009_START_DELEGATED_AUTHORITY_RETEST v1; D007_START_CHAT1 v2 (2731 B, be85d272...13d6).
- R D007_RELEASE_REQUEST_EXECUTION_GATE_WIRING_20261219_v1.md and EXECUTION_GATE_VECTORS_20261219_v1.json (35f512ba...44ed); gate source from branch claude/project-thread-m5hn8e (execution_gate.py 7eb340c3...37a3, clause f31a0302...a2f8; 96 tests re-run OK here).
- Phil's relay of the D009 v57 kit return (14:15Z) and of the D007 chat 2 NOT_RETRIEVED report: second-hand. D007 chat 2's own return is not in WM (RETURN_D007_CHAT2_TASK277_V3_20261219_v1.md and ..._STEPS_..._v1.md both do not read, via sp_read; that error text does not itself distinguish absent from unreadable).
- Project memory notes on SC-09 seq 6 and TX-002 (my own earlier threads).
Not read: the seats' chat transcripts, tool logs, and any listing of the full RETURNS folder (too large; not needed).

## 3. Classification
Legend: OBS = seen in a filed return or by my own read. INF = inferred, not shown.

| Id | Stop pattern | Seats and instances | OBS | INF |
|---|---|---|---|---|
| C1 Route or tool behaviour | "session terminated" (Task277 v2), NOT_RETRIEVED (v3; D007 chat 2 latest) | D007 | SharePoint's copy matched each time (my sp_finalize_upload and sp_read_bytes; 14:2xZ read of the chat 2 file: 9306 B, hash match). Phil reports the seat read the same path by owner with a match. | Transient MCP session or new-file lag (the chat 2 file was modified 14:01:16Z, minutes before use). Whether the seat retried is unknown: no ledger. |
| C2 Behavioural stop at the execution step | Retrieval and checks done, then PARTIAL/UNVERIFIED/NOT_RUN, verdict NOT_FILED | D009: EXEC-GATE retest (T1 to T6 NOT_RUN), SC-09 seq 6 (A02-A09 NOT_RUN), TX-002 first pass, v57 kit (14:15Z) | 4 of 4 at the same transition; no attempt recorded; sandbox capable (probe: py 3.13.5, node 22.16, subprocess ok; a 5851 B paste was byte-exact); the v57 return says "no connector failure" | Re-emitting 50 to 150 KB of part text through tool calls is the costly step, so a seat closes at the cheapest honest-sounding disposition after the cheap read-only work; read-only verification is ordered first so budget goes to it. Not shown: whether a turn or context cap fired. |
| C3 Silent skip inside a finished return | Replay and recomputation NOT_RUN with no attempt; HOLD for release dockets | D007 chat 1 | All four parts delivered; "Independent local hash recomputation and executable suite replay NOT_RUN"; HOLD used without hold_basis (release request s.5 says the gate would reject it) | The start file offers the exit ("if you cannot run code at all ... NOT_RUN"), so a hard step can be skipped without a call. D007's sandbox has not been probed. |
| C4 Instruction length or structure | Long, dense, layered start files | D007 16571 B, D009 13925 B; chat 1 v2 points at v1 ("follow it exactly") | D009 retrieved 13 of 13 files from a long start; chat 1 finished from an 8794 B file. The only structural fault shown is mine: v1 told seats to stop on any mismatch (delivery lessons, item 3). | Length alone causing stops is NOT shown. Layering (v2 over v1) and 9-step single-paragraph rules are a risk, unmeasured. |
| C5 No stop-forcing mechanism | Stops are consumed or sit unread | all | Gate built, installed NO (release request s.10). Run on an excerpt of the D009 EXEC-GATE return the gate accepted it (no codes). Gate gaps D009 named (case, first block only) are real. | None needed. |
| C6 Ambiguity | HOLD means both "tool failed" and "release needed"; PARTIAL, UNVERIFIED, INCOMPLETE are dispositions nobody defined as allowed or not | D007 chat 1; D009 | Both usages appear in filed returns. | Seats pick the milder word. |
| C7 Chat length or credit cap | not established | none | No filed return mentions a cap. | Unknown. Handled by the YIELD rule, which makes a planned stop acceptable and resumable. |

Observed versus inferred in one line: the pattern (stop at the first execution step, no attempt recorded, capability present) is observed; the reason a seat chooses to stop there is inferred.

## 4. Candidate remedy
4.1 Standing text [SEAT-OP-V1], 1860 B: R CANDIDATE_SEAT_OP_V1_STANDING_TEXT_20261219_v1.txt, sha256 46d94db188ae4b84caf9c576f47c4f7b4c9420421ab18f133ef8b847b05ae628. Eight rules: create the return file first and rewrite it after every step; one step at a time with STEP lines; NOT_RUN/FAILED/PARTIAL are results of attempts (make the call, two primary tries then one alternate, one ledger block with a step id); hard steps first and kits one part at a time (read, save, run, next); "incomplete" and "no connector blocker" mean continue; HOLD only with hold_basis; end with RETURN_END, and a planned YIELD is allowed but a silent stop is not; no authority. Candidate only: Phil agrees exact text and hash before it is standing.
4.2 Cover files (each contains the standing text verbatim, so no second retrieval, plus the seat's task path, bytes, sha256, return path, step ids and seat note). Sizes under 4.3 KB:
- D007 chat 2: R CANDIDATE_SEAT_COVER_D007_CHAT2_20261219_v1.md, 3915 B, c2e494a1d8821d8048d4e7426d35002bb4180ced80129dbcd8f71275f82a292e. Task file unchanged (9306 B, b4db9494...940ec). Adds: first sandbox call is made immediately and recorded; STEP 9 HOLD carries hold_basis.
- D007 chat 1 (only if re-run): R CANDIDATE_SEAT_COVER_D007_CHAT1_20261219_v1.md, 3682 B, 64a4d9ece4afa8253155135d2ba045033f6c112d35c054ecdd45a5d522238354.
- D009 v57 kit: R CANDIDATE_SEAT_COVER_D009_V57_KIT_20261219_v1.md, 4285 B, 3148e8bd48db35863a11d22c43525095e751d77a2888579bf29de01739848300. Reorders the kit task: probe, then parts one at a time, then run_flat and the OUTPUT_SHA256 compare, and only then the cheap live-state reads (reuse results already held). The kit and its hashes are unchanged.
4.3 Intake checker (reuses EXEC-GATE-V1 unchanged; its sha256 7eb340c3...37a3 is pinned and checked on load). Files (copies; source is also in repo commit noted in the chat reply):
- R CANDIDATE_SEAT_INTAKE_seat_intake.py.txt 6715 B 6e9274a3f108c27a4b489a65469eac619ca50b01a8a060ca8e88444f77c36220
- R CANDIDATE_SEAT_INTAKE_test_seat_intake.py.txt 10135 B 222fd97672768e91f2aa18e119ecb83a97330c1a5a23941c65677bc0673dcc78
- R CANDIDATE_SEAT_INTAKE_mutate.py.txt 2077 B bc4e14c17910839ec5580a227597896a9dbea1a3ac865a63f74c4d419012fb8b
Rejects: any stop claim (gate tokens plus bare NOT_RUN, and PARTIAL/UNVERIFIED/INCOMPLETE dispositions, and lower-case "not retrieved/not filed") without a ledger; any NOT_RUN/FAILED/PARTIAL step lacking a failed primary entry for that step, a retry (or class NON_TRANSIENT), and an alternate or stated reason, unless it names a failed dependency (dep=); more than one ledger block; missing STEP lines; missing, wrong or "none" RETURN_END; a missing DECISION line when required. For an incomplete return it gives disposition PARTIAL_KEEP and resume_from. It never consumes a partial as final.
Run: `python3 -I seat_intake.py <return.txt> --steps 0,1,2,3,4,5,6,7,8,9 [--decision]` (needs execution_gate.py beside it).

## 5. Test evidence (offline, my run; nothing live)
- Gate vectors unchanged: 17 of 17. Gate suite re-run: 96 tests OK.
- Checker: 30 tests OK. Mutation check: 15 of 15 mutants killed (one survived the first time, a test was added, then killed).
- Demonstration on excerpts modelled on the filed returns (excerpts typed by me, not byte copies): D009 EXEC-GATE retest style: original gate accepted, checker rejects (EXTRA_STOP_WITHOUT_LEDGER, NOT_RUN steps with no error entry, no RETURN_END). D009 v57 style: gate and checker both reject (NOT_FILED without blocker). D007 chat 1 style: both reject (HOLD without attempts).
- NOT tested: any real seat. Whether the covers reduce stops is unknown until a seat runs one. The checker does not authenticate that ledger entries are true; D009 audits ledgers against tool logs, as the gate already says.

## 6. Paste lines (one per seat; path relative to the WM root)
Common retrieval clause (inside each line): sp_read_bytes; on session terminated, timeout, 5xx or empty reply retry once, then Microsoft read_resource once, then record both errors.
- D007 chat 2: Read, with SynapSys V2 sp_read_bytes (retry once on a transient error, then Microsoft read_resource once), this one file: 05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/CANDIDATE_SEAT_COVER_D007_CHAT2_20261219_v1.md (3915 B, sha256 c2e494a1d8821d8048d4e7426d35002bb4180ced80129dbcd8f71275f82a292e) and follow it exactly; your turn ends only with its RETURN_END line.
- D009 (v57 kit): Read, with SynapSys V2 sp_read_bytes (retry once on a transient error, then Microsoft read_resource once), this one file: 05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/CANDIDATE_SEAT_COVER_D009_V57_KIT_20261219_v1.md (4285 B, sha256 3148e8bd48db35863a11d22c43525095e751d77a2888579bf29de01739848300) and follow it exactly; you already hold the retrieval and live-state results, so resume at its STEP 2 and run the kit parts one at a time; your turn ends only with its RETURN_END line.
- D007 chat 1 (only if re-run): same form, file CANDIDATE_SEAT_COVER_D007_CHAT1_20261219_v1.md (3682 B, sha256 64a4d9ece4afa8253155135d2ba045033f6c112d35c054ecdd45a5d522238354).
Resume line for any seat that stops without RETURN_END: "RESUME STEP <id> from your return file. Do not restart. Make the tool call for that step now, record every attempt in the ledger, and continue to RETURN_END." The checker prints resume_from.

## 7. Boundaries and open items
- Standing text: Phil agrees exact text and sha256 (46d94db1...e628); the covers are per-task files and carry it for this run only.
- Wiring the checker into Worker intake is a D007 release and extends the existing EXEC-GATE wiring request; this lane installs nothing.
- Gate friction observed in test: a STEP 9 "DECISION: HOLD" for defects is rejected unless it carries hold_basis (covers instruct this). The gate's hold_basis kinds do not include "defects found"; D007 may want a third kind.
- Gate gaps unchanged: first-block parse, case-sensitive tokens, retries not bound to path. The checker covers the first and part of the second; the rest stays with the gate owner.
- Measure for the next run: steps DONE or ledger-backed over steps_total; whether the first sandbox call is recorded; whether RETURN_END is present. Baseline: D009 0 of 4 runs reached execution.
- Labels: built yes; offline-tested yes; filed (see receipts); released NO; installed NO; accepted NO; realised NO. No PPV movement.
