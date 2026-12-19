---
title: PowerWells (journey 1) - acceptance conditions, baseline method, readiness of the 9 rows with an acceptor, PW399 v0.2 binding, exact D007 release list
work_object_id: WO-ODOO20-TRANSITION-001 under WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001
owner_lane: claude_code (builder, not assurer)
created_utc: 2026-12-19T03:40Z
authority_state: Offline preparation. Evidence only, non-authorising. No Odoo, n8n, canon, PPV, Benefit or Asset write. Nothing accepted or realised.
trigger: coordinator note 2026-12-19T02:59Z (PowerWells first, offline only).
---
# 1. Reads (2026-12-19, read-only)
- V19 x_ss_benefit_register, Context 69 CTX-POWERWELLS: 16 rows; 9 have acceptance party partner 115 PowerWells Foundation Limited and owner Phil (ids 263-268, 394, 396, 399). The other 7 (395, 397, 398, 400, 401, 402, 403) have no acceptor, owner or baseline.
- V20 synapsys_v20 (read-only jq003): synapsys.context 2 (CTX-SS id 1, CTX-BASIN id 2); synapsys.outcome 0. So V20 has no PowerWells Context and no Outcome. Unchanged from the PW399 v0.2 prestate.
- PW399 v0.2: PW399_V20_OUTCOME_RELEASE_CANDIDATE_v0.2.json, 4366 B, sha256 6aa30c5ef53bf133bf50874dd3f2ea1d57d881e8e6294e94e4379dc1fb4228f7 (recomputed from the bundle copy). Its fields all exist on synapsys.outcome (fields_get: name, context_id, v19_model, v19_id, definition, measure, target, acceptance_condition, baseline, baseline_observed, evidence_link, lifecycle, ppv, observed, note). The earlier v0.2 removal of "position" is consistent: position is a free char on the V20 Outcome.

# 2. Readiness of the 9 rows with an acceptor
| Row | Benefit | Target | Unit | Work Object | Asset | Baseline | Method |
|---|---|---|---|---|---|---|---|
| 399 | Resilience | at least 90% critical hours | % required service hours | 167 | 415 PW-AST-007 | none | draft, with open question |
| 396 | Light | at least 4 additional hours/day | hours/household/day | 167 | 415 | none | draft, with open question |
| 394 | Savings | positive net saving | AUD/household/week | 167 | 415 | none | draft, with open question |
| 263-268 | PW-BEN-001..006 | none | none | none | none | none | draft, each with an open question |
Readiness grade: 399, 396 and 394 each have target, unit, acceptor, Work Object 167 and an Asset link: closest to an acceptance request. Missing for all nine: observed baseline, independent measurer, evidence state (all "none"). 263-268 also lack target, unit and Asset link, so they are not ready for acceptance conditions yet.
Every row's own acceptance condition says it stays Potential until owner, baseline, target, measurement method and acceptance evidence are defined AND observed. Nothing here is observed.

# 3. Acceptance conditions (proposed, for Phil/PowerWells to confirm)
For each of 399, 396, 394 (journey order: 399 first, as PW399 v0.2):
1. Beneficiary named (Lawital households and centres for 399; matched households for 396 and 394).
2. Observed baseline recorded before any claim (see section 4).
3. Independent measurer named, not ActionAid Vanuatu (delivery partner, not independent per the 16 Dec errata cited in v0.2).
4. Measured window and evidence file with hash.
5. Acceptor: PowerWells Foundation Limited; a second PowerWells officer is not yet named (gap in v0.2).
6. D009 re-check of the evidence; Steward/D001 accepts; only then can the Outcome move above Potential. Ceiling today: Delivered; Realised not claimable.

# 4. Baseline method (proposed)
No baseline exists for any of the nine. Proposed method, mirroring Phil's 18 Dec ruling for Avalira ("unknown, measure first"): baseline_observed stays false; the first qualified observed value from PowerWells telemetry or an outage log, taken by the named independent measurer, becomes the baseline; no estimate is entered. This is a proposal, not a PowerWells ruling. Phil must confirm it applies to PowerWells.
- 399: baseline = hours of required critical-load supply achieved in a comparable outage window without the new system (needs the critical-load list and outage period: the draft's open question).
- 396: matched households, usable hours/day before, from household logs.
- 394: household energy spend before (fuel/energy), by household survey or receipts.

# 5. PW399 v0.2 binding (offline test)
Bound to sha 6aa30c5e...228f7. Checks I ran now: V20 prestate equals the file's observed_prestate (contexts 1 and 2, outcomes 0); steps are Context create then Outcome create; all Outcome fields exist; the "must_not" list (observed, baseline_observed, ppv above potential, V19 write, Realised) is consistent with the readiness above; readback and negative tests are present. Not run live: no V20 write exists to test.

# 6. Exactly what D007 must release before any Odoo write (V20 dev only, never V19)
1. A release naming PW399 v0.2 by sha256 6aa30c5ef53bf133bf50874dd3f2ea1d57d881e8e6294e94e4379dc1fb4228f7.
2. Pre-write backup/snapshot per the V20 fast path.
3. Two ordered writes under one release: create synapsys.context CTX-POWERWELLS, then synapsys.outcome with the file's values and context_id from step 1.
4. Readback: contexts 3, outcomes 1, values equal, baseline_observed false, observed false, ppv potential. Negative tests as in the file (outcome count 0 or 2, any V19 write, baseline_observed true = FAIL). Rollback: unlink outcome then context.
5. D009 challenge of the package before release.
What no one can release or I cannot do: Context kind ruling (D002), V19 register changes (separate D007 release), any PPV movement.

# 7. Boundaries and what only Phil can supply
- Phil: confirm the baseline method; name the independent measurer; name PowerWells' second officer; confirm 90% target with PowerWells; supply the critical-load list and outage window for 399.
- D002: Context kind for CTX-POWERWELLS.
- D007: the release in section 6. D009: challenge. Steward/D001: acceptance.
- Not in scope here: the 7 rows with no acceptor (395, 397, 398, 400-403) and the 6 rows 263-268 beyond naming their gaps.

# 8. Not done
Nothing written, nothing contacted, no live test. Delivered = readiness record and release list; Realised = UNOBSERVED.
Decision tag: BOUNDARY_OWNER_ACTION. Owner: Phil (baseline method, measurer, second officer), then D007 (release), D009 (challenge).
