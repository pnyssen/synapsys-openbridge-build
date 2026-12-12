import json, os, sys, copy, yaml
H = os.path.dirname(os.path.dirname(__file__)); sys.path.insert(0, H)
import check_binding, check_compose
doc = json.load(open(f"{H}/release_binding.json"))
comp = yaml.safe_load(open(f"{H}/compose.isolated.yml"))

def test_binding_not_signable_today():
    assert check_binding.evaluate(doc), "must refuse: unresolved fields exist"

def test_binding_signable_only_when_all_bound():
    d = copy.deepcopy(doc)
    for f in d["fields"].values(): f["value"] = "x"; f["state"] = "FROZEN"
    assert check_binding.evaluate(d) == []

def test_proposed_not_accepted_as_bound():
    d = copy.deepcopy(doc)
    for f in d["fields"].values(): f["value"] = "x"; f["state"] = "PROPOSED"
    assert len(check_binding.evaluate(d)) == len(d["fields"])

def test_template_lint_only_flags_placeholders():
    errs = check_compose.lint(comp)
    assert errs, "template must not pass while placeholders remain"
    assert [e for e in errs if "digest" not in e and "name unbound" not in e] == []

def test_template_pins_pass_with_digest():
    c = copy.deepcopy(comp); c["name"] = "chg127-test"
    for s in c["services"].values(): s["image"] = "r/x@sha256:" + "a"*64
    assert check_compose.lint(c) == []

def _bad(mut, frag):
    c = copy.deepcopy(comp); c["name"] = "chg127-test"
    for s in c["services"].values(): s["image"] = "r/x@sha256:" + "a"*64
    mut(c); assert any(frag in e for e in check_compose.lint(c)), frag

def test_mutants_refused():
    _bad(lambda c: c["services"]["odoo-specimen"].update(ports=["8069:8069"]), "ports")
    _bad(lambda c: c["services"]["odoo-specimen"].update(network_mode="host"), "host network")
    _bad(lambda c: c["services"]["odoo-specimen"].update(privileged=True), "privileged")
    _bad(lambda c: c["services"]["odoo-specimen"].update(volumes=["/var/lib/odoo:/data"]), "bind mount")
    _bad(lambda c: c["services"]["odoo-specimen"].update(volumes=["/var/run/docker.sock:/s"]), "bind mount")
    _bad(lambda c: c["networks"]["iso"].update(internal=False), "internal")
    _bad(lambda c: c["services"]["odoo-specimen"].pop("mem_limit"), "mem_limit")
    _bad(lambda c: c["services"]["odoo-specimen"]["environment"].update(MAIL_DISABLED="0"), "mail")
    _bad(lambda c: c["services"]["odoo-specimen"]["environment"].update(CRON_DISABLED="0"), "cron")
    _bad(lambda c: c["services"]["odoo-specimen"].update(image="r/x:latest"), "digest")


def test_stages_partition_all_fields_and_A_gate():
    allk = [k for v in doc["stages"].values() for k in v]
    assert sorted(allk) == sorted(doc["fields"]) and len(allk) == len(set(allk))
    d = copy.deepcopy(doc)
    for k in d["stages"]["A"]: d["fields"][k].update(value="x", state="FROZEN")
    assert check_binding.evaluate(d, "A") == [] and check_binding.evaluate(d, "B")
