"""Build ALL61 reconciliation matrix v3 from the 28 Nov v2 matrix + candidate menu tree (commit 6b0cf96). Offline, no Odoo."""
import json, os, re, subprocess, sys, xml.etree.ElementTree as ET
REPO = "/home/claude/synapsys-openbridge-build"; A = REPO + "/release/rc06a_screen_architecture"
v2 = json.load(open(A + "/review/all61/ALL61_MENU_IMPLEMENTATION_QA_MATRIX_20261128_v2.json"))
sys.path.insert(0, A + "/addon/synapsys"); import stage_pages as sp

def tree(xmls):
    t = {}
    for x in xmls:
        for m in ET.fromstring(x).iter("menuitem"):
            t[m.get("id")] = {"name": m.get("name"), "parent": m.get("parent"), "action": m.get("action"), "seq": int(m.get("sequence", "10"))}
    return t
def path(t, k):
    p = []
    while k:
        p.append(t[k]["name"]); k = t[k]["parent"]
    return "/".join(reversed(p))
def show(c, f): return subprocess.check_output(["git", "-C", REPO, "show", "%s:release/rc06a_screen_architecture/addon/synapsys/views/%s" % (c, f)]).decode()
before = tree([show("31f781e", "synapsys_menus.xml"), show("31f781e", "synapsys_enable_peers.xml")])
after = tree([show("6b0cf96", "synapsys_menus.xml"), show("6b0cf96", "synapsys_enable_peers.xml")])
bypath = {path(before, k): k for k in before}
# operational doorways: action -> stage section path
door = {}
for st in sp.STAGE_ORDER:
    for a in sp.AREA_ORDER:
        for lab, x, model, lin in sp.LINKS[st][a]:
            door.setdefault(x.split(".", 1)[1], []).append("%s/%s/%s" % (sp.STAGES[st]["title"], sp.AREA_LABEL[a], lab))
journey = {v.split(".", 1)[1]: n for n, mdl, _ in __import__("arch_graph").CHAIN for k, v in sp.JOURNEY_ACTION.items() if k == mdl}
TOP = {"Navigator": "Goals, priorities, Work Objects, decisions and actual value movement", "Strategies": "Actual strategies, choices, programmes and results",
       "Form": "Establish and manage operating structures and resources", "Flow": "Execute Services, Methods, workflows and delivery",
       "Evolve": "Learn, adapt, improve and develop enduring Assets", "Architecture": "Definitions, design, relationships, constraints and enforcement of the entire system"}
rows, unmatched = [], []
for r in v2["rows"]:
    k = bypath.get(r["path"])
    out = {"menu_id": r["menu_id"], "path_28nov": r["path"], "model": r["model"], "status_28nov": r["status"], "record_state_28nov": r["record_state"],
           "definition_state": r["definition_state"], "operational_role_28nov": r["operational_role"]}
    if k is None:
        unmatched.append(r["path"]); out["xmlid"] = None; out["change"] = "NOT_IN_THIS_MODULE"; rows.append(out); continue
    b, a = before[k], after.get(k)
    out["xmlid"] = "synapsys." + k
    out["path_candidate"] = path(after, k) if a else None
    out["action"] = b["action"]
    out["change"] = ("REMOVED" if not a else "REPARENTED" if a["parent"] != b["parent"] else "RESEQUENCED" if a["seq"] != b["seq"] else "UNCHANGED")
    top = out["path_candidate"].split("/")[1] if out["path_candidate"] and "/" in out["path_candidate"] else None
    out["top_menu_purpose"] = TOP.get(top)
    out["operational_doorways"] = door.get(b["action"], [])
    if b["action"] in journey: out["journey_step"] = journey[b["action"]]
    is_verb = r["model"] == "synapsys.verb"
    out["layer"] = "ARCHITECTURE_DEFINITION" if top == "Architecture" else "OPERATION"
    tests = ["LA-01 menu present at candidate path with same action", "LA-02 opens without error at 390/1024/1440 px"]
    if r["model"]:
        tests += ["LA-03 Steward sees records; Collaborator sees only own-Context records (count via own rights)", "LA-04 non-member cannot reach a foreign record by URL/API"]
    if out["operational_doorways"]: tests.append("LA-05 reachable from operational doorway(s): " + "; ".join(out["operational_doorways"]))
    if is_verb: tests.append("LA-06 verb view lives under Architecture/Kinematics; no Form/Flow/Evolve operational menu filters synapsys.verb")
    out["live_acceptance"] = tests
    rows.append(out)
new = []
for k in after:
    if k not in before:
        new.append({"xmlid": "synapsys." + k, "path_candidate": path(after, k), "action": after[k]["action"], "change": "NEW",
                    "operational_doorway": True if k.startswith("menu_stage_") else False,
                    "live_acceptance": ["LA-01 menu present at candidate path", "LA-02 opens without error at 390/1024/1440 px"] +
                                       (["LA-07 stage page shows operating definition, own-rights record states, no verb-design text"] if k.endswith("_overview") else [])})
summary = {"rows_28nov": len(v2["rows"]), "matched": len(v2["rows"]) - len(unmatched), "not_in_this_module": unmatched,
           "changes": {c: sum(1 for r in rows if r["change"] == c) for c in ("UNCHANGED", "RESEQUENCED", "REPARENTED", "REMOVED", "NOT_IN_THIS_MODULE")},
           "new_menus": len(new), "verb_rows_moved_to_architecture": sum(1 for r in rows if r["model"] == "synapsys.verb" and (r.get("path_candidate") or "").startswith("SynapSys/Architecture"))}
doc = {"schema": "synapsys.all61.reconciliation.v3", "supersedes_for_reconciliation": "ALL61_MENU_IMPLEMENTATION_QA_MATRIX_20261128_v2.json (kept immutable)",
       "live_observed": "V20 synapsys 20.0.2.5.1, 61 menus ids 177-237, top-level seq Navigator1 Strategies2 Architecture3 Form4 Flow5 Evolve6 (read 2026-11-30 ~13:40Z, user 5)",
       "candidate": {"branch": "claude/arch-depth-presentation-20261130", "commit": "6b0cf96"}, "summary": summary, "rows": rows, "new_menus": new}
json.dump(doc, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(json.dumps(summary, indent=1))
