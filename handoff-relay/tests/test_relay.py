import os, sys, json, tempfile, unittest, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import handoff_relay as H, return_landing as R

class Flaky(H.DirSink):
    """Failure injector: mode = 'deny' (403 on put) | 'truncate' (silent short write) | 'deny_after' (crash after n puts) | 'corrupt_pointer'."""
    def __init__(self, *a, mode=None, n=0, **k): super().__init__(*a, **k); self.mode, self.n, self.puts = mode, n, 0
    def put(self, rel, b):
        self.puts += 1
        if self.mode == "deny": raise H.SinkError("HTTP 403", "forbidden")
        if self.mode == "deny_after" and self.puts > self.n: raise H.SinkError("connection reset", "network")
        if self.mode == "truncate" and not rel.endswith("MANIFEST.json"): b = b[:max(1, len(b) // 2)]
        return super().put(rel, b)

FILES = {"CANDIDATE_X.md": b"# candidate\nbody\n", "RULING_PACKET.md": b"ruling packet bytes\n"}
BRIEF = "ASK: rule item 1.\nEXPECTED RETURN: see manifest\n"
ER = "05_AI_RETURNS_HASHED/WO-X/RETURNS/RETURN_D002_20261219_v1.md"

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.gh = H.DirSink("github", self.d + "/gh"); self.wm = H.DirSink("wm", self.d + "/wm", weight=1, replace=False)
        self.ob = H.DirSink("outbox", self.d + "/ob"); self.st = H.RouteStats()
    def tearDown(self): shutil.rmtree(self.d, ignore_errors=True)
    def pub(self, files=FILES, sinks=None, **k): return H.publish("d002", files, BRIEF, ER, sinks or [self.gh, self.wm], self.st, self.ob, **k)

    def test_publish_verify_resolve(self):
        r = self.pub(); self.assertEqual(r["status"], "PUBLISHED")
        for s in (self.gh, self.wm): self.assertTrue(H.verify_folder(s, "d002", r["handoff_id"])[0])
        L = H.resolve_latest("d002", [self.gh, self.wm], self.st); self.assertEqual((L["status"], L["seq"], L["handoff_id"]), ("OK", 1, r["handoff_id"]))
        self.assertEqual(self.gh.get(f"handoff/d002/{r['handoff_id']}.BINDING.txt"), (r["binding_line"] + "\n").encode())
        self.assertEqual(json.loads(self.gh.get("handoff/d002/POINTER_000001.json"))["binding_line"], r["binding_line"])
        self.assertTrue(r["binding_line"].startswith("packet: handoff/d002/HO-")); self.assertIsNotNone(self.gh.get("handoff/d002/LATEST.json")); self.assertIsNone(self.wm.get("handoff/d002/LATEST.json"))

    def test_f1_sink_403_other_sink_carries_then_reconcile(self):
        bad = Flaky("github", self.d + "/gh2", mode="deny"); r = self.pub(sinks=[bad, self.wm])
        self.assertEqual(r["status"], "PUBLISHED"); self.assertEqual(r["sinks"]["github"]["status"], "FAILED"); self.assertEqual(r["lagging"], ["github"])
        self.assertLess(self.st.weight("github"), 1.0)
        good = H.DirSink("github", self.d + "/gh2"); rec = H.reconcile("d002", [good, self.wm], self.st); self.assertEqual(rec["sinks"]["github"], "SYNCED")
        self.assertEqual(H.resolve_latest("d002", [good], self.st)["handoff_id"], r["handoff_id"])
        again = H.reconcile("d002", [good, self.wm], self.st); self.assertEqual(again["status"], "OK"); self.assertFalse([v for v in again["sinks"].values() if v != "SYNCED"])  # idempotent

    def test_f2_silent_truncation_detected_no_pointer(self):
        tr = Flaky("github", self.d + "/gh3", mode="truncate"); r = self.pub(sinks=[tr])
        self.assertEqual(r["status"], "ALL_SINKS_FAILED"); self.assertEqual(r["sinks"]["github"]["kind"], "integrity")
        self.assertEqual(H.resolve_latest("d002", [tr])["status"], "NONE_VERIFIED")

    def test_f3_crash_before_manifest_is_not_committed_then_retry_completes(self):
        cr = Flaky("github", self.d + "/gh4", mode="deny_after", n=3); r = self.pub(sinks=[cr]); self.assertEqual(r["status"], "ALL_SINKS_FAILED")
        self.assertEqual(H.resolve_latest("d002", [cr])["status"], "NONE_VERIFIED"); self.assertIsNone(cr.get(f"handoff/d002/{r['handoff_id']}/MANIFEST.json"))
        ok = H.DirSink("github", self.d + "/gh4"); r2 = self.pub(sinks=[ok]); self.assertEqual((r2["status"], r2["handoff_id"]), ("PUBLISHED", r["handoff_id"]))
        self.assertEqual(H.resolve_latest("d002", [ok])["seq"], 1)

    def test_f4_duplicate_publish_no_new_pointer(self):
        a = self.pub(); b = self.pub(); self.assertEqual(a["handoff_id"], b["handoff_id"]); self.assertEqual(b["sinks"]["github"]["pointer"], "existing")
        self.assertEqual(len(H._pointers(self.gh, "d002")), 1)

    def test_f5_changed_content_new_id_chain_latest_advances(self):
        a = self.pub(); f2 = dict(FILES, **{"CANDIDATE_X.md": b"# candidate v2\n"}); b = self.pub(files=f2)
        self.assertNotEqual(a["handoff_id"], b["handoff_id"]); L = H.resolve_latest("d002", [self.gh, self.wm]); self.assertEqual((L["seq"], L["handoff_id"]), (2, b["handoff_id"]))
        self.assertTrue(H.verify_folder(self.gh, "d002", a["handoff_id"])[0])  # old kept as lineage
        ch, pr = H.read_chain(self.gh, "d002"); self.assertEqual(len(ch), 2); self.assertFalse(pr)

    def test_f6_seq_race_bumps_not_overwrites(self):
        a = self.pub(); real = self.gh.put; calls = {"n": 0}
        def racing(rel, b):
            if rel.endswith("POINTER_000002.json") and calls["n"] == 0:
                calls["n"] = 1; real(rel, b"{\"rival\": true}\n")   # a rival writer takes seq 2 first
            return real(rel, b)
        self.gh.put = racing
        r = self.pub(files=dict(FILES, **{"CANDIDATE_X.md": b"v3\n"}), sinks=[self.gh])
        self.assertEqual(r["status"], "PUBLISHED"); self.assertIn(b"rival", self.gh.get("handoff/d002/POINTER_000002.json"))
        # rival pointer breaks the chain: resolver must NOT advance past it
        L = H.resolve_latest("d002", [self.gh]); self.assertEqual(L["seq"], 1); self.assertTrue(L["sources"]["github"]["problems"])

    def test_f7_tampered_source_skipped_good_source_wins(self):
        r = self.pub(); p = os.path.join(self.d, "gh/handoff/d002", r["handoff_id"], "CANDIDATE_X.md")
        with open(p, "ab") as f: f.write(b"tamper")
        L = H.resolve_latest("d002", [self.gh, self.wm], self.st); self.assertEqual((L["status"], L["from"]), ("OK", "wm"))
        self.assertTrue(L["sources"]["github"]["problems"])

    def test_f8_stale_source_reports_lag_and_reconcile_repairs(self):
        self.pub(sinks=[self.gh, self.wm]); self.pub(files=dict(FILES, **{"CANDIDATE_X.md": b"v2\n"}), sinks=[self.gh])
        L = H.resolve_latest("d002", [self.gh, self.wm]); self.assertEqual(L["seq"], 2); self.assertEqual(L["sources"]["wm"]["lag"], 1)
        H.reconcile("d002", [self.gh, self.wm]); self.assertEqual(H.resolve_latest("d002", [self.wm])["seq"], 2)

    def test_f8b_stale_source_first_in_order_does_not_win(self):
        self.pub(sinks=[self.gh, self.wm]); self.pub(files=dict(FILES, **{"CANDIDATE_X.md": b"v2\n"}), sinks=[self.gh])
        self.gh.weight, self.wm.weight = 5, 0   # stale wm is tried first
        self.assertEqual(H.resolve_latest("d002", [self.gh, self.wm], H.RouteStats())["seq"], 2)

    def test_f7b_pointer_chain_tamper_detected(self):
        r1 = self.pub(); self.pub(files=dict(FILES, **{"CANDIDATE_X.md": b"v2\n"}))
        p = os.path.join(self.d, "gh/handoff/d002/POINTER_000002.json"); d = json.load(open(p)); d["prev_pointer_sha256"] = "0" * 64
        open(p, "w").write(json.dumps(d))
        L = H.resolve_latest("d002", [self.gh]); self.assertEqual(L["seq"], 1); self.assertTrue(any("chain break" in x for x in L["sources"]["github"]["problems"]))

    def test_f9_all_sinks_fail_outbox_then_drain_once(self):
        d1 = Flaky("github", self.d + "/x1", mode="deny"); d2 = Flaky("wm", self.d + "/x2", mode="deny")
        r = self.pub(sinks=[d1, d2]); self.assertEqual(r["status"], "ALL_SINKS_FAILED"); self.assertTrue(r["outbox"])
        self.assertEqual(H.drain(self.ob, [self.gh, self.wm], self.st), [r["handoff_id"]]); self.assertEqual(H.drain(self.ob, [self.gh, self.wm], self.st), [])
        self.assertEqual(len(H._pointers(self.gh, "d002")), 1)

    def test_f10_secret_refused(self):
        for bad in (b"token ghp_" + b"a" * 30, b"X-D007-" + b"Systems-Integration: " + b"abcdef1234567890zz", b"Authorization: Bear" + b"er " + b"x" * 30):
            with self.assertRaises(H.SecretRefused): self.pub(files={"a.md": bad})
        self.assertEqual(H.resolve_latest("d002", [self.gh])["status"], "NONE_VERIFIED")
        with self.assertRaises(ValueError): self.pub(files={"../x": b"y"})

    def test_f11_route_weight_rule(self):
        s = H.RouteStats(); s.fail("a"); self.assertEqual(s.weight("a"), 0.5); s.ok("a"); self.assertEqual(s.weight("a"), 0.65); s.fail("a"); s.fail("a"); self.assertEqual(s.weight("a"), 0.1625)
        a, b = H.DirSink("a", self.d + "/ra"), H.DirSink("b", self.d + "/rb"); self.assertEqual([x.name for x in s.order([a, b])], ["b", "a"])

class Land(unittest.TestCase):
    def setUp(self):
        self.h = {"handoff_id": "HO-1", "owner": "d002", "manifest_sha256": "a" * 64, "expected_return": "R/ret.md", "alternates": ["R/alt.md"]}
    def rd(self, store):
        def f(p):
            if p not in store: raise R.NotFound(p)
            if isinstance(store[p], Exception): raise store[p]
            return store[p]
        return f
    def good(self, extra=b""): return b"packet: handoff/d002/HO-1/MANIFEST.json sha256 " + b"a" * 64 + b"\n# return\n" + extra

    def test_pending_unbound_other_verified_dup_revision_unretrievable(self):
        c = {}; self.assertEqual(R.land(self.h, self.rd({}), c)["status"], "PENDING")
        self.assertEqual(R.land(self.h, self.rd({"R/ret.md": b"# no header\n"}), c)["status"], "UNBOUND")
        self.assertEqual(R.land(self.h, self.rd({"R/ret.md": b"packet: x sha256 " + b"b" * 64 + b"\n"}), c)["status"], "BOUND_TO_OTHER")
        s = {"R/ret.md": self.good()}; r = R.scan([self.h], self.rd(s), c)[0]; self.assertEqual(r["status"], "RETURN_PRESENT_VERIFIED"); self.assertTrue(r["proposal"]["proposal_only"])
        self.assertEqual(R.scan([self.h], self.rd(s), c)[0]["status"], "ALREADY_CONSUMED")
        s2 = {"R/ret.md": self.good(b"edited\n")}; self.assertEqual(R.scan([self.h], self.rd(s2), c)[0]["status"], "REVISION_PENDING_REVIEW")
        e = R.land(self.h, self.rd({"R/ret.md": OSError("HTTP 403")}), {}); self.assertEqual(e["status"], "UNVERIFIED_NOT_RETRIEVED")

    def test_alternate_path_declared_in_manifest(self):
        self.assertEqual(R.land(self.h, self.rd({"R/alt.md": self.good()}), {})["path"], "R/alt.md")
    def test_primary_403_falls_to_alternate(self):
        r = R.land(self.h, self.rd({"R/ret.md": OSError("403"), "R/alt.md": self.good()}), {}); self.assertEqual(r["status"], "RETURN_PRESENT_VERIFIED")

class Adapter(unittest.TestCase):
    def test_flat_create_only_sink_full_cycle(self):
        store = {}
        def r(p):
            if p not in store: raise FileNotFoundError(p)
            return store[p]
        def w(p, b): store[p] = b
        def l(d): return [k[len(d) + 1:] for k in store if k.startswith(d + "/") and "/" not in k[len(d) + 1:]] if d else [k for k in store if "/" not in k]
        from sink_adapters import FnSink
        s = FnSink("wm", r, w, l, prefix="05", flat=True); res = H.publish("d007", FILES, BRIEF, ER, [s], H.RouteStats())
        self.assertEqual(res["status"], "PUBLISHED"); self.assertTrue(all("/" not in k[3:] for k in store))
        self.assertEqual(H.resolve_latest("d007", [s])["seq"], 1)
        with self.assertRaises(H.Conflict): s.put("handoff/d007/POINTER_000001.json", b"other")

if __name__ == "__main__": unittest.main(verbosity=1)
