"""Release 1 rebase onto live V20 synapsys 20.0.2.5.1 (2026-11-30). The declared overlay in slice_overlay discounts the rebased files from the historical
guards ONLY at exactly these bytes; this file pins those bytes, so no edit to the live Method gate, its tests or the error filter can hide behind it."""
import ast, hashlib, os, tempfile, shutil, unittest
import slice_overlay as O
HERE = os.path.dirname(os.path.abspath(__file__)); ADDON = os.path.join(HERE, "..", "addon", "synapsys")
PINS = {  # sha256 of the live-installed bytes, from WM RC05_V2_* (RC05 v2.1, 2.5.0) and SOURCE_DELTA_..._CHG132 (2.5.1)
    "models/p10_gate.py": "4e3f02f32ff825a250b234572d3762705ee34d5eb76c65f232be6ad82bb80dd8",
    "tests/test_p10_gate.py": "608a10cee2614ca75aeeb2a94f14a2a573ad26fa79c86cc003c980621bcaae67",
    "static/src/injected_error_filter.js": "5dc78a1b5339497eb0013c839f1fcae70ea4eb3908017c7937bc47e9e103d4da",
    "models/__init__.py": "df19fefcc2a94802bea182b2c98383c10694549c62197d59edd9e9859d6ed757",
    "tests/__init__.py": "b3588f4938cb5b49f06be129820a224f225887555d862d6061ce64126f42584d",
    # stale Odoo tests corrected after the scratch rehearsal of 45bb838 (decision A; six-menu tree)
    "tests/test_screen_record.py": "90020ab076ab5d5e9a2200954f3a47116c29189ad2299c856bb4c825419dabe9",
    "tests/test_synapsys.py": "a05b111bb924c009a086a0db112f0782429580821c4898f05382904d76e5bd24",
}
def sha(b): return hashlib.sha256(b).hexdigest()
def rd(rel): return open(os.path.join(ADDON, rel), "rb").read()


class Rebase251(unittest.TestCase):
    def test_rebased_files_are_exactly_the_live_bytes(self):
        for rel, want in PINS.items(): self.assertEqual(sha(rd(rel)), want, rel)
        self.assertEqual(set(PINS), O.REBASE_ADDED | (set(O.REBASE_CHANGED) - {"__manifest__.py"}))

    def test_manifest_is_live_251_with_only_the_version_raised(self):
        man = rd("__manifest__.py")
        self.assertEqual(sha(man), O.MANIFEST_SHA)
        self.assertEqual(sha(man.replace(b"'20.0.2.6.0'", b"'20.0.2.5.3'")), O.LIVE253_MANIFEST_SHA)   # Release 2 = live 2.5.3 bytes, version only
        self.assertEqual(sha(man.replace(b"'20.0.2.6.0'", b"'20.0.2.5.1'")), O.LIVE_251_MANIFEST_SHA)   # live 2.5.3 = 2.5.1 bytes, version only
        self.assertEqual(sha(man.replace(b"'20.0.2.6.0'", b"'20.0.2.5.2'")), O.PRE253_MANIFEST_SHA)
        d = ast.literal_eval(man.decode())
        self.assertEqual(d["version"], "20.0.2.6.0")   # Release 2 bump above live 2.5.3 (D007 condition 3)
        self.assertEqual(d["assets"]["web.assets_backend"][0], "synapsys/static/src/injected_error_filter.js")   # the filter loads first, as live

    def test_method_gate_is_imported_last_in_models(self):
        self.assertTrue(rd("models/__init__.py").decode().endswith("from . import p10_gate\n"))

    def test_overlay_does_not_discount_an_edited_rebased_file(self):
        tmp = tempfile.mkdtemp()
        try:
            for rel in ("controllers/__init__.py",):
                os.makedirs(os.path.join(tmp, os.path.dirname(rel)), exist_ok=True); shutil.copy(os.path.join(ADDON, rel), os.path.join(tmp, rel))
            for rel, (cur, base) in O.REBASE_CHANGED.items():
                hot, pre = O.ROWSCOPE_CHANGED.get(rel, (None, None))                    # tests/__init__.py chains on to the row-scope hotfix baseline
                self.assertEqual(O.strip({rel: cur}, tmp)[rel], pre if base == hot else base, rel)
                self.assertEqual(O.strip({rel: "0" * 64}, tmp)[rel], "0" * 64, rel)   # any other bytes pass through to the historical guard
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
