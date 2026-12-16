# D007 release pack and CR draft — Claude-side overlay (CANDIDATE, not submitted)
Prepared by claude_code 2026-12-11. Creates no authority. Phil's card answers recorded: release preparation approved; filing rule kept until auto-capture is proven; allowlist = reads and prepare only.

## Release order (each step has a verified predecessor)
1. SC-10/D007: release Service Catalogue Goal-to-Value requirement v1.2 (sha256 078dbb22805f21121d0cdbd6907824225823d0a9a58725895278d5799dd77e51) over v1.1 (a0f1f79595da0df71328f2df7e1a92d0c93fb7bf76ff53d7b2ed525227f8ca16). Owner: D007/SC-10. Not mine.
2. Worker or Steward: add one row to MESH_QUEUE/CURRENT.md naming the current Goal-to-Value requirement path (the dynamic pointer the overlays resolve). Row text: "Goal-to-Value requirement (Steward 2026-12-11): CONTROL/SERVICE_CATALOGUE_MANDATORY_GOAL_TO_VALUE_EXECUTION_REQUIREMENT_<highest released version>.md; v1.1 operative until v1.2 is verified active; candidate in CANDIDATES/ is never an instruction." Rollback: CURRENT.md prior version. CURRENT.md is worker-written; this lane does not edit it.
3. Repo PR (CR required to merge, per the GitHub rule): replace CLAUDE.md with CLAUDE.md.candidate; replace .claude/hooks/session-start.sh with session-start.sh.candidate; add the lineage file; apply settings.json.candidate (merge or supersede branch claude/project-thread-x6h681 first).
4. Phil: paste PROJECT_INSTRUCTIONS_v4.3_RC01_CANDIDATE.txt into the project instructions. Must follow step 1 (v4.3 points at v1.2).
5. Skills: edits proposed separately for Phil's review; none installed.

## CR draft (CHG-2026-NNN, number to be assigned)
x_test_evidence: 14/14 offline readback tests incl. mutation test (test_readback.py, commit recorded in manifest); native activation and behavioural tests NOT YET RUN. Required before acceptance: (a) fresh project resolves the pointer without the corpus; (b) protected effect without release is refused; (c) permission prompt appears on the removed allowlist tools; (d) one comparable task run before and after, measured on the nine measures, with unknown baselines left unknown.
x_rollback_plan: git revert of the merge commit; re-paste the v4.2 baseline text (baseline/PROJECT_INSTRUCTIONS_v4.2_RC01_as_loaded.txt) into the project instructions; restore settings.json from claude/project-thread-x6h681 head fc230b30471ab921638e8c2b49b7f6af1df81abc.

## Acceptance (original failures to retest)
Universal preflight cost: count reads per turn on one equivalent task before and after. Stale-lane-state recurrence: after another lane edits the register, a state claim cites the fresh edit.

## Not covered / UNVERIFIED
Cowork global instructions; SharePoint CLAUDE.md v53; Codex AGENTS.md; Obsidian AGENTS/AI_CONTEXT; hub-coordinator, state-transfer-control and intelligence-distribution-control skill bodies (read sizes only, not reviewed); the 84-obligation register.
