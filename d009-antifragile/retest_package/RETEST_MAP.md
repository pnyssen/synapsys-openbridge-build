# D009 retest map (SUPPLEMENT04 baseline -> corrected successor)
Producer-reported only. Nothing here is independent acceptance, release clearance or PPV movement. D007 releases; D009 assures.
Baseline subject: 633f43b5912080ec3807ee09c2bd97f235784b71 (SUPPLEMENT04 candidate). Successor: see the pinned commit in the paste line.
Test file paths are relative to d009-antifragile/. `RT` = tests/test_retest_corrections.py, `OP` = tests/test_operational.py, `DF` = tests/test_d009_defects.py, `CB` = tests/test_contract_binding.py, `SM` = tests/test_safe_mutate.py.

## A. D009 retest table (Phil, 2026-12-19)
| # | Required result | Tests that exercise it (same names in the suite) |
|---|---|---|
| 1 | Distinct Work Objects sharing evidence: two admissions | DF test_d009_distinct_work_objects_sharing_context_and_evidence_both_admitted_replay_suppressed; DF test_contract_packets_with_same_context_and_sources_two_parent_work_objects; DF test_two_work_objects_racing_in_real_processes_give_exactly_two_effects; OP test_replay_of_same_work_object_event_is_idempotent_distinct_work_objects_both_admit; RT test_t11_distinct_work_objects_same_context_and_evidence_both_admitted_replay_suppressed |
| 2 | Replay of identical admission: no duplicate effect | same tests (third decision DUPLICATE_NOOP); DF test_real_process_race_exactly_one_effect; DF test_budget_never_exceeded_under_race |
| 3 | Unknown or mismatched Work Object rejected | DF test_trusted_registry_unknown_and_rehomed_work_objects_are_rejected; OP test_fabricated_work_object_and_wrong_context_rejected; RT test_registry_optional_in_legacy_admit_is_a_confirmed_bypass_and_default_scanner_now_fails_closed; RT test_registry_supplied_empty_dict_is_not_a_bypass; RT test_operational_path_has_no_optional_registry |
| 4 | Receipt bound to another defect rejected | DF test_d009_receipt_from_incident_a_does_not_pass_incident_b; DF test_receipt_for_other_artifact_or_other_case_is_not_applied; OP test_other_failure_binding_rejected; OP test_wrong_candidate_identity_rejected; OP test_forged_but_self_consistent_receipt_without_executor_key_rejected |
| 5 | Receipt predating latest failure: defect stays pending | DF test_receipt_executed_before_the_event_is_not_applied; DF test_stale_receipt_after_a_new_same_mechanism_event_is_not_applied; OP test_chronology_violations_rejected_even_when_resealed |
| 6 | Failing mutation baseline: execution stops | SM test_failing_unmutated_baseline_aborts_with_no_credit |
| 7 | Missing or non-executable runner: infrastructure error, not a kill | SM test_missing_runner_fails_baseline_and_runs_no_mutants; SM test_d009_runner_exit_127_on_mutant_is_infra_error_not_killed |
| 8 | Non-root execution without crash | run section 3 of RUN_RETEST.sh (setpriv uid 65534); SM test_source_is_read_only_during_run_for_non_root (skipped as root, runs non-root); SM test_incident_reproduction_test_command_edits_source_is_detected_restored_and_flagged |
| 9 | Unchanged accepted behaviour | tests/test_incident_regression.py (8, live GitHub), tests/test_wiring.py (11), CB and DF unchanged tests. Three tests changed expectations by design, listed in section C. |

Registry-bypass challenge (D009 added): CONFIRMED in the optional configuration, not in the operational path. Admission(...) without work_object_contexts admitted an invented Work Object (RT first test, first assertion). Operational admission (admit_operational) reads the trusted registry itself and cannot omit it. Correction: scan_contract is fail-closed by default (REJECT_NO_WORK_OBJECT_REGISTRY); fixture_mode=True is an explicit, test-only opt-out. Residual: a caller can still construct Admission() directly with no registry in fixture mode; that is the fixture API, not the production scanner.

## B. SUPPLEMENT04 conditions T01-T24 -> this successor
Pass retained (8): T04, T05, T06, T07, T08, T09, T19, T21. Evidence: test_incident_regression (8), test_wiring (11), DF race tests. Unchanged modules for these: evidence_transport.py, routes.py (hashes in MANIFEST equal the 87f49cb values; verify with `git diff 87f49cb <pin> -- d009-antifragile/evidence_transport.py d009-antifragile/routes.py`, expected empty).
| T | Fault in SUPPLEMENT04 | Correction (offline, producer) | Test |
|---|---|---|---|
| T01 | unaddressed Hot case IGNORED_NOT_ADDRESSED | contract-valid unaddressed packet with triggers is reported as DISCOVERED_UNADDRESSED_ADVISORY (admitted False, units 0, authority none, cap 20); never admitted | RT test_t01_* (3) |
| T02 | trusted UIQ/Goal prioritisation absent | NOT FIXED here: UIQ_VIEW is stale (built C171, capsule C182), ranks unmapped, no WA source. Ordinal tie-break exists (OP test_scan_operational_admits_with_trusted_state_and_orders_now_then_uiq_ordinal, test_stale_uiq_is_reported_and_ignored_never_a_permission). Owner: Navigator/Worker | OP |
| T03 | acceptance distance one NO_TRIGGER | anticipatory trigger acceptance_boundary when acceptance_distance <= 1 (bool excluded) | RT test_t03_* (2) |
| T10 | changed candidate NO_TRIGGER, no revision-to-test scheduling | candidate_change trigger when packet candidate_tree_id differs from the last return's; affected_tests.py maps changed paths to tests (unmapped path or no paths -> all tests) | RT test_t10_*, test_changed_test_file_maps_to_itself_only |
| T11 | same Context+evidence collapses Work Objects | Work Object in the idempotency key (kept from 633f43b); registry required in production scanner | rows 1-3 |
| T14 | equal units for routine and material; three decisions for one packet | APERTURE (CANDIDATE, not a governed Method): routine 1 unit, material 3; one decision per packet at the highest tier, all triggers recorded | RT test_t14_*, test_aperture_table_tiers_are_exactly_as_declared |
| T15 | caller supplies authentication, entitlements, units | units derived inside the module from the trigger; operational path uses signed token, trusted entitlement, actual-spend ledger; unknown trigger rejected. Provider reservation/settlement still absent (owner ask) | RT test_t15_*, OP spend tests |
| T18 | receipt for incident-a accepted for incident-b | failure binding + sealed attestation + candidate identity + chronology (kept from the consolidated delta) | row 4, 5 |
| T22 | marker-only false completion | return_consumer.completion_gate: verified bytes AND no blocking flag AND verdict PASS, else HOLD; strongest answer is COMPLETE_CANDIDATE_NOT_ACCEPTANCE. The Worker's native reader is NOT changed (owner: Worker via D007 CR) | RT test_t22_* (5) |
Held, prepared not executed (7): T12, T13, T16, T17, T20, T23, T24: see handoff/HELD_CONDITIONS_RUNBOOK_v0.1.md in the package.

## C. Existing tests whose expectations changed (superseded behaviour, not weakened controls)
1. CB test_hot_and_missing_evidence_and_defect_triggers: four per-trigger admissions -> one admission at the material tier (T14).
2. CB test_run_cap_five_and_addressing_and_idempotence: the unaddressed Hot packet is now DISCOVERED_UNADDRESSED_ADVISORY instead of IGNORED_NOT_ADDRESSED (T01); still never admitted.
3. CB test_unauthenticated_and_budget: budget 1 holds a material decision (3 units); budget 3 admits it (T14).
4. All scan_contract calls in CB/DF pass fixture_mode=True explicitly (registry fail-closed default).
