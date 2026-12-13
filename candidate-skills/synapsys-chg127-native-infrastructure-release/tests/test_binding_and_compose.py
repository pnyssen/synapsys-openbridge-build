import json, os, sys, copy, yaml
H = os.path.dirname(os.path.dirname(__file__)); sys.path.insert(0, H)
import check_binding as B, check_compose as C
doc = json.load(open(f"{H}/release_binding.json"))
comp = yaml.safe_load(open(f"{H}/compose.isolated.yml"))
EV = {"source": "host survey", "observed_at": "2026-12-13T00:00:00Z", "sha256": "a" * 64}

def bound(d, fields=None, state="FROZEN", value="x"):
    d = copy.deepcopy(d)
    for k in (fields or d["fields"]): d["fields"][k].update(value=value, state=state, evidence=dict(EV))
    return d

# ---- binding checker (D009 negatives reproduced) ----
def test_not_signable_today(): assert B.evaluate(doc)
def test_all_bound_complete(): assert B.evaluate(bound(doc)) == []
def test_stage_gate_A(): assert B.evaluate(bound(doc, doc["stages"]["A"]), "A") == [] and B.evaluate(bound(doc, doc["stages"]["A"]), "B")
def test_original_three_refusals():
    for st, v in (("PROPOSED", "x"), ("CITED_NOT_OBSERVED", "x"), ("OBSERVED", None)):
        assert B.evaluate(bound(doc, state=st, value=v), "A")
def test_d009_four_false_ready_cases_now_refused():
    for v in ("", False, {}, [], "   "): assert B.evaluate(bound(doc, value=v)), repr(v)
    d = copy.deepcopy(doc); d["fields"] = {}; assert B.evaluate(d)
def test_missing_evidence_refused():
    d = bound(doc); k = "host"; d["fields"][k].pop("evidence"); assert any(x[0] == k for x in B.evaluate(d))
    d["fields"][k]["evidence"] = {"source": "s", "observed_at": "t", "sha256": "nothex"}; assert any(x[0] == k for x in B.evaluate(d))
def test_unknown_or_missing_field_and_stage_partition():
    d = bound(doc); d["fields"]["extra"] = {}; assert B.evaluate(d)
    d = bound(doc); d["fields"].pop("rollback"); assert B.evaluate(d)
    d = bound(doc); d["stages"]["A"].remove("host"); assert B.evaluate(d)
    d = bound(doc); d["stages"]["D"] = []; assert B.evaluate(d)

# ---- compose lint ----
def good():
    c = copy.deepcopy(comp); c["name"] = "chg127-test-iso"
    c["x-specimen"]["quota_enforced_by"] = "xfs-project-quota"
    for s in c["services"].values(): s["image"] = "r/x@sha256:" + "a" * 64
    return c

def test_template_refused_until_bound(): assert C.lint(comp)
def test_good_passes(): assert C.lint(good()) == []
def test_aggregate_template_within_caps():
    c = good(); assert sum(s["cpus"] for s in c["services"].values()) == 1.0

def _bad(mut, frag):
    c = good(); mut(c); e = C.lint(c); assert any(frag in x for x in e), (frag, e)

def test_original_mutants_still_refused():
    o = lambda c: c["services"]["odoo-specimen"]
    _bad(lambda c: o(c).update(ports=["8069:8069"]), "ports")
    _bad(lambda c: o(c).update(network_mode="host"), "network_mode")
    _bad(lambda c: o(c).update(privileged=True), "privileged")
    _bad(lambda c: o(c).update(volumes=["/var/lib/odoo:/data"]), "bind")
    _bad(lambda c: o(c).update(volumes=["/var/run/docker.sock:/s"]), "bind")
    _bad(lambda c: c["networks"]["iso"].update(internal=False), "internal")
    _bad(lambda c: o(c).pop("mem_limit"), "mem_limit")
    _bad(lambda c: o(c)["environment"].update(MAIL_DISABLED="0"), "mail")
    _bad(lambda c: o(c)["environment"].update(CRON_DISABLED="0"), "cron")
    _bad(lambda c: o(c).update(image="r/x:latest"), "digest")

def test_d009_thirteen_omissions_now_refused():
    o = lambda c: c["services"]["odoo-specimen"]
    _bad(lambda c: o(c).update(extra_hosts=["h:host-gateway"]), "extra_hosts")
    _bad(lambda c: o(c).update(devices=["/dev/sda"]), "devices")
    _bad(lambda c: o(c).update(pid="host"), "pid")
    _bad(lambda c: o(c).update(ipc="host"), "ipc")
    _bad(lambda c: o(c).update(sysctls={"a": 1}), "sysctls")
    _bad(lambda c: o(c).update(cap_add=["SYS_ADMIN"]), "cap_add")
    _bad(lambda c: o(c).update(tmpfs=["/x"]), "tmpfs")
    _bad(lambda c: o(c).update(network_mode="service:db-specimen"), "network_mode")
    _bad(lambda c: o(c).update(cpus=0), "cpus must be > 0")
    _bad(lambda c: o(c).update(mem_limit="0"), "mem_limit must be > 0")
    _bad(lambda c: c["volumes"].update(specimen_filestore={"driver": "local", "driver_opts": {"type": "none", "o": "bind", "device": "/"}}), "driver")
    _bad(lambda c: c["volumes"].update(specimen_filestore={"external": True}), "external")
    _bad(lambda c: c["networks"].update(iso={"internal": True, "external": True}), "external")

def test_resource_discrepancy_and_quota_and_pids():
    _bad(lambda c: c["services"]["odoo-specimen"].update(cpus=1.0, mem_limit="2g", memswap_limit="2g"), "aggregate")
    _bad(lambda c: c["services"]["db-specimen"].pop("pids_limit"), "pids_limit")
    _bad(lambda c: c["services"]["odoo-specimen"].update(memswap_limit="2g"), "memswap")
    _bad(lambda c: c["x-specimen"].update(quota_enforced_by="<unbound>"), "quota")
    _bad(lambda c: c["x-specimen"].pop("disk_quota_gib"), "disk_quota")
    _bad(lambda c: c.update(foo=1), "top-level")

def test_aggregate_cpu_alone_and_mem_alone():
    _bad(lambda c: c["services"]["odoo-specimen"].update(cpus=1.0), "aggregate cpus")
    _bad(lambda c: c["services"]["odoo-specimen"].update(mem_limit="1500m", memswap_limit="1500m"), "aggregate mem")
