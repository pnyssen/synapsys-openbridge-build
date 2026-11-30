"""Steward decision C, cycle 2 (2026-11-30): ONE shared status register, drawn the same way on every screen. Sources: screen review decision 17
(approved: icon, the same at every level, never colour alone; icon alone at Summary with the word as accessible name; icon plus word at Detail
and Evidence; P/B/V separate) and decision 18 (DRAFT row mappings), SCREEN_REVIEW_DECISIONS_20261130_v5.md. Offline only: no Odoo, no network.
The icon font on the Hostinger V20 build is NOT checked here (UNVERIFIED live)."""
import html, re, unittest

import fakes as F
import pages_all
import decision_a_compat as DC
from fakes import sl, sd, sr, sw, sv

SR = sr.SR
DECLS, META = sd.load_declarations()
CTX_NOUN = DECLS["SCR.CONTEXT.NOUN"]
STEW = {"groups": {"steward"}, "context_ids": set()}
SPAN = re.compile(r'<span class="tg st(?: [a-z]+)?" data-status="([^"]*)" data-icon="([a-z_]+)" title="([^"]*)"( role="img" aria-label="([^"]*)")? style="color:(#[0-9a-f]{6})">'
                  r'<span class="material-symbols-outlined" aria-hidden="true">([a-z_]+)</span>( [^<]*)?</span>')
# decision 18, row for row, as filed (DRAFT). A change to the register must change this table too, on purpose.
DECISION_18 = {"draft": ("edit", "grey"), "pending review": ("schedule", "amber"), "active": ("check_circle", "green"), "established": ("verified", "green"),
               "suspended": ("pause_circle", "red"), "hold": ("block", "red"), "ruled": ("lock", "dark blue"), "candidate": ("radio_button_unchecked", "grey"),
               "proposal": ("flag", "blue"), "unsourced": ("help", "amber"), "not yet evidenced": ("hourglass_empty", "grey")}


def proj(decl, depth):
    ev, idx, _ = sw.collect_evidence(F.Env([F.STEW]))
    return sd.project(decl, F.REG, depth, STEW, ev, idx, "1", sw.DEFAULT_ROLE_MAX_DEPTH, None)


def lum(hexc):
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class C1_TheRegister(unittest.TestCase):
    def test_register_is_decision_18_row_for_row_and_marked_draft(self):
        self.assertEqual(SR.REGISTER, DECISION_18)
        self.assertEqual(SR.REGISTER_STATE, "DRAFT")
        self.assertEqual(SR.check_register(), [])

    def test_never_colour_alone_every_status_has_its_own_shape(self):
        icons = [i for i, _ in SR.REGISTER.values()]
        self.assertEqual(len(set(icons)), len(icons))

    def test_red_only_for_stopped_states_and_no_icon_outside_the_bundle(self):
        self.assertEqual({w for w, (_, c) in SR.REGISTER.items() if c == "red"}, {"suspended", "hold"})
        self.assertFalse({i for i, _ in SR.REGISTER.values()} & set(SR.NOT_IN_BUNDLE))

    def test_check_register_catches_a_bad_row(self):
        saved = dict(SR.REGISTER)
        try:
            SR.REGISTER["proposal"] = ("lock", "red")
            probs = SR.check_register()
            self.assertIn("two statuses share one icon shape", probs)
            self.assertIn("proposal: red is reserved for stopped states", probs)
            SR.REGISTER["proposal"] = ("task_alt", "purple")
            probs = SR.check_register()
            self.assertTrue(any("not in the bundled set" in p for p in probs) and any("unknown colour" in p for p in probs), probs)
        finally:
            SR.REGISTER.clear(); SR.REGISTER.update(saved)
        self.assertEqual(SR.check_register(), [])

    def test_lookup_is_case_and_spacing_blind_and_never_guesses(self):
        self.assertEqual(SR.lookup("RULED"), ("lock", "#1d3a6e", "RULED"))
        self.assertEqual(SR.lookup("Pending_Review")[0], "schedule")
        self.assertEqual(SR.lookup("  not   yet evidenced ")[0], "hourglass_empty")
        for w in ("OPEN", "PASS", "CATALOGUE RECORD FOUND", "NO OPERATING SOURCE: HOLD", "", None, "rule", "holds"):
            self.assertIsNone(SR.lookup(w), w)

    def test_every_colour_reads_against_the_chip_background(self):
        # Detail and Evidence show the word in the register colour: WCAG AA text contrast (4.5:1) on the chip, and on the HOLD chip for the reds
        for w, (_, c) in SR.REGISTER.items():
            self.assertGreaterEqual(contrast(SR.COLOURS[c], "#f0f4ff"), 4.5, (w, c))
        for w in ("hold", "suspended"):
            self.assertGreaterEqual(contrast(SR.COLOURS[SR.REGISTER[w][1]], "#fff4e5"), 4.5, w)


class C2_OnePresentation(unittest.TestCase):
    def test_summary_is_icon_alone_with_the_word_as_accessible_name(self):
        h = sr._status("RULED", "enable")
        m = SPAN.fullmatch(h)
        self.assertTrue(m, h)
        self.assertEqual((m.group(1), m.group(2), m.group(3), m.group(5), m.group(7), m.group(8)), ("RULED", "lock", "RULED", "RULED", "lock", None))

    def test_detail_and_evidence_are_icon_plus_word(self):
        for d in ("enhance", "enrich", None):
            m = SPAN.fullmatch(sr._status("PROPOSAL", d))
            self.assertTrue(m, d)
            self.assertEqual((m.group(4), m.group(8)), (None, " PROPOSAL"), d)

    def test_an_unregistered_word_keeps_the_plain_pill_unchanged(self):
        for w, cls in (("OPEN", ""), ("CATALOGUE RECORD FOUND", "req"), ('<b onclick="x">', "")):
            self.assertEqual(sr._status(w, "enable", cls), sr._pill(w, cls))
        self.assertNotIn("<b", sr._status('<b onclick="x">', "enable"))

    def test_hold_keeps_its_hold_class(self):
        self.assertIn('class="tg st hold"', sr._status("HOLD", "enrich", "hold"))

    def test_undo_returns_exactly_the_old_pill(self):
        for w in list(SR.REGISTER) + ["RULED", "Not yet evidenced"]:
            for d in ("enable", "enrich"):
                for cls in ("", "hold"):
                    self.assertEqual(DC.undo_status(sr._status(w, d, cls)), sr._pill(SR.lookup(w)[2], cls), (w, d, cls))


class C3_AcrossEveryScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = pages_all.all_pages(sd, sw, sv, DECLS)

    def test_all_46_screens_draw_status_through_the_register_only(self):
        self.assertEqual(len(self.pages), 46)
        seen = {}
        for sid, ds in self.pages.items():
            for d, h in ds.items():
                body = re.sub(r"<style>.*?</style>", "", h, flags=re.S)
                for m in SPAN.finditer(body):
                    word, icon, colour = m.group(1), m.group(2), m.group(6)
                    self.assertEqual(SR.lookup(word)[:2], (icon, colour), (sid, d, word))
                    self.assertEqual(m.group(7), icon)
                    seen.setdefault(SR.key(word), set()).add(icon)
                    self.assertEqual(m.group(4) is not None, d == "enable", (sid, d, word))   # role="img" + aria-label only where the word is not shown
                    self.assertEqual(m.group(8) is None, d == "enable", (sid, d, word))
                # no registered word is left as a bare old-style pill
                for pill in re.findall(r'<span class="tg(?: [a-z]+)?">([^<]*)</span>', body):
                    self.assertIsNone(SR.lookup(html.unescape(pill)), (sid, d, pill))
        self.assertTrue(all(len(v) == 1 for v in seen.values()), seen)          # the same word is the same icon on every screen and depth
        self.assertTrue({"ruled", "proposal", "hold"} <= set(seen), sorted(seen))

    def test_frame_differs_across_depths_only_by_the_shown_word(self):
        hs = {d: sr.render_screen(proj(CTX_NOUN, d)) for d in sl.DEPTHS}
        trust = {d: re.search(r'<p class="tl" data-slot="trust">.*?</p>', hs[d], re.S).group(0) for d in sl.DEPTHS}
        self.assertNotEqual(trust["enable"], trust["enhance"])
        self.assertEqual(trust["enhance"], trust["enrich"])
        self.assertEqual(DC.undo_status(trust["enable"]), DC.undo_status(trust["enhance"]))

    def test_ppv_letters_never_pass_through_the_register(self):
        for sid, ds in self.pages.items():
            h = ds.get("enrich", "")
            for tag in re.findall(r"<span[^>]*data-ppv=[^>]*>", h):
                self.assertNotIn("data-status", tag, sid)
                self.assertNotIn("material-symbols", tag, sid)
        for k in ("p", "b", "v", "proposed", "backed", "verified"):
            self.assertNotIn(k, SR.REGISTER)

    def test_status_is_not_an_input_to_ppv(self):
        import inspect
        self.assertEqual(list(inspect.signature(sd.part_ppv).parameters), ["evidence", "chips"])

    def test_the_renderer_never_rederives_the_letter_from_status(self):
        o = proj(CTX_NOUN, "enrich")
        before = [r.get("ppv") for r in o["enrich"]["rows"]]
        for st in ("RULED", "DRAFT", "HOLD", "OPEN"):
            o2 = proj(CTX_NOUN, "enrich")
            for r in o2["enrich"]["rows"]:
                r["status"] = st
            self.assertEqual([r.get("ppv") for r in o2["enrich"]["rows"]], before, st)
            self.assertIn('data-ppv="', sr.render_screen(o2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
