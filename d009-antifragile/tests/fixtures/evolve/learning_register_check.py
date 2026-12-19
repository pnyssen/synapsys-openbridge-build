#!/usr/bin/env python3
"""Learning register checker (offline, stdlib only). Usage: learning_register_check.py REGISTER.json [--evidence-dir DIR]
Exit 0 = register consistent; exit 1 = violations listed; exit 2 = unreadable input."""
import json, re, sys, hashlib, os

LADDER = ["candidate", "tested", "released", "accepted", "realised"]
CLASSES = {"UNAVAILABLE_CAPABILITY", "CONFIGURATION_DEFECT", "AUTHORITY_CONSTRAINT",
           "FUNDING_CONSTRAINT", "IMPLEMENTATION_DEFECT"}
HEX = re.compile(r"^[0-9a-f]{64}$")


def _s(v):
    return isinstance(v, str) and v.strip() != ""


def check(reg):
    errs = []
    if not isinstance(reg, dict):
        return ["register is not an object"]
    services = (reg.get("identity_basis") or {}).get("services")
    if not isinstance(services, dict) or not services:
        errs.append("identity_basis.services missing")
        services = {}
    src = reg.get("evidence_sources")
    if not isinstance(src, dict) or not src:
        errs.append("evidence_sources missing")
        src = {}
    for k, e in src.items():
        if not isinstance(e, dict) or not _s(e.get("path")):
            errs.append("evidence source %s: path missing" % k)
            continue
        h = e.get("sha256")
        if not (isinstance(h, str) and HEX.match(h)) or h == "0" * 64:
            errs.append("evidence source %s: sha256 not a real 64-hex hash" % k)
        b = e.get("bytes")
        if not (isinstance(b, int) and not isinstance(b, bool) and b > 0):
            errs.append("evidence source %s: bytes must be a positive int" % k)
    defects = reg.get("defects")
    if not isinstance(defects, list) or not defects:
        return errs + ["defects missing or empty"]
    seen = set()
    for d in defects:
        if not isinstance(d, dict):
            errs.append("defect entry is not an object")
            continue
        i = d.get("id")
        tag = "%s" % i
        if not _s(i):
            errs.append("defect without id")
        elif i in seen:
            errs.append("%s: duplicate id" % tag)
        seen.add(i)
        status = d.get("status")
        if status not in LADDER:
            errs.append("%s: status %r not in ladder" % (tag, status))
            status = None
        cls = d.get("class")
        if cls == "UNDIAGNOSED":
            if status != "candidate":
                errs.append("%s: UNDIAGNOSED allowed only at candidate" % tag)
        elif cls not in CLASSES:
            errs.append("%s: class %r invalid" % (tag, cls))
        if not _s(d.get("cause")):
            errs.append("%s: cause missing" % tag)
        if not _s(d.get("fix_candidate")):
            errs.append("%s: fix_candidate missing" % tag)
        o = d.get("owner")
        if not isinstance(o, dict) or not _s(o.get("service_ref")):
            errs.append("%s: owner.service_ref missing" % tag)
        else:
            if o["service_ref"] not in services:
                errs.append("%s: owner %r is not an existing service identity" % (tag, o["service_ref"]))
            for s2 in o.get("secondary") or []:
                if s2 not in services:
                    errs.append("%s: secondary owner %r is not an existing service identity" % (tag, s2))
            if not _s(o.get("action_owner")):
                errs.append("%s: owner.action_owner missing" % tag)
        r = d.get("original_failure_retest")
        if not isinstance(r, dict) or not _s(r.get("description")) or not _s(r.get("procedure")):
            errs.append("%s: original_failure_retest description/procedure missing" % tag)
        else:
            ex, res = r.get("executed"), r.get("result")
            if not isinstance(ex, bool):
                errs.append("%s: retest.executed must be boolean" % tag)
            if res not in ("pass", "fail", "not_run"):
                errs.append("%s: retest.result invalid" % tag)
            if res in ("pass", "fail") and ex is not True:
                errs.append("%s: retest result %s without executed=true" % (tag, res))
            if ex is True and res == "not_run":
                errs.append("%s: retest executed but result not_run" % tag)
            if ex is True and res == "pass" and not _s(r.get("measured")):
                errs.append("%s: executed pass retest has no measured result" % tag)
        ev = d.get("evidence")
        if not isinstance(ev, list) or not ev:
            errs.append("%s: no evidence" % tag)
        else:
            for ref in ev:
                if ref not in src:
                    errs.append("%s: evidence ref %r not in evidence_sources" % (tag, ref))
        # status ladder gates
        if status in LADDER:
            n = LADDER.index(status)
            if n >= 1:
                if not (isinstance(r, dict) and r.get("executed") is True and r.get("result") == "pass"):
                    errs.append("%s: %s requires an executed passing original-failure retest" % (tag, status))
            if n >= 2 and not _s((d.get("release") or {}).get("d007_ref")):
                errs.append("%s: %s requires release.d007_ref" % (tag, status))
            if n >= 3 and not _s((d.get("acceptance") or {}).get("steward_ref")):
                errs.append("%s: %s requires acceptance.steward_ref" % (tag, status))
            if n >= 4:
                ob = d.get("observed_evidence")
                if not (isinstance(ob, dict) and ob.get("evidence_class") == "OBSERVED"
                        and _s(ob.get("ref")) and isinstance(ob.get("sha256"), str)
                        and HEX.match(ob["sha256"])):
                    errs.append("%s: realised requires observed_evidence (class OBSERVED, ref, sha256)" % tag)
    return errs


def verify_files(reg, folder):
    """Recompute sha256 of any evidence file present under folder (matched by basename)."""
    errs, checked = [], 0
    for k, e in (reg.get("evidence_sources") or {}).items():
        p = os.path.join(folder, os.path.basename(str(e.get("path", ""))))
        if os.path.isfile(p):
            checked += 1
            if hashlib.sha256(open(p, "rb").read()).hexdigest() != e.get("sha256"):
                errs.append("evidence %s: local file hash differs from register" % k)
    return errs, checked


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    try:
        reg = json.load(open(argv[1], encoding="utf-8"))
    except Exception as ex:
        print("UNREADABLE: %s" % ex)
        return 2
    errs = check(reg)
    if "--evidence-dir" in argv:
        e2, n = verify_files(reg, argv[argv.index("--evidence-dir") + 1])
        errs += e2
        print("local evidence files hash-checked: %d" % n)
    for e in errs:
        print("FAIL:", e)
    nd = len(reg.get("defects", [])) if isinstance(reg, dict) else 0
    print("%s: %d defects, %d violations" % ("FAIL" if errs else "OK", nd, len(errs)))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
