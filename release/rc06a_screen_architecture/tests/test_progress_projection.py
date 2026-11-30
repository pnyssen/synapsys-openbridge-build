"""Steward decision B, cycle 2 (2026-11-30): Progress as a contextual projection with Work and Benefit indicators, plus the three journey scripts
(sparse, rich, cross-Context) run offline over the shared status register and the Progress projection. Offline only: no Odoo, no network, no writes.
SB-02 limits apply: these journeys use fixture Contexts, not live rows; the A3/A4 link journeys stay deferred by ruling R3."""
import ast, html, os, re, unittest

import fakes as F  # puts the addon on sys.path
import progress_projection as P
import status_register as SR
from fakes import sr

E = html.escape
SPARSE = {"id": 7, "outcome_count": 0, "benefit_count": 0, "asset_count": 0, "qualified_asset_count": 0}
RICH = {"id": 1, "outcome_count": 4, "benefit_count": 9, "asset_count": 3, "qualified_asset_count": 1}
RICH_WO = [{"context_id": 1, "status": s} for s in ("open", "open", "at_gate", "held", "done", "done", "draft")]
OTHER_WO = [{"context_id": 2, "status": "open"}] * 5 + [{"context_id": 2, "status": "held"}] * 3


def text(h):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))).strip()


class B1_Projection(unittest.TestCase):
    def test_counts_by_status_live_and_held(self):
        p = P.progress(RICH, RICH_WO)
        self.assertEqual(p["work"]["by_status"], {"draft": 1, "open": 2, "at_gate": 1, "held": 1, "done": 2})
        self.assertEqual((p["work"]["live"], p["work"]["held"], p["work"]["total"]), (3, 1, 7))
        self.assertEqual([b["count"] for b in p["benefit"]], [4, 9, 3, 1])

    def test_not_supplied_is_not_read_never_zero(self):
        p = P.progress({"id": 3}, None)
        self.assertEqual(p["work"], {"state": "not read"})
        self.assertEqual({b["count"] for b in p["benefit"]}, {"not read"})
        self.assertEqual(P.summary_line(p), "Work: not read. Benefits recorded: not read. Assets recorded: not read.")
        for bad in (-1, True, "3", 2.0, None):
            self.assertEqual(P.progress({"id": 3, "benefit_count": bad})["benefit"][1]["count"], "not read", bad)

    def test_no_context_is_refused(self):
        for c in (None, {}, {"id": "1"}, [], {"id": None}):
            self.assertEqual(P.progress(c, []), {"result": "REFUSED", "reason": "NO_CONTEXT"})
        self.assertEqual(P.render(P.progress(None), "enrich", E), "")

    def test_unrecognised_status_is_shown_as_such_not_guessed(self):
        p = P.progress(RICH, [{"context_id": 1, "status": "approved"}, {"context_id": 1}])
        self.assertEqual((p["work"]["unknown_status"], p["work"]["total"], p["work"]["live"]), (2, 2, 0))
        self.assertIn("status not recognised", P.render(p, "enhance", E))

    def test_model_projection_is_open_with_its_reason_and_nothing_in_its_place(self):
        for d in ("enhance", "enrich"):
            h = P.render(P.progress(RICH, RICH_WO), d, E)
            self.assertIn("Model: OPEN. No definition source for the Model (lean canvas) cells", h)
        self.assertNotIn("canvas", P.render(P.progress(RICH, RICH_WO), "enable", E).lower())

    def test_never_claims_realisation_acceptance_or_ppv(self):
        for d in ("enable", "enhance", "enrich"):
            t = text(P.render(P.progress(RICH, RICH_WO), d, E)).lower()
            for bad in ("realised:", "accepted:", "verified", "ppv", " v ", "probable", "potential"):
                self.assertNotIn(bad, t, (d, bad))
            if d != "enable":
                self.assertIn("a recorded benefit is not a realised or accepted benefit", t)

    def test_depth_ladder_summary_line_then_detail_then_source(self):
        p = P.progress(RICH, RICH_WO)
        hs = {d: P.render(p, d, E) for d in ("enable", "enhance", "enrich")}
        self.assertEqual(text(hs["enable"]), "Work: 3 live, 1 held, 7 in all. Benefits recorded: 9. Assets recorded: 3.")
        self.assertNotIn('class="kv"', hs["enable"])
        self.assertIn("Work Objects At gate 1", text(hs["enhance"]))
        self.assertNotIn("Read from:", hs["enhance"])
        self.assertIn("Read from: synapsys.context outcome_count, benefit_count, asset_count, qualified_asset_count", text(hs["enrich"]))
        self.assertTrue(hs["enrich"].startswith(hs["enable"][:-len("</div>")]))

    def test_pure_no_odoo_no_io(self):
        with open(os.path.join(F.ADDON, "progress_projection.py"), encoding="utf-8") as fh:
            src = fh.read()
        mods = {a.name.split(".")[0] for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
               {n.module.split(".")[0] for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertEqual(mods, set())
        for bad in ("open(", "env[", "search(", "write(", "create(", "sudo"):
            self.assertNotIn(bad, src.split('"""', 2)[2], bad)

    def test_escapes_every_value(self):
        h = P.render(P.progress(RICH, RICH_WO), "enrich", lambda s: "<<" + s + ">>")
        self.assertIn("<<Work: 3 live, 1 held, 7 in all. Benefits recorded: 9. Assets recorded: 3.>>", h)


class B2_RendererHook(unittest.TestCase):
    def test_progress_sits_after_the_trust_line_only_when_projected(self):
        import test_status_register as T
        for d in ("enable", "enhance", "enrich"):
            o = T.proj(T.CTX_NOUN, d)
            plain = sr.render_screen(o)
            self.assertNotIn('data-slot="progress"', plain)
            h = sr.render_screen(dict(o, progress=P.progress(RICH, RICH_WO)))
            block = P.render(P.progress(RICH, RICH_WO), d, E)
            self.assertEqual(h.replace(block, ""), plain, d)                        # the hook adds exactly the block, nothing else moves
            self.assertLess(h.index('data-slot="trust"'), h.index('data-slot="progress"'))
            self.assertLess(h.index('data-slot="progress"'), h.index('data-slot="movement"'))
            self.assertNotIn('data-slot="progress"', sr.render_screen(dict(o, progress=P.progress(None))))


class J1_Sparse(unittest.TestCase):
    """Journey 1, sparse Context: a new Context with nothing recorded. The user sees honest emptiness, not zeros dressed as results."""
    def test_sparse_journey(self):
        p = P.progress(SPARSE, [])
        self.assertEqual(text(P.render(p, "enable", E)), "Work: none recorded. Benefits recorded: 0. Assets recorded: 0.")
        self.assertIn("Work Objects Open 0", text(P.render(p, "enhance", E)))
        # its status chip is the register's UNSOURCED icon at Summary, word at Detail
        self.assertIn('data-icon="help"', sr._status("UNSOURCED", "enable"))
        self.assertIn("> UNSOURCED</span>", sr._status("UNSOURCED", "enhance"))


class J2_Rich(unittest.TestCase):
    """Journey 2, rich Context: live, held and finished work, and recorded Benefits and Assets."""
    def test_rich_journey(self):
        p = P.progress(RICH, RICH_WO)
        s = text(P.render(p, "enrich", E))
        for frag in ("3 live, 1 held, 7 in all", "Benefits 9", "Assets flagged qualifies 1", "Model: OPEN"):
            self.assertIn(frag, s)
        self.assertEqual(SR.lookup("HOLD")[0], "block")  # a held step reads with the same icon on every screen


class J3_CrossContext(unittest.TestCase):
    """Journey 3, cross-Context: the caller hands over rows from two Contexts (e.g. a broad read). Only this Context's rows count."""
    def test_cross_context_rows_never_counted(self):
        p = P.progress(RICH, RICH_WO + OTHER_WO)
        self.assertEqual(p, P.progress(RICH, RICH_WO))
        self.assertEqual(text(P.render(p, "enrich", E)), text(P.render(P.progress(RICH, RICH_WO), "enrich", E)))  # the other Context's 8 rows leave no trace
        q = P.progress(dict(SPARSE, id=2), RICH_WO + OTHER_WO)
        self.assertEqual((q["work"]["live"], q["work"]["held"], q["work"]["total"]), (5, 3, 8))


if __name__ == "__main__":
    unittest.main(verbosity=2)
