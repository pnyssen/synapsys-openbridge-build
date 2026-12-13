import copy, json, math, os, sys, hashlib, yaml
H = os.path.dirname(os.path.dirname(__file__)); sys.path.insert(0, H)
import check_binding as B, check_compose as C
doc = json.load(open(f"{H}/release_binding.json"))
comp = yaml.safe_load(open(f"{H}/compose.isolated.yml"))
H64 = "a" * 64
EV = {"source": "host survey d007", "observed_at": "2026-12-13T00:00:00Z", "sha256": H64}
VALID = {
 "host": {"vps_id": 1, "hostname": "h.example", "cpus": 2, "memory_mb": 8192},
 "executor_identity": {"uid": 1100, "gate_path": "/usr/local/sbin/d007-gate", "gate_sha256": H64, "manifest_sha256": H64},
 "named_authenticated_executor": "d007exec",
 "independent_signer_acceptor": {"key_id": "a" * 16, "role": "D009_ACCEPTOR", "registered_by": "d007"},
 "release_and_authority_refs": {"release_id": "REL-1", "cr": 1452, "gpc6_ref": "GPC-6 record"},
 "writer_fence_prestate": {"lease_id": "L1", "epoch": 3, "holder": "d007exec"},
 "credential_custody": {"custodian": "d007", "status": "not_applicable", "secret_transfer": False},
 "window_expiry": {"start": "2026-12-13T01:00:00Z", "end": "2026-12-13T05:00:00Z"},
 "rollback": "docker compose -p chg127-test-iso down -v",
 "compose_project_name": "chg127-test-iso",
 "image_digests": {"odoo-specimen": "sha256:" + H64, "db-specimen": "sha256:" + "b" * 64},
 "c3_archive": {"sha256": H64, "bytes": 10, "target": "20.0.2.11.0"},
 "stage_record": {"sha256": H64, "bytes": 12806},
 "second_reader_r2_r3": "reader-2",
 "backup_restore_scripts": {"files": {"a.py": H64}},
 "specimen_caps_proposed": {"aggregate_cpu_cores": 1.0, "aggregate_mem_GiB": 1.5, "specimen_disk_quota_GiB": 10, "pids_limit_total": 768},
 "disk_quota_enforcement": {"mechanism": "xfs-project-quota", "quota_gib": 10, "verified_by": "d007"},
 "production_resource_baseline_7d": {"mem_used_max_GiB": 3.874, "cpu_pct_hourly_max": 21.4, "disk_used_max_GiB": 48.8, "swap_in_observed": 0, "prod_p95_latency_s": 0.4},
 "abort_thresholds_proposed": {"host_mem_used_GiB_gt": 6.0, "host_cpu_5min_avg_pct_gt": 60, "root_disk_free_GiB_lt": 30, "prod_p95_latency_x_baseline_gt": 2.0},
 "load_script": {"files": {"capacity_runner.py": H64}},
}
JUNK = [None, True, False, 0, -1, 1e999, float("nan"), "", "   ", "x", "unverified", [], {}, {"x": None}, [None]]

def full(values=None, state="FROZEN"):
    d = copy.deepcopy(doc)
    for k in d["fields"]:
        d["fields"][k] = {"value": copy.deepcopy((values or VALID)[k]), "state": state, "evidence": dict(EV)}
    return d

# ---- N1 + regression ----
def test_real_binding_not_complete(): assert B.evaluate(doc)
def test_valid_sample_complete_for_every_stage():
    d = full(); assert B.evaluate(d) == [] and all(B.cumulative(d, s) == [] for s in "ABC")
def test_every_field_rejects_every_junk_value():
    for k in B.REQUIRED:
        for j in JUNK:
            d = full(); d["fields"][k]["value"] = j
            assert any(x[0] == k for x in B.evaluate(d)), (k, j)
def test_stage_move_attack_refused():
    d = full(); d["fields"]["executor_identity"].update(value=None)
    d["stages"] = {"A": [x for x in B.STAGES["A"] if x != "executor_identity"], "B": B.STAGES["B"], "C": B.STAGES["C"] + ["executor_identity"]}
    assert B.evaluate(d, "A") and B.cumulative(d, "A")          # D009 N1 six-case reproduction: stage lists cannot be rewritten
def test_unbound_state_and_original_refusals():
    for st in ("PROPOSED", "CITED_NOT_OBSERVED", "UNRESOLVED", None): assert B.evaluate(full(state=st))
def test_evidence_junk_refused():
    for ev in [None, {}, {"source": "unverified", "observed_at": "2026-12-13T00:00:00Z", "sha256": H64},
               {"source": "s1", "observed_at": "not-a-date", "sha256": H64}, {"source": "s1", "observed_at": "2026-12-13T00:00:00Z", "ref": "unresolved"},
               {"source": "s1", "observed_at": "2026-12-13T00:00:00Z", "sha256": "zz"}, {"source": "s1", "observed_at": "2026-12-13", "sha256": H64}]:
        d = full(); d["fields"]["host"]["evidence"] = ev; assert any(x[0] == "host" for x in B.evaluate(d)), ev
def test_unknown_field_empty_fields_wrong_stage_dict():
    d = full(); d["fields"]["extra"] = {}; assert B.evaluate(d)
    d = full(); d["fields"] = {}; assert B.evaluate(d)
    d = full(); d["stages"]["D"] = []; assert B.evaluate(d)
def test_window_and_caps_limits():
    for k, v in [("window_expiry", {"start": "2026-12-13T05:00:00Z", "end": "2026-12-13T01:00:00Z"}), ("window_expiry", {"start": "2026-12-13T00:00:00Z", "end": "2026-12-15T00:00:00Z"}),
                 ("specimen_caps_proposed", {**VALID["specimen_caps_proposed"], "pids_limit_total": 100000}), ("specimen_caps_proposed", {**VALID["specimen_caps_proposed"], "specimen_disk_quota_GiB": 1000}),
                 ("disk_quota_enforcement", {"mechanism": "unknown", "quota_gib": 10, "verified_by": "d"}), ("credential_custody", {**VALID["credential_custody"], "secret_transfer": True})]:
        d = full(); d["fields"][k]["value"] = v; assert any(x[0] == k for x in B.evaluate(d)), (k, v)

# ---- N4 lineage: binding must reference the CURRENT bytes of every script it names ----
def test_binding_script_hashes_match_files():
    for k in ("backup_restore_scripts", "load_script"):
        for name, h in doc["fields"][k]["value"]["files"].items():
            assert hashlib.sha256(open(f"{H}/{name}", "rb").read()).hexdigest() == h, (k, name)
def test_document_stages_equal_fixed_stages(): assert doc["stages"] == B.STAGES

# ---- N2 compose ----
EXP = {"project": "chg127-test-iso", "images": VALID["image_digests"]}
def good():
    c = copy.deepcopy(comp); c["name"] = "chg127-test-iso"; c["x-specimen"]["quota_enforced_by"] = "xfs-project-quota"
    c["services"]["odoo-specimen"]["image"] = "r/x@" + VALID["image_digests"]["odoo-specimen"]
    c["services"]["db-specimen"]["image"] = "r/y@" + VALID["image_digests"]["db-specimen"]; return c
def lint(c): return C.lint(c, expected=EXP)
def bad(mut, frag):
    c = good(); mut(c); e = lint(c); assert any(frag in x for x in e), (frag, e)
def test_template_refused_until_bound(): assert C.lint(comp, expected=EXP)
def test_good_passes_only_with_expected():
    assert lint(good()) == [] and C.lint(good())
def test_original_mutants_still_refused():
    o = lambda c: c["services"]["odoo-specimen"]
    bad(lambda c: o(c).update(ports=["1:1"]), "ports"); bad(lambda c: o(c).update(network_mode="host"), "network_mode"); bad(lambda c: o(c).update(privileged=True), "privileged")
    bad(lambda c: o(c).update(volumes=["/a:/b"]), "volume"); bad(lambda c: c["networks"]["iso"].update(internal=False), "internal"); bad(lambda c: o(c).pop("mem_limit"), "mem_limit")
    bad(lambda c: o(c)["environment"].update(MAIL_DISABLED="0"), "mail"); bad(lambda c: o(c)["environment"].update(CRON_DISABLED="0"), "cron"); bad(lambda c: o(c).update(image="r/x:latest"), "digest")
    for k, v in [("extra_hosts", ["h:host-gateway"]), ("devices", ["/dev/sda"]), ("pid", "host"), ("ipc", "host"), ("sysctls", {"a": 1}), ("cap_add", ["SYS_ADMIN"]), ("tmpfs", ["/x"])]:
        bad(lambda c, k=k, v=v: o(c).update({k: v}), k)
    bad(lambda c: c["volumes"].update(specimen_filestore={"driver_opts": {"o": "bind"}}), "driver_opts"); bad(lambda c: c["volumes"].update(specimen_filestore={"external": True}), "external")
    bad(lambda c: c["networks"].update(iso={"internal": True, "external": True}), "external")
def test_d009_n2_eight_counterexamples():
    o = lambda c: c["services"]["odoo-specimen"]
    bad(lambda c: o(c).update(pids_limit=100000), "aggregate pids")
    bad(lambda c: o(c).update(cpus=float("nan")), "cpus")
    bad(lambda c: c["x-specimen"].update(disk_quota_gib=1000), "disk_quota")
    bad(lambda c: c["x-specimen"].update(quota_enforced_by=None), "quota_enforced_by")
    bad(lambda c: c["x-specimen"].update(quota_enforced_by="unknown"), "quota_enforced_by")
    bad(lambda c: o(c).update(image="r/x@sha256:" + "c" * 64), "frozen binding digest")
    bad(lambda c: c.update(name="another-valid-name"), "project name differs")
    bad(lambda c: c["services"].update({"db-other": c["services"].pop("db-specimen")}), "services must be exactly")
def test_numeric_junk_matrix_on_limits():
    for key in ("cpus", "pids_limit"):
        for j in [0, -1, True, False, None, float("nan"), float("inf"), "1", [], {}]:
            c = good(); c["services"]["odoo-specimen"][key] = j; assert C.lint(c, expected=EXP), (key, j)
    for j in [0, -1, True, None, float("nan"), float("inf"), "x", [], {}]:
        c = good(); c["x-specimen"]["disk_quota_gib"] = j; assert C.lint(c, expected=EXP), j
def test_aggregate_cpu_mem_alone():
    bad(lambda c: c["services"]["odoo-specimen"].update(cpus=1.0), "aggregate cpus")
    bad(lambda c: c["services"]["odoo-specimen"].update(mem_limit="1500m", memswap_limit="1500m"), "aggregate mem")
    bad(lambda c: c["services"]["odoo-specimen"].update(memswap_limit="2g"), "memswap")
