"""Screen purpose matrix v5 (Hub overnight delta 20261201, Priority 1): every SynapSys menu that opens an action, keyed by stable xmlid, labelled
DEFINITION / OPERATION / KINEMATIC / LEGITIMATE_SHARED_VIEW / DUPLICATE / GAP with evidence, corrective action and regression.

Same lineage as ALL61_RECONCILIATION_MATRIX_20261130_v4.json (its 28 Nov menu id is carried where the xmlid matches); not a new register.
Source: this branch's addon view XML (candidate, NOT the installed 2.5.3 + HF1 tree: rebase pending). Read-only; writes one JSON file.
Rules are mechanical except the rows in JUDGEMENT, each of which states its reason; a reviewer can disagree row by row.

  python review/all61/build_screen_purpose_v5.py            # writes the JSON next to this file
  python review/all61/build_screen_purpose_v5.py --check    # exit 1 if the file on disk differs from a fresh build"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import live_screen_sweep as LS

OUT = os.path.join(HERE, "ALL61_SCREEN_PURPOSE_MATRIX_20261201_v5.json")
V4 = os.path.join(HERE, "ALL61_RECONCILIATION_MATRIX_20261130_v4.json")
LABELS = ("DEFINITION", "OPERATION", "KINEMATIC", "LEGITIMATE_SHARED_VIEW", "DUPLICATE", "GAP")

# Judgement rows: (label, evidence, corrective, status). status OPEN = corrective not yet built; DONE = built on this branch.
JUDGEMENT = {
    "menu_m_links": ("DEFINITION", "BEFORE (DUPLICATE): Architecture > Value > Benefit–Asset links opened bound synapsys.action_links, design panel "
                     "over records, and Evolve > Assets > Benefit–Asset links listed the same model, domain and context. AFTER: the Architecture menu "
                     "(same xmlid, original id 220) opens a design-only page (separation.REGISTERS); records only under Evolve > Assets.",
                     "Done: design-only page; records link points to action_op_links.", "DONE"),
    "menu_arch_valuations": ("OPERATION", "BEFORE (GAP): Architecture > Value > Valuations and attribution was the only menu for synapsys.valuation "
                             "records. AFTER: same xmlid moved to Evolve > Assets, and listed on the Evolve page.",
                             "Done: moved. Open: Architecture has no valuation design page yet (no bound screen declares one).", "DONE"),
    "menu_arch_vkf": ("LEGITIMATE_SHARED_VIEW", "Shares synapsys.context with Form > Purpose > Contexts but with its own V/K/F list and form views. BEFORE (GAP): Architecture > Value > Value / Kinematics / Fractal by Context was a per-Context operating read-out "
                      "of synapsys.context under Architecture. AFTER: same xmlid moved to Evolve > Purpose, and listed on the Evolve page.",
                      "Done: moved.", "DONE"),
    "menu_stage_evolve_strategy_fractal_records": ("OPERATION", "BEFORE (DUPLICATE): Architecture > Fractals > Fractal evidence (action_vkf_fractal, "
                      "grouped by Context, not in the original 61) and Evolve > Strategy > Fractal records listed the same synapsys.fractal rows. "
                      "AFTER: Fractal evidence menu removed; Fractal records opens action_vkf_fractal (grouped by Context).",
                      "Done: one records menu. Fractal design stays Architecture > Fractals > Fractal (noun).", "DONE"),
    "menu_m_admits": ("GAP", "Architecture > Mesh > Door receipts lists synapsys_mesh admit receipts: operating evidence, not definitions; "
                      "no operating menu shows them.", "Move to Flow > Assets (evidence) or Navigator > KDA; owner of synapsys_mesh decides.",
                      "OPEN"),
    "menu_m_measures": ("DEFINITION", "Architecture > Value > Measures lists synapsys_mesh measure definitions (what is measured and how).",
                        "None. Verify on scratch that rows are definitions, not readings.", "OPEN-VERIFY"),
    "menu_nav_decisions": ("LEGITIMATE_SHARED_VIEW", "Navigator > KDA: Gate decisions lists synapsys.gate.decision; Architecture > Workflow is "
                           "design-only and points here. BEFORE: action_op_workflow_gates was a second action on the same model, domain and "
                           "context, with no menu (action-level duplicate). AFTER: retired; SCR.WORKFLOW.NOUN's records link reuses "
                           "action_gate_decisions (separation.REUSED).",
                           "Done: one operating action for Gate decisions.", "DONE"),
    "menu_stage_evolve_strategy_learning_evolve_fractals": ("LEGITIMATE_SHARED_VIEW", "Learning (Evolve fractals) is synapsys.fractal filtered to "
                                            "ffe_position = evolve; Fractal records is the unfiltered list. Different purpose, one model.",
                                            "None.", "DONE"),
}
DEF_MODELS = {"synapsys_mesh.action_mesh_registry", "synapsys_mesh.action_mesh_entries", "synapsys_mesh.action_mesh_clusters"}


def build():
    menus, recs = LS._load()
    v4 = {r["xmlid"]: r for r in json.load(open(V4, encoding="utf-8"))["rows"]}
    rows = []
    for s in LS.plan():
        k = s["menu"].split(".", 1)[1]
        a = s["action"].split(".", 1)[1] if s["action"].startswith("synapsys.") else None
        model, f = recs.get(a, (None, {})) if a else (None, {})
        target = f.get("res_model") or f.get("tag") or ""
        if k in JUDGEMENT:
            label, ev, fix, st = JUDGEMENT[k]
        elif " > Kinematics > " in s["path"] + " > ":
            label, ev, fix, st = "KINEMATIC", "Under Architecture > Kinematics: the nine actions and the 27 verbs (governing actions, not data).", "None.", "DONE"
        elif s["kind"] in ("design", "stagedef"):
            label, ev, fix, st = "DEFINITION", "Design-only client action (%s): definition, format and relationships; no records." % s["tag"], "None.", "DONE"
        elif s["action"] in DEF_MODELS:
            label, ev, fix, st = "DEFINITION", "Mesh registry of architecture elements (%s)." % s["action"], "None. Verify on scratch.", "OPEN-VERIFY"
        elif s["kind"] in ("records", "stage", "lens"):
            label, ev, fix, st = "OPERATION", "%s: %s (%s)." % (s["kind"], target, s["action"]), "None.", "DONE"
        elif s["path"].startswith("SynapSys > Architecture"):
            label, ev, fix, st = "DEFINITION", "Architecture navigation page (%s)." % (target or s["action"]), "None.", "DONE"
        else:
            label, ev, fix, st = "OPERATION", "Operating screen %s (%s)." % (target or "", s["action"]), "None.", "DONE"
        old = v4.get(s["menu"], {})
        rows.append({"xmlid": s["menu"], "menu_id_28nov": old.get("menu_id"), "path": s["path"], "action": s["action"], "kind": s["kind"],
                     "target": target, "label": label, "evidence": ev, "corrective": fix, "corrective_status": st,
                     "regression": "tools/live_screen_sweep.py (kind %s) + tests/test_live_sweep_plan.py" % s["kind"]})
    by = {l: sum(1 for r in rows if r["label"] == l) for l in LABELS}
    return {"schema": "synapsys.screen_purpose.v5", "lineage": "ALL61_RECONCILIATION_MATRIX_20261130_v4.json",
            "source": "branch claude/arch-depth-presentation-20261130 view XML (candidate; installed 2.5.3 + HF1 not yet in git)",
            "screens": len(rows), "by_label": by, "open_correctives": sorted(r["xmlid"] for r in rows if r["corrective_status"].startswith("OPEN")),
            "removed_menus": [{"xmlid": "synapsys.menu_arch_fractal_evidence", "menu_id_28nov": None, "reason": "duplicate of Evolve > Strategy > Fractal records"}],
            "rows": rows}


def main(argv):
    m = build(); txt = json.dumps(m, indent=1, ensure_ascii=False) + "\n"
    if "--check" in argv:
        return 0 if os.path.exists(OUT) and open(OUT, encoding="utf-8").read() == txt else 1
    open(OUT, "w", encoding="utf-8").write(txt)
    print(json.dumps({k: m[k] for k in ("screens", "by_label", "open_correctives")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
