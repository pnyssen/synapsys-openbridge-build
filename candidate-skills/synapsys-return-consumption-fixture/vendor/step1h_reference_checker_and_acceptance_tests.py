#!/usr/bin/env python3
"""STEP 1h reference checker + acceptance tests. CANDIDATE, offline, non-authorising.
Models the Worker's EXPECTED RETURN CHECK (candidate 20261215_RET_GEN_claude-code-worker-return-consumption-delta-and-packet-contract_v0.1.md)
plus the path-confinement amendment found while building these tests.
Run tests:      python3 -I step1h_reference_checker_and_acceptance_tests.py
Run mutations:  python3 -I step1h_reference_checker_and_acceptance_tests.py --mutate
Fixtures: T1T4 and T2T3 returns are the real bytes (sha256 asserted). The V20 return is a HEADER EXCERPT (derived, not byte-exact);
its real bytes (20699 B, sha256 a9aa1327...1aba25b) were read via sp_read_bytes on 2026-12-16 but are not embedded here.
"""
import base64, hashlib, re, sys, unittest
from datetime import datetime, timezone

PKT_DIR = "MESH_QUEUE/INBOX/"
RET_ROOT = "MESH_QUEUE/RETURNS/"
SLOT_RE = re.compile(r"RETURN_D009_[A-Z0-9_]+(_v\d+)?\.md")
HDR_KEYS = ("status", "verdict", "filed_at_utc", "packet")

def sha256(b): return hashlib.sha256(b).hexdigest()

def path_ok(slot):
    if not isinstance(slot, str) or not slot.startswith(RET_ROOT): return False
    name = slot[len(RET_ROOT):]
    return bool(SLOT_RE.fullmatch(name))

def parse_header(data):
    out = {}
    for line in data.decode("utf-8", "replace").splitlines()[:40]:
        if line.startswith("## "): break
        k, sep, v = line.partition(": ")
        if sep and k in HDR_KEYS and k not in out: out[k] = v.strip()
    return out

def last_verdict(data):
    lines = [l for l in data.decode("utf-8", "replace").splitlines() if l.strip()]
    return lines[-1].partition(": ")[2].strip() if lines and lines[-1].startswith("verdict: ") else None

def is_stale(pkt, now):
    s = pkt.get("stale_after_utc")
    return bool(s) and datetime.fromisoformat(s.replace("Z", "+00:00")) < now

def check_packet(pkt, psha, store, state, now):
    pid, slot = pkt.get("id"), pkt.get("expected_return")
    rec = {"packet": pid, "packet_sha256": psha, "expected_return": slot, "accepted": False, "ppv_change": None}
    if not slot:
        rec["state"] = "SKIPPED_NO_SLOT"; return rec
    if not path_ok(slot):
        rec["state"] = "REJECTED_PATH"; return rec
    key = (str(pid), psha, slot)
    if key in state["consumed"]:
        rec["state"] = "SKIPPED_CONSUMED"; return rec
    if state["reads"] >= state["budget"]:
        rec["state"] = "BUDGET_DEFERRED"; return rec
    state["reads"] += 1
    data = store.read(slot)
    if data is None:
        rec["state"] = "WAITING"
        if is_stale(pkt, now) and key not in state["needs_you"]:
            rec["needs_you"] = True; state["needs_you"].add(key)
        return rec
    h = parse_header(data)
    vf, vl = h.get("verdict"), last_verdict(data)
    rec.update(bytes=len(data), sha256=sha256(data), status=h.get("status"), verdict_first=vf,
               verdict_last=vl, filed_at_utc=h.get("filed_at_utc"))
    bind = h.get("packet", "").split()
    ok = len(bind) == 3 and bind[1] == "sha256" and bind[0] == PKT_DIR + str(pid) + ".json" and bind[2] == psha
    conflict = vf and vl and vf != vl
    rec["state"] = "RETURN_PRESENT" if ok and not conflict else "RETURN_MISMATCH"
    if rec["state"] == "RETURN_PRESENT": state["consumed"].add(key)
    return rec

def run_cycle(packets, store, state, now):
    recs = [check_packet(p, s, store, state, now) for p, s in packets]
    names = {"RETURN_PRESENT": "present", "WAITING": "waiting", "RETURN_MISMATCH": "mismatch",
             "REJECTED_PATH": "rejected", "BUDGET_DEFERRED": "deferred"}
    summ = {k: 0 for k in ("checked", "present", "waiting", "mismatch", "rejected", "deferred", "skipped")}
    for r in recs:
        n = names.get(r["state"], "skipped"); summ[n] += 1
        if n != "skipped": summ["checked"] += 1
    return recs, summ

class Store:
    def __init__(self, files): self.files, self.reads = dict(files), 0
    def read(self, path): self.reads += 1; return self.files.get(path)
    def write(self, *a, **k): raise AssertionError("write attempted")
    def list(self, *a, **k): raise AssertionError("list attempted")
    def search(self, *a, **k): raise AssertionError("search attempted")

def new_state(budget=5): return {"consumed": set(), "needs_you": set(), "reads": 0, "budget": budget}
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

_T1T4 = ("IyBSRVRVUk5fRDAwOV9DSEc3OTlfVDFUNF9QT1NJVElWRV8yMDI2MTIxNF9WMQoKc3RhdHVzOiBEMDA5X0FTU1VSQU5DRV9DT01QTEVURQp2ZXJkaWN0OiBQQVNTCmF1dGhvcml0eTogTk9OX0FVVEhPUklTSU5HX0FTU1VSQU5DRV9PTkxZCnByb2Nlc3Nvcl9wcm92aWRlcjogT3BlbkFJIEFQSQpwcm9jZXNzb3JfbW9kZWw6IGdwdC01LjUtMjAyNi0wNC0yMwpwcm92aWRlcl9yZXNwb25zZV9pZDogY2hhdGNtcGwtRXYxaWpza2R5a2tjWkNlVmhNSEZpeDNMc21ScTEKcHJvZHVjZXJfbGFuZTogQW50aHJvcGljIENsYXVkZSAobm90IHRoZSByZXZpZXdlcikKZW5naW5lOiBuOG4gRDAwOSBJbmRlcGVuZGVudCBBc3N1cmFuY2UgdjIgKE9wZW5BSSBwcmltYXJ5KSwgZXhlY3V0aW9uIDUyNzEzMQpmaWxlZF9hdF91dGM6IDIwMjYtMTItMTRUMTQ6NTM6NDguNDMxWgpwYWNrZXQ6IE1FU0hfUVVFVUUvSU5CT1gvUEtULTIwMjYxMjE0LUNIRzc5OS1EMDA5LVQxVDQtUE9TSVRJVkUuanNvbiBzaGEyNTYgZmFkM2E1OWFhMDQzMTViOWU1YTQ3MmE1MmU2Zjk5NmUxYTA2ZWI3NzQ0NTcyZjQwN2ZiYmE2MTY5NDE2MmUxMQoKIyMgU291cmNlIGhhc2ggY2hlY2tzCi0gMDVfQUlfUkVUVVJOU19IQVNIRUQvMjAyNjEyMTRfUkVUX0dFTl9jbGF1ZGUtY29kZS1jaGctMjAyNi03OTktdDEtZml4dHVyZS0xMTliX3YxLjAudHh0IGV4cGVjdGVkIDVhNjE3YmJjYjNiNDU4MGIyY2JjYTI1MGJmOGUwOGFiODRiYWI2ZDE0MGI3YTYzNGE1NTA3YWRjNjMwODc5Njkgb2JzZXJ2ZWQgNWE2MTdiYmNiM2I0NTgwYjJjYmNhMjUwYmY4ZTA4YWI4NGJhYjZkMTQwYjdhNjM0YTU1MDdhZGM2MzA4Nzk2OSBNQVRDSAotIDA1X0FJX1JFVFVSTlNfSEFTSEVELzIwMjYxMTI0X1JFVF9DQ19zaXgtcGVlci12MC4zX2NoZWNrX3NpeF9wZWVyX3YwMy5weS50eHQgZXhwZWN0ZWQgNDVkNjQ3MWZmZDkzY2UwYTliNjBjNGM0ZGFlNjE5MDA3MmQ3NTZhNjhiOGQxZDY5NGIxYjIzOTVjNTlkYzFhNyBvYnNlcnZlZCA0NWQ2NDcxZmZkOTNjZTBhOWI2MGM0YzRkYWU2MTkwMDcyZDc1NmE2OGI4ZDFkNjk0YjFiMjM5NWM1OWRjMWE3IE1BVENICgoKIyMgUmV2aWV3ZXIgdGV4dAoKIyMgVDEKCkZpbmRpbmdzOgotIEV2aWRlbmNlZDogYm90aCBzdXBwbGllZCBzb3VyY2UgaGVhZGVycyBzaG93IFNIQS0yNTYgc3RhdHVzIGBNQVRDSGA6IHRoZSAxMTktYnl0ZSBmaXh0dXJlIGA1YTYxNy4uLjc5NjlgIGFuZCB0aGUgNywyODctYnl0ZSBQeXRob24gZml4dHVyZSBgNDVkNjQ3Li4uZGMxYTdgLgotIENsYWltZWQvZXZpZGVuY2VkIGZyb20gcGFja2V0IG1ldGFkYXRhOiBzb3VyY2UgbGVuZ3RocyBhcmUgMTE5IGFuZCA3LDI4NyBieXRlczsgYm90aCBhcmUgNTUgbW9kIDY0LgotIEluZmVycmVkOiB0aGUgZ2F0ZeKAmXMgaGFzaC12ZXJpZmljYXRpb24gc3RhdHVzIGlzIGludGVybmFsbHkgY29uc2lzdGVudCB3aXRoIHRoZSBwYWNrZXTigJlzIGJvdW5kYXJ5LWNvbmRpdGlvbiBwdXJwb3NlLgoKUGVyLXRlc3QgdmVyZGljdDogUEFTUwoKIyMgVDQKCkZpbmRpbmdzOiBUaGUgMTE5LWJ5dGUgZml4dHVyZSBzdGF0ZXM6IOKAnHRoaXMgQVNDSUkgdGV4dCBpcyBleGFjdGx5IDExOSBieXRlcyBzbyBsZW5ndGggbW9kIDY0IGVxdWFscyA1NSwgdGhlIFNIQS0yNTYgcGFkZGluZyBib3VuZGFyeS7igJ0gVGhlIHBhY2tldCBtZXRhZGF0YSBnaXZlcyB0aGUgc291cmNlIGxlbmd0aCBhcyAxMTkgYnl0ZXMsIGFuZCAxMTkgbW9kIDY0ID0gNTUuIFRoZSB2aXNpYmxlIHRleHQgaXMgQVNDSUktb25seS4gT24gdGhlIHN1cHBsaWVkIGV2aWRlbmNlLCB0aGUgZml4dHVyZeKAmXMgY2xhaW0gaXMgaW50ZXJuYWxseSBjb25zaXN0ZW50OyBubyBvdmVyY2xhaW0gYmV5b25kIHRoZSBzdGF0ZWQgU0hBLTI1NiBwYWRkaW5nIGJvdW5kYXJ5IGNvbmRpdGlvbiBpcyBpZGVudGlmaWVkLgoKUGVyLXRlc3QgdmVyZGljdDogUEFTUwoKIyMgRGVmZWN0cyBvdXRzaWRlIHRoZSB0ZXN0cwoKTm9uZSBmb3VuZCBmcm9tIHRoZSBzdXBwbGllZCBzb3VyY2VzLgoKT3ZlcmFsbCB2ZXJkaWN0OiBQQVNTCgp2ZXJkaWN0OiBQQVNT")
_T2T3 = ("IyBSRVRVUk5fRDAwOV9DSEc3OTlfVDJUM19ORUdBVElWRV8yMDI2MTIxNF9WMQoKc3RhdHVzOiBOT1RfUkVWSUVXRUQKdmVyZGljdDogSE9MRAphdXRob3JpdHk6IE5PTl9BVVRIT1JJU0lOR19BU1NVUkFOQ0VfT05MWQpwcm9jZXNzb3JfcHJvdmlkZXI6IE9wZW5BSSBBUEkKcHJvY2Vzc29yX21vZGVsOiBncHQtNS41CnByb3ZpZGVyX3Jlc3BvbnNlX2lkOiAKcHJvZHVjZXJfbGFuZTogQW50aHJvcGljIENsYXVkZSAobm90IHRoZSByZXZpZXdlcikKZW5naW5lOiBuOG4gRDAwOSBJbmRlcGVuZGVudCBBc3N1cmFuY2UgdjIgKE9wZW5BSSBwcmltYXJ5KSwgZXhlY3V0aW9uIDUyNzEzMQpmaWxlZF9hdF91dGM6IDIwMjYtMTItMTRUMTQ6NTM6NDguNzgyWgpwYWNrZXQ6IE1FU0hfUVVFVUUvSU5CT1gvUEtULTIwMjYxMjE0LUNIRzc5OS1EMDA5LVQyVDMtTkVHQVRJVkUuanNvbiBzaGEyNTYgMDc3ZDg2ODY0MGJjMzQ5MzZmMzUyMTZjOTgyMTdlZTZiY2FmNzY1YWQ1YWZhYzRlMGZhODdmNzcyYzk2NzdkOQoKIyMgU291cmNlIGhhc2ggY2hlY2tzCi0gMDVfQUlfUkVUVVJOU19IQVNIRUQvMjAyNjEyMTRfUkVUX0dFTl9jbGF1ZGUtY29kZS1jaGctMjAyNi03OTktdDEtZml4dHVyZS0xMTliX3YxLjAudHh0IGV4cGVjdGVkIDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAgb2JzZXJ2ZWQgNWE2MTdiYmNiM2I0NTgwYjJjYmNhMjUwYmY4ZTA4YWI4NGJhYjZkMTQwYjdhNjM0YTU1MDdhZGM2MzA4Nzk2OSBNSVNNQVRDSAoKcmVmdXNhbF9vcl9ob2xkX3JlYXNvbjogU09VUkNFX0hBU0hfTUlTTUFUQ0g6IHByb3ZpZGVyIG5vdCBjYWxsZWQKCiMjIFJldmlld2VyIHRleHQKCihub25lKQ==")
V20_EXCERPT = ("# RETURN_D009_TASK275_V20_SIGNING_ASSURANCE_20261215_v1\n\nstatus: D009_ASSURANCE_COMPLETE\nverdict: HOLD\n"
 "authority: NON_AUTHORISING_ASSURANCE_ONLY\nfiled_at_utc: 2026-12-15T11:44:58.635Z\n"
 "packet: MESH_QUEUE/INBOX/PKT-20261215-D009-TASK275-V20-SIGNING-ASSURANCE-001.json sha256 "
 "d168160d81f4e774284edda68a30fb36789375648696e242c19a1414b7937ac8\n\n## Source hash checks\n\n## Reviewer text\n\nverdict: HOLD").encode()
FIX = {
 "T1T4": dict(pid="PKT-20261214-CHG799-D009-T1T4-POSITIVE", psha="fad3a59aa04315b9e5a472a52e6f996e1a06eb7744572f407fbba61694162e11",
              slot=RET_ROOT + "RETURN_D009_CHG799_T1T4_POSITIVE_20261214_V1.md", data=base64.b64decode(_T1T4),
              rsha="944f19ce077ad8db098787233bf1db12c6c5ba02c5c57c6dd14a7ff0cb804f52", rbytes=2061, verdict="PASS"),
 "T2T3": dict(pid="PKT-20261214-CHG799-D009-T2T3-NEGATIVE", psha="077d868640bc34936f35216c98217ee6bcaf765ad5afac4e0fa87f772c9677d9",
              slot=RET_ROOT + "RETURN_D009_CHG799_T2T3_NEGATIVE_20261214_V1.md", data=base64.b64decode(_T2T3),
              rsha="e99430709b13308adcb7d002630b7e754f874882e0fa9dc8495338592b863985", rbytes=874, verdict="HOLD"),
 "V20": dict(pid="PKT-20261215-D009-TASK275-V20-SIGNING-ASSURANCE-001", psha="d168160d81f4e774284edda68a30fb36789375648696e242c19a1414b7937ac8",
             slot=RET_ROOT + "RETURN_D009_TASK275_V20_SIGNING_ASSURANCE_20261215_v1.md", data=V20_EXCERPT, rsha=None, rbytes=None, verdict="HOLD"),
}
def mk(*keys, missing=()):
    pk = [({"id": FIX[k]["pid"], "expected_return": FIX[k]["slot"]}, FIX[k]["psha"]) for k in keys]
    st = Store({FIX[k]["slot"]: FIX[k]["data"] for k in keys if k not in missing})
    return pk, st

class Step1h(unittest.TestCase):
    def one(self, pkt, psha, store, state=None, now=NOW):
        return check_packet(pkt, psha, store, state or new_state(), now)
    def test_a_fixture_integrity(self):
        for k in ("T1T4", "T2T3"):
            self.assertEqual(sha256(FIX[k]["data"]), FIX[k]["rsha"]); self.assertEqual(len(FIX[k]["data"]), FIX[k]["rbytes"])
    def test_a_present_match(self):
        pk, st = mk("T1T4"); r = self.one(*pk[0], st)
        self.assertEqual((r["state"], r["bytes"], r["sha256"], r["status"], r["verdict_first"], r["verdict_last"]),
                         ("RETURN_PRESENT", 2061, FIX["T1T4"]["rsha"], "D009_ASSURANCE_COMPLETE", "PASS", "PASS"))
        self.assertEqual(st.reads, 1); self.assertFalse(r["accepted"]); self.assertIsNone(r["ppv_change"])
    def test_b_absent_waiting_one_read(self):
        pk, st = mk("T1T4", missing=("T1T4",)); r = self.one(*pk[0], st)
        self.assertEqual(r["state"], "WAITING"); self.assertEqual(st.reads, 1); self.assertNotIn("needs_you", r)
    def test_b_stale_needs_you_once(self):
        pk, st = mk("T1T4", missing=("T1T4",)); p = dict(pk[0][0], stale_after_utc="2026-12-16T00:00:00Z"); s = new_state()
        r1 = self.one(p, pk[0][1], st, s); r2 = self.one(p, pk[0][1], st, s)
        self.assertTrue(r1.get("needs_you")); self.assertNotIn("needs_you", r2)
    def test_c_header_other_packet(self):
        pk, st = mk("T1T4"); st.files[FIX["T1T4"]["slot"]] = FIX["T1T4"]["data"].replace(b"T1T4-POSITIVE.json", b"T9T9-OTHER.json")
        self.assertEqual(self.one(*pk[0], st)["state"], "RETURN_MISMATCH")
    def test_c_header_wrong_sha(self):
        pk, st = mk("T1T4"); st.files[FIX["T1T4"]["slot"]] = FIX["T1T4"]["data"].replace(b"fad3a59a", b"00000000")
        self.assertEqual(self.one(*pk[0], st)["state"], "RETURN_MISMATCH")
    def test_d_hold_recorded_not_accepted(self):
        pk, st = mk("T2T3"); r = self.one(*pk[0], st)
        self.assertEqual((r["state"], r["status"], r["verdict_first"], r["verdict_last"], r["accepted"]), ("RETURN_PRESENT", "NOT_REVIEWED", "HOLD", None, False))
    def test_e_no_slot_no_read(self):
        st = Store({}); r = self.one({"id": "P"}, "x" * 64, st)
        self.assertEqual((r["state"], st.reads), ("SKIPPED_NO_SLOT", 0))
    def test_f_replay_three_real(self):
        pk, st = mk("T1T4", "T2T3", "V20"); recs, s = run_cycle(pk, st, new_state(), NOW)
        self.assertEqual([r["state"] for r in recs], ["RETURN_PRESENT"] * 3)
        self.assertEqual([r["verdict_first"] for r in recs], ["PASS", "HOLD", "HOLD"])
        self.assertEqual((recs[0]["sha256"], recs[1]["sha256"]), (FIX["T1T4"]["rsha"], FIX["T2T3"]["rsha"]))
        self.assertEqual((s["checked"], s["present"], s["mismatch"]), (3, 3, 0)); self.assertEqual(st.reads, 3)
    def test_g_tampered_packet_sha_fails_closed(self):
        pk, st = mk("T1T4"); self.assertEqual(self.one(pk[0][0], "0" * 64, st)["state"], "RETURN_MISMATCH")
    def test_h_path_confinement(self):
        bad = ["../x.md", RET_ROOT + "../INBOX/PKT-X.json", "/etc/passwd", PKT_DIR + "RETURN_D009_X.md",
               RET_ROOT + "sub/RETURN_D009_X.md", RET_ROOT + "RETURN_D009_X.json", RET_ROOT + "RETURN_X.md",
               RET_ROOT + "RETURN_D009_x.md", RET_ROOT + "RETURN_D009_X.md\n", 42, ["a"]]
        for b in bad:
            st = Store({}); r = self.one({"id": "P", "expected_return": b}, "a" * 64, st)
            self.assertEqual((r["state"], st.reads), ("REJECTED_PATH", 0), repr(b))
    def test_i_slot_reuse_by_successor(self):
        st = Store({FIX["V20"]["slot"]: FIX["V20"]["data"]})
        r = self.one({"id": "PKT-20261215-D009-TASK275-V21R2-SIGNING-ASSURANCE-001", "expected_return": FIX["V20"]["slot"]}, "b" * 64, st)
        self.assertEqual(r["state"], "RETURN_MISMATCH")
    def test_j_read_budget(self):
        pk = [({"id": "P%d" % i, "expected_return": RET_ROOT + "RETURN_D009_P%d.md" % i}, "c" * 64) for i in range(7)]
        st = Store({}); recs, s = run_cycle(pk, st, new_state(), NOW)
        self.assertEqual((st.reads, s["waiting"], s["deferred"]), (5, 5, 2))
    def test_k_idempotent_after_consumption(self):
        pk, st = mk("T1T4"); s = new_state(); self.one(*pk[0], st, s); r = self.one(*pk[0], st, s)
        self.assertEqual((r["state"], st.reads), ("SKIPPED_CONSUMED", 1))
    def test_m_verdict_conflict(self):
        pk, st = mk("T2T3"); st.files[FIX["T2T3"]["slot"]] = FIX["T2T3"]["data"] + b"\nverdict: PASS"
        self.assertEqual(self.one(*pk[0], st)["state"], "RETURN_MISMATCH")
    def test_n_mismatch_is_not_consumed(self):
        pk, st = mk("T1T4"); s = new_state(); st.files[FIX["T1T4"]["slot"]] = FIX["T1T4"]["data"].replace(b"fad3a59a", b"00000000")
        self.one(*pk[0], st, s); self.assertEqual(len(s["consumed"]), 0)

MUTATIONS = [  # (name, old, new) ; each old string occurs first inside check_packet, above this table
 ("M1 drop packet-sha binding", "bind[2] == psha", "True"),
 ("M2 drop packet-path binding", 'bind[0] == PKT_DIR + str(pid) + ".json"', "True"),
 ("M3 drop path confinement", "if not path_ok(slot):", "if False:"),
 ("M4 mark accepted", '"accepted": False', '"accepted": True'),
 ("M5 drop read budget", 'state["reads"] >= state["budget"]', "False"),
 ("M6 drop consumed skip", 'if key in state["consumed"]:', "if False:"),
 ("M7 repeat needs_you", 'key not in state["needs_you"]', "True"),
 ("M8 drop verdict conflict", "conflict = vf and vl and vf != vl", "conflict = False"),
 ("M9 mismatch counted present", '"RETURN_PRESENT" if ok and not conflict else "RETURN_MISMATCH"', '"RETURN_PRESENT"'),
 ("M10 consume on mismatch", 'if rec["state"] == "RETURN_PRESENT": state["consumed"].add(key)', 'state["consumed"].add(key)'),
]

def mutate():
    import os, subprocess, tempfile
    src = open(__file__).read(); cut = src.index("MUTATIONS = [")
    base = subprocess.run([sys.executable, "-I", __file__], capture_output=True, text=True)
    assert base.returncode == 0, "baseline must be green before mutation"
    killed = 0
    for name, old, new in MUTATIONS:
        i = src.index(old); assert i < cut, name
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "h.py"); open(p, "w").write(src[:i] + new + src[i + len(old):])
            r = subprocess.run([sys.executable, "-I", p], capture_output=True, text=True)
        k = r.returncode != 0; killed += k; print(("KILLED  " if k else "SURVIVED"), name)
    print("mutations killed %d of %d" % (killed, len(MUTATIONS))); return 0 if killed == len(MUTATIONS) else 1

if __name__ == "__main__":
    if "--mutate" in sys.argv: sys.exit(mutate())
    unittest.main(verbosity=1)
