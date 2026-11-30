"""The ONE declared overlay of the read-only Context->Strategy->Service slice on the RC06 tree. The historical file-level guards (rc06f/g/h manifests)
stay strict about everything else: they call strip() so that exactly these additions, and exactly one import line, are discounted - nothing more."""
import hashlib, os
SLICE_ADDED = {"arch_graph.py", "arch_slice.py", "controllers/arch_slice.py", "data/arch_slice_acceptance.json",
               # Master Architecture builder (source-only, RC01): pure module, read-only controller, versioned definition file
               "arch_master.py", "controllers/arch_master.py", "data/arch_master_definition.json",
               # Master Architecture interface (source-only, RC02): pure views and renderer, client action files (NOT in the manifest assets), unreleased candidates
               "arch_master_views.py", "master_render.py", "static/src/master/master_nav.js", "static/src/master/master.js", "static/src/master/master.xml",
               "candidates/synapsys_master_menu_candidate.xml", "candidates/MASTER_RELEASE_DELTA.md",
               # RC03: drill-down, context builder (fail-closed probes), existing role definitions
               "arch_master_drill.py", "arch_master_ctx.py", "data/arch_master_roles.json", "candidates/MASTER_MANIFEST_DELTA.patch"}
SLICE_IMPORT_LINE = "from . import arch_slice\n"
MASTER_IMPORT_LINE = "from . import arch_master\n"
CTRL_INIT = "controllers/__init__.py"
# Wave 1 row-scope hotfix parity overlay (declared; installed-dev hotfix brought into source). strip() discounts it ONLY while each file still has exactly
# the installed-hotfix bytes, mapping it back to its pre-hotfix hash; any other edit to these files is still caught by the historical guards.
ROWSCOPE_ADDED = {"tests/test_context_row_scope.py"}
ROWSCOPE_CHANGED = {  # relpath: (installed hotfix sha256, pre-hotfix sha256)
    "security/ir.access.csv": ("937eb38846cc3cf42d9338e23bcec07741589de37b8270b1f24304794d74be2a", "2da94277b2601f5c1af8f95b255c152eda5db720b4d061897ac577195d0d50f8"),
    "models/work.py": ("12ce345d340ee5894d1553be277c48a3dbd3b18ed9369966c78b7264789e1afa", "c44628751187be429e1087965199250e8460def0502dd46db56c593989489589"),
    "tests/__init__.py": ("9831a3d9233db89423d338f7b139386154ab98cec7860f616337bea6944555ff", "e306074a66839477ddfbb4b5d79d0c10ca4ca02eebfb575ef94df2bd2bae0350"),
}

ROWSCOPE_CHANGED.update({  # SB-02 source correction (declared): shared lens inheritance + own-rights actor Context ids + native SB-02 binding; same rule as above
    "lens_contract.py": ("ec6557ec203f5ea423f6fba3882a52c92401cc1f408629cb34aa76ba47ebbd05", "c101592a687bfefcb55f0c94b1eb12826ef6edf1d3ecc69e0e662aa873d91600"),
    "scaffold_wire.py": ("b8f3dd01ef3bbf0322aa7a82151f464765f46e477bcf6289e6b1382ecdada25d", "f6a64c5012c66ca38547479fa8e9e91753a6e89198efd7a30f7f041c353347a5"),
    "models/synapsys.py": ("909e55c0289ddd4890f23cb07cb960399d69d510972e2724762b044e30446456", "2b64d40f51ff5fb03ee07ba166aa496dadf3937d7a6823c4c8f0c9fcb9a66085"),  # v2: return_acceptance_schema added to _compute_health depends
})
DECISION_ADDED = {"status_register.py", "progress_projection.py"}  # Steward decisions C and B, cycle 2 (2026-11-30): shared status register; Progress projection. Pure, no Odoo import
# Form / Flow / Evolve restructure (Phil, 2026-11-30 13:12Z): pure stage-page module, its read-only route, and one import line (last line)
RESTRUCTURE_ADDED = {"stage_pages.py", "controllers/stage.py"}
STAGE_IMPORT_LINE = "from . import stage\n"
ROWSCOPE_ADDED.add("service_health.py")                                                   # v2: pure Service Health projection (no Odoo import)

def _sha(b): return hashlib.sha256(b).hexdigest()

def strip(now, addon_dir):
    """Return a copy of {relpath: sha256} with the declared overlay removed and controllers/__init__.py restored to its pre-slice bytes."""
    out = {k: v for k, v in now.items() if k not in SLICE_ADDED and k not in ROWSCOPE_ADDED and k not in DECISION_ADDED and k not in RESTRUCTURE_ADDED}
    for k, (hot, pre) in ROWSCOPE_CHANGED.items():
        if out.get(k) == hot:
            out[k] = pre
    p = os.path.join(addon_dir, CTRL_INIT)
    raw = open(p, "rb").read().decode("utf-8")
    if raw.endswith(STAGE_IMPORT_LINE) and raw.count(STAGE_IMPORT_LINE) == 1:        # the stage import is the LAST line, after the Master import
        raw = raw[: -len(STAGE_IMPORT_LINE)]
    if raw.endswith(MASTER_IMPORT_LINE) and raw.count(MASTER_IMPORT_LINE) == 1:      # the Master import is the LAST line, after the slice import
        raw = raw[: -len(MASTER_IMPORT_LINE)]
    if raw.endswith(SLICE_IMPORT_LINE) and raw.count(SLICE_IMPORT_LINE) == 1:
        out[CTRL_INIT] = _sha(raw[: -len(SLICE_IMPORT_LINE)].encode("utf-8"))
    return out
