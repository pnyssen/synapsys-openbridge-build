"""D-C2-3 (2026-11-30): Steward decision B wired to the existing Context screen route. scaffold_context reads ONE Context's stored counts and
its Work Object statuses with the caller's own rights and hands them to progress_projection. Offline only: no Odoo, no network, no writes.
Field names were checked against V20 fields_get on 2026-11-30 (synapsys.context outcome_count, benefit_count, asset_count,
qualified_asset_count; synapsys.work.object context_id, status with draft/open/at_gate/held/done)."""
import unittest

import fakes as F
from fakes import sw, sv

SEARCH = "search"


class Ctx(F.Row):
    """A Context row whose fields are also attributes, as on an Odoo record (scaffold_wire._entitled reads them that way)."""
    def __getattr__(s, k):
        try:
            return s[k]
        except KeyError:
            raise AttributeError(k)


class CtxModel:
    """synapsys.context: answers the actor-membership OR lookup and the single-id read. Logs every call; no write, no sudo."""
    def __init__(s, rows, log, ra=False):
        s.rows, s.log, s.ra = rows, log, ra

    def search(s, domain, limit=None, order=None):
        s.log.append(("ctx", repr(domain), limit))
        if any(isinstance(t, str) for t in domain):  # actor lookup: steward or member
            uid = domain[1][2]
            return [r for r in s.rows if r["steward_user_id"] == uid or uid in r.get("member_ids", ())]
        if s.ra:
            raise F.AccessError("no context read")
        (_, _, cid), = domain
        hit = [r for r in s.rows if r.id == cid]
        return hit[0] if hit else []  # limit=1: one record (truthy, field access by key) or an empty result

    def sudo(s):
        raise AssertionError("sudo must never be called")

    def create(s, *a, **k):
        raise AssertionError("no writes")

    write = unlink = create


class WoModel:
    def __init__(s, rows, log, ra=False):
        s.rows, s.log, s.ra = rows, log, ra

    def search(s, domain, limit=None, order=None):
        s.log.append(("wo", repr(domain), limit))
        if s.ra:
            raise F.AccessError("no work object read")
        (_, _, cid), = domain
        return [w for w in s.rows if w["context_id"].id == cid]

    def sudo(s):
        raise AssertionError("sudo must never be called")

    def create(s, *a, **k):
        raise AssertionError("no writes")

    write = unlink = create


class Env(F.Env):
    def __init__(s, groups, ctx_rows, wo_rows, uid=2, ctx_ra=False, wo_ra=False):
        F.Env.__init__(s, groups)
        s.user.id = uid
        s.calls = []
        s._ctx, s._wo = CtxModel(ctx_rows, s.calls, ctx_ra), WoModel(wo_rows, s.calls, wo_ra)

    def __getitem__(s, k):
        if k == "synapsys.context":
            return s._ctx
        if k == "synapsys.work.object":
            return s._wo
        return F.Env.__getitem__(s, k)


C1 = Ctx(1, steward_user_id=9, member_ids=[2], outcome_count=4, benefit_count=9, asset_count=3, qualified_asset_count=1)
C2 = Ctx(2, steward_user_id=9, member_ids=[], outcome_count=1, benefit_count=1, asset_count=1, qualified_asset_count=0)
WO = [F.Row(10 + i, context_id=C1, status=s) for i, s in enumerate(("open", "open", "at_gate", "held", "done", "draft"))] + \
     [F.Row(30 + i, context_id=C2, status="open") for i in range(5)]


def ctx_screen(env, depth="enrich", cid="1"):
    return sw.scaffold_context(env, depth, cid)


class W1_Wired(unittest.TestCase):
    def test_steward_gets_progress_for_the_named_context_only(self):
        o = ctx_screen(Env([F.STEW], [C1, C2], WO, uid=9))
        p = o["progress"]
        self.assertEqual(p["context_id"], 1)
        self.assertEqual(p["work"]["by_status"], {"draft": 1, "open": 2, "at_gate": 1, "held": 1, "done": 1})
        self.assertEqual((p["work"]["live"], p["work"]["held"], p["work"]["total"]), (3, 1, 6))  # Context 2's five are never counted
        self.assertEqual([b["count"] for b in p["benefit"]], [4, 9, 3, 1])

    def test_rendered_after_trust_at_every_depth(self):
        for d in ("enable", "enhance", "enrich"):
            h = sv.render(ctx_screen(Env([F.STEW], [C1], WO, uid=9), d), d)
            self.assertIn('data-slot="progress"', h, d)
            self.assertIn("Work: 3 live, 1 held, 6 in all. Benefits recorded: 9. Assets recorded: 3.", h, d)
            self.assertEqual(h.count('data-slot="progress"'), 1, d)

    def test_member_collaborator_sees_it_non_member_does_not(self):
        self.assertIn("progress", ctx_screen(Env([F.COLL], [C1, C2], WO, uid=2)))
        o = ctx_screen(Env([F.COLL], [C1, C2], WO, uid=2), cid="2")
        self.assertEqual(o["result"], "OK")
        self.assertNotIn("progress", o)

    def test_non_numeric_or_empty_context_reads_nothing(self):
        for cid in ("", "0", "-1", "CTX-A", "1.0", " ", None, "1;2"):
            e = Env([F.STEW], [C1], WO, uid=9)
            o = ctx_screen(e, cid=cid)
            self.assertNotIn("progress", o, cid)
            self.assertEqual([c for c in e.calls if c[0] == "wo"], [], cid)

    def test_missing_context_gives_no_block(self):
        self.assertNotIn("progress", ctx_screen(Env([F.STEW], [C1], WO, uid=9), cid="77"))

    def test_refused_context_read_gives_no_block(self):
        self.assertNotIn("progress", ctx_screen(Env([F.STEW], [C1], WO, uid=9, ctx_ra=True)))

    def test_refused_work_read_is_not_read_never_zero(self):
        p = ctx_screen(Env([F.STEW], [C1], WO, uid=9, wo_ra=True))["progress"]
        self.assertEqual(p["work"], {"state": "not read"})
        h = sv.render(ctx_screen(Env([F.STEW], [C1], WO, uid=9, wo_ra=True)), "enable")
        self.assertIn("Work: not read.", h)

    def test_unknown_role_gets_no_screen_and_no_progress_read(self):
        e = Env([], [C1], WO, uid=9)
        self.assertEqual(ctx_screen(e)["reason"], "NO_RECOGNISED_ROLE")
        self.assertEqual([c for c in e.calls if c[0] == "wo"], [])

    def test_reads_are_own_rights_and_exactly_the_declared_ones(self):
        e = Env([F.STEW], [C1], WO, uid=9)
        ctx_screen(e)
        prog_reads = [c for c in e.calls if c[0] == "wo" or (c[0] == "ctx" and "'|'" not in c[1])]
        self.assertEqual(prog_reads, [("ctx", "[('id', '=', 1)]", 1), ("wo", "[('context_id', '=', 1)]", None)])

    def test_no_progress_means_the_screen_is_unchanged(self):
        with_wire = ctx_screen(Env([F.STEW], [], [], uid=9))
        before = sw._project(Env([F.STEW], [], [], uid=9), sw.declarations()[0][sw.NOUN_SCREEN], "enrich", "1")
        self.assertEqual(sv.render(with_wire, "enrich"), sv.render(before, "enrich"))


class W2_Boundaries(unittest.TestCase):
    def test_wire_source_has_no_sudo_or_write(self):
        import ast, inspect, textwrap
        fn = ast.parse(textwrap.dedent(inspect.getsource(sw.context_progress))).body[0]
        fn.body = fn.body[1:]  # drop the docstring: it names what the code must not do
        src = ast.unparse(fn)
        for bad in ("sudo", ".write(", ".create(", ".unlink(", "with_user", "su="):
            self.assertNotIn(bad, src)

    def test_controller_and_routes_unchanged(self):
        import os
        c = open(os.path.join(F.ADDON, "controllers", "scaffold.py"), encoding="utf-8").read()
        self.assertEqual(c.count("@http.route"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
