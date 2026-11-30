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
RESTRUCTURE_ADDED = {"stage_pages.py", "controllers/stage.py",
                     "separation.py", "controllers/separation.py"}  # design versus records (Phil, 2026-11-30 15:04Z): pure table and one read-only route
STAGE_IMPORT_LINE = "from . import stage\n"
SEPARATION_IMPORT_LINE = "from . import separation\n"
ROWSCOPE_ADDED.add("service_health.py")                                                   # v2: pure Service Health projection (no Odoo import)
# Rebase onto live V20 synapsys 20.0.2.5.1 (2026-11-30, Release 1). Live = 2.4.9 + RC05 v2.1 (2.5.0: Method gate) + CHG-2027-132 (2.5.1: injected-error
# filter). Bytes taken from WM .../CANDIDATES/RC03_RC04_PLAIN_TEXT_20261130/RC05_V2_* and S2_EVIDENCE_20261130/SOURCE_DELTA_..._CHG132_..., hash-verified.
# strip() discounts these ONLY at exactly the rebased bytes, mapping each back to its 2.4.9 hash; any other edit is still caught by the historical guards.
REBASE_ADDED = {"models/p10_gate.py", "tests/test_p10_gate.py", "static/src/injected_error_filter.js"}
REBASE_CHANGED = {  # relpath: (rebased sha256, 2.4.9 sha256)
    "models/__init__.py": ("df19fefcc2a94802bea182b2c98383c10694549c62197d59edd9e9859d6ed757", "86f70f03b00dfb93d05b468628ac9ca90a1d7b9ab47db447568ad374a35e031b"),
    "tests/__init__.py": ("b3588f4938cb5b49f06be129820a224f225887555d862d6061ce64126f42584d", "9831a3d9233db89423d338f7b139386154ab98cec7860f616337bea6944555ff"),
    # live 2.5.1 manifest (5079524c...) with only the version raised to 20.0.2.5.2; D007 sequences the bump against the Collaborator-isolation ACL candidate
    "__manifest__.py": ("ed6bf5953128e162ede99f7b11dae157c2b151f257e23fa9417b7c816ab4e5c1", "d845bc081eed4423ecaa5f91647c868d003a21e5087f0b56a0d11bac2973ba3b"),
}
# Scratch rehearsal of 45bb838 (release lane, 2026-11-30 ~14:14Z) found two Odoo-side tests stale: test_screen_record still expected the stage
# ceiling that Steward decision A removed (88368ea), and test_08 still expected the 20 Nov top bar. Updated to the ruled behaviour; exact bytes only.
REBASE_CHANGED.update({
    "tests/test_screen_record.py": ("90020ab076ab5d5e9a2200954f3a47116c29189ad2299c856bb4c825419dabe9", "309cfb5cb218c1b4edc4e444ec1e9714d7b59ccf34e00a1ec7697848dce07eb8"),
    "tests/test_synapsys.py": ("a05b111bb924c009a086a0db112f0782429580821c4898f05382904d76e5bd24", "64f692155bb41d4bbb5d4793d0198ec7e16a35d5bd71b54917a2f9eb1ca66433"),
})
MANIFEST_SHA = REBASE_CHANGED["__manifest__.py"][0]
LIVE_251_MANIFEST_SHA = "5079524cf7691a4e4716f4a1a7985128aee1b3c2f71594c4de5d114f8e8b1d7f"

def baseline_sha(rel, got):
    """Map a file's current sha256 back through the declared rebase, then the declared row-scope hotfix, to the historical-guard baseline."""
    r, b = REBASE_CHANGED.get(rel, (None, None)); got = b if got == r else got
    h, p = ROWSCOPE_CHANGED.get(rel, (None, None)); return p if got == h else got

def _sha(b): return hashlib.sha256(b).hexdigest()

def strip(now, addon_dir):
    """Return a copy of {relpath: sha256} with the declared overlay removed and controllers/__init__.py restored to its pre-slice bytes."""
    out = {k: v for k, v in now.items() if k not in SLICE_ADDED and k not in ROWSCOPE_ADDED and k not in DECISION_ADDED and k not in RESTRUCTURE_ADDED and k not in REBASE_ADDED}
    for k in list(out):
        out[k] = baseline_sha(k, out[k])
    p = os.path.join(addon_dir, CTRL_INIT)
    raw = open(p, "rb").read().decode("utf-8")
    if raw.endswith(SEPARATION_IMPORT_LINE) and raw.count(SEPARATION_IMPORT_LINE) == 1:  # the separation import is the LAST line, after the stage import
        raw = raw[: -len(SEPARATION_IMPORT_LINE)]
    if raw.endswith(STAGE_IMPORT_LINE) and raw.count(STAGE_IMPORT_LINE) == 1:        # the stage import is the LAST line, after the Master import
        raw = raw[: -len(STAGE_IMPORT_LINE)]
    if raw.endswith(MASTER_IMPORT_LINE) and raw.count(MASTER_IMPORT_LINE) == 1:      # the Master import is the LAST line, after the slice import
        raw = raw[: -len(MASTER_IMPORT_LINE)]
    if raw.endswith(SLICE_IMPORT_LINE) and raw.count(SLICE_IMPORT_LINE) == 1:
        out[CTRL_INIT] = _sha(raw[: -len(SLICE_IMPORT_LINE)].encode("utf-8"))
    return out
