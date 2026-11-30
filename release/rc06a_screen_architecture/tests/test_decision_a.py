"""Steward design decisions A and C (2026-11-30), offline tests on the common screen pattern: Context, Service and Asset first, then every
declared screen. A: presentation depth (Summary / Detail / Evidence) is separate from the Kinematic stage (Enable / Enhance / Enrich); the stage
never limits depth, the role and the Context access rules still do. C: each Evidence part carries a P/B/V letter derived from evidence, never
from lifecycle or registry status. Offline only: no Odoo, no network, no writes."""
import copy, html, re, unittest

import fakes as F
import fakes_core as F0
import pages_all
from fakes import sl, sd, sr, sw, sv

DECLS, META = sd.load_declarations()
CTX_NOUN, CTX_REC, ASSET_REC, SVC = (DECLS[k] for k in ("SCR.CONTEXT.NOUN", "SCR.CONTEXT.RECORD", "SCR.ASSET.RECORD", "SCR.SERVICE.NOUN"))
ROLE_MAX = sw.DEFAULT_ROLE_MAX_DEPTH
STEW = {"groups": {"steward"}, "context_ids": set()}
CLIENT = {"groups": {"client"}, "context_ids": set()}
NOBODY = {"groups": set(), "context_ids": set()}


def proj(decl, depth, actor=STEW, record=None, reg=None, role_max=ROLE_MAX):
    ev, idx, _ = sw.collect_evidence(F.Env([F.STEW]))
    return sd.project(decl, reg or F.REG, depth, actor, ev, idx, "1", role_max, record)


def text(h):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", h, flags=re.S)))).strip()


def rec(kind, name="Fixture", neighbour=None):
    return {"model": "x", "id": 1, "name": name, "kind": kind, "neighbour_kind": neighbour}


FIRST = [(CTX_REC, rec("K-1")), (CTX_REC, rec("K-6")), (CTX_REC, rec(None)), (ASSET_REC, rec(None, "A1", "K-12")), (SVC, None), (CTX_NOUN, None)]


class A1_StageNeverLimitsDepth(unittest.TestCase):
    def test_the_held_rule_from_sb02_now_holds(self):
        self.assertEqual(sd.resolve_depth("record", "enrich", stage="enable", role_effective="enrich"), ("enrich", False, None))

    def test_context_service_and_asset_serve_every_depth_at_every_stage(self):
        for decl, r in FIRST:
            for d in sl.DEPTHS:
                o = proj(decl, d, record=r)
                self.assertEqual((o["result"], o["depth_effective"], o["depth_clamped"], o["clamp_reason"]), ("OK", d, False, None), (decl["id"], d))
                self.assertNotIn("not_applicable", o)
                self.assertEqual(o["slots"], sd._slots_for(d))

    def test_every_declared_screen_at_every_depth_has_no_stage_clamp(self):
        pages = pages_all.all_pages(sd, sw, sv, DECLS)
        self.assertEqual(len(pages), 46)
        for sid, ds in pages.items():
            for d, h in ds.items():
                self.assertIn('data-depth="%s"' % d, h, (sid, d))
                self.assertNotIn("Not applicable for this kind", h, (sid, d))
                self.assertNotIn('data-slot="not_applicable"', h, (sid, d))

    def test_no_stage_value_can_produce_a_stage_clamp_reason(self):
        for st in ("enable", "enhance", "enrich", "not bound", None, "garbage"):
            for t in sd.SCREEN_TYPES:
                for d in sl.DEPTHS:
                    self.assertNotEqual(sd.resolve_depth(t, d, st, d)[2], "stage")


class A2_RoleAndContextControlsStillHold(unittest.TestCase):
    def test_client_role_still_capped_and_told_why_on_context_service_and_asset(self):
        for decl, r in FIRST:
            o = proj(decl, "enrich", actor=CLIENT, record=r, role_max=None)  # scaffold_lens role table, as test_screen_arch does
            self.assertEqual((o["depth_effective"], o["depth_clamped"], o["clamp_reason"]), ("enhance", True, "role"), decl["id"])
            self.assertNotIn("enrich", o)
            self.assertIn("Your role limits the depth to Detail.", sr.render_screen(o))

    def test_no_recognised_role_is_refused(self):
        for decl, r in FIRST:
            self.assertEqual(proj(decl, "enable", actor=NOBODY, record=r)["reason"], "NO_RECOGNISED_ROLE")

    def test_unknown_depth_is_refused_not_coerced(self):
        for decl, r in FIRST:
            self.assertEqual(proj(decl, "deep", record=r)["reason"], "UNKNOWN_DEPTH")
        with self.assertRaises(ValueError):
            sd.resolve_depth("record", "Summary")  # the label is display text, never an accepted depth key

    def test_record_read_right_and_role_still_gate_the_record_path(self):
        ok = F.Row(5, name="N", kind="K-1")
        env = lambda **kw: F.Env([F.STEW], records={"synapsys.context": [ok], "synapsys.asset": []}, **kw)
        self.assertEqual(sw.screen_record(env(ra_models=["synapsys.context"]), "SCR.CONTEXT.RECORD", 5, "enrich")["reason"], "NO_RECORD_READ_RIGHT")
        self.assertEqual(sw.screen_record(F.Env([], records={"synapsys.context": [ok]}), "SCR.CONTEXT.RECORD", 5, "enrich")["reason"], "NO_RECOGNISED_ROLE")
        o = sw.screen_record(env(), "SCR.CONTEXT.RECORD", 5, "enrich")
        self.assertEqual((o["result"], o["depth_effective"], o["stage"], o["writes"]), ("OK", "enrich", "enable", 0))


class A3_LabelsAreSeparate(unittest.TestCase):
    def test_depth_reads_summary_detail_evidence_and_stage_keeps_its_names(self):
        for decl, r in FIRST:
            for d in sl.DEPTHS:
                o = proj(decl, d, record=r)
                self.assertEqual(o["depth_label"], {"enable": "Summary", "enhance": "Detail", "enrich": "Evidence"}[d])
                h = sr.render_screen(o)
                dp = re.findall(r'data-label="depth">(.*?)<', h)
                st = re.findall(r'data-label="stage">(.*?)<', h)
                self.assertEqual(dp, ["Depth: " + o["depth_label"]])
                self.assertEqual(len(st), 1)  # the stage appears once, in the header beside the depth
                self.assertNotRegex(st[0], r"Summary|Detail|Evidence")
                self.assertNotRegex(dp[0], r"Enable|Enhance|Enrich")

    def test_the_depth_control_buttons_use_the_new_labels_with_the_same_keys(self):
        h = sr.detail_control("enhance")
        self.assertEqual(re.findall(r'data-mode="(\w+)" aria-pressed="(\w+)">(\w+)<', h),
                         [("enable", "false", "Summary"), ("enhance", "true", "Detail"), ("enrich", "false", "Evidence")])

    def test_record_with_no_kind_says_kind_not_set(self):
        h = sr.render_screen(proj(CTX_REC, "enable", record=rec(None)))
        self.assertIn("Stage: kind not set", text(h))
        self.assertNotIn("has no resolved kind", text(h))

    def test_shape_default_opens_records_at_their_stage_and_others_at_summary(self):
        self.assertEqual([proj(CTX_REC, "enable", record=rec(k))["depth_default"] for k in ("K-1", "K-6", "K-12", None)], ["enable", "enhance", "enrich", "enable"])
        self.assertEqual(proj(ASSET_REC, "enable", record=rec(None, "A", "K-12"))["depth_default"], "enable")
        self.assertEqual(proj(SVC, "enrich")["depth_default"], "enable")


class C1_PpvIsEvidenceDerived(unittest.TestCase):
    def test_the_mapping(self):
        self.assertEqual(sd.part_ppv([{"sha256": "ab"}], [])[0], "V")
        self.assertEqual(sd.part_ppv([{"sha256": "ab"}], [{"name": "x"}])[0], "V")
        self.assertEqual(sd.part_ppv([{"sha256": ""}], [{"name": "x"}])[0], "B")
        self.assertEqual(sd.part_ppv([], [{"name": "x"}])[0], "B")
        self.assertEqual(sd.part_ppv([], []), ("P", "Proposed: not yet evidenced"))
        self.assertEqual(sd.part_ppv(None, None)[0], "P")

    def test_every_evidence_row_on_context_service_and_asset_carries_a_letter_and_words(self):
        for decl, r in FIRST:
            o = proj(decl, "enrich", record=r)
            for row in o["enrich"]["rows"]:
                self.assertIn(row["ppv"], ("P", "B", "V"))
                self.assertTrue(row["ppv_words"].startswith({"P": "Proposed", "B": "Backed", "V": "Verified"}[row["ppv"]]))
                self.assertEqual((row["ppv"], row["ppv_words"]), sd.part_ppv(row["evidence"], row["chips"]))
            h = sr.render_screen(o)
            found = re.findall(r'data-ppv="([PBV])" title="([^"]+)">([PBV])<', h)
            self.assertEqual([f[0] for f in found], [r["ppv"] for r in o["enrich"]["rows"]])
            for letter, words, shown in found:
                self.assertEqual(letter, shown)  # the letter itself is visible text, never colour alone
                self.assertTrue(html.unescape(words).startswith({"P": "Proposed", "B": "Backed", "V": "Verified"}[letter]))
            self.assertEqual(h.count('data-slot-note="ppv"'), 1)  # the words for every letter, once, under the table
            self.assertIn("never from status or lifecycle", text(h))

    def test_status_and_lifecycle_never_move_the_letter(self):
        base = proj(CTX_NOUN, "enrich")
        reg = copy.deepcopy(F.REG)
        for el in reg.get("elements") or []:
            el["status"] = "PROPOSAL" if el.get("status") == "RULED" else "RULED"
            el["lifecycle"] = "retired"
        flipped = proj(CTX_NOUN, "enrich", reg=reg)
        self.assertNotEqual([r.get("status") for r in base["enrich"]["rows"]], [r.get("status") for r in flipped["enrich"]["rows"]])
        self.assertEqual([r["ppv"] for r in base["enrich"]["rows"]], [r["ppv"] for r in flipped["enrich"]["rows"]])

    def test_ppv_code_reads_no_status_or_lifecycle(self):
        import inspect
        src = inspect.getsource(sd.part_ppv)
        body = src.split('"""')[2] if src.count('"""') >= 2 else src
        for word in ("status", "lifecycle", "stage", "RULED"):
            self.assertNotIn(word, body)

    def test_an_empty_part_says_not_yet_evidenced(self):
        reg0 = copy.deepcopy(F.REG)
        for el in reg0["elements"]:
            if el["id"] == "N.CAPABILITY":
                el["definition_source"] = ""
        o = proj(CTX_NOUN, "enrich", reg=reg0)
        empty = [r for r in o["enrich"]["rows"] if not r["chips"]]
        self.assertTrue(empty)  # the fixture really has an empty part
        h = sr.render_screen(o)
        self.assertIn("Not yet evidenced", text(h)); self.assertNotIn("None recorded", text(h))
        self.assertTrue(all(r["ppv"] == "P" for r in empty))


class N1_NothingIsWritten(unittest.TestCase):
    def test_models_declare_zero_writes_and_presentation_only(self):
        for decl, r in FIRST:
            for d in sl.DEPTHS:
                o = proj(decl, d, record=r)
                self.assertEqual(o["writes"], 0)
                self.assertIn("changes no data, kind, PPV, approval or right", sr.render_screen(o))


if __name__ == "__main__":
    unittest.main()
