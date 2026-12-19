"""D009 independent retest: delegate runtime v3, nine cases + two positive controls. Deterministic: fixed clock, no timestamps."""
import hashlib, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import steward_delegate as S
import delegate_runtime as R

GRANT = open(os.path.join(HERE, "steward_delegation_grant_v0.1.json"), "rb").read()
GID = "SDG-20261219-001"
REVOKE = (json.dumps({"grant_id": GID, "revoked_by": "Phil"}) + "\n").encode()

def rat_for(raw):
    g = R.parse_grant(raw)
    return json.dumps({"grant_id": g["grant_id"], "grant_sha256": g["_sha256"], "ratified_by": "Phil", "steward_message_id": "cmsg_x"}).encode()

class Mem:
    def __init__(self, b=b""): self.b = b
    def read(self):
        if isinstance(self.b, Exception): raise self.b
        return self.b

class Env:
    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="d009_")
        self.now = ["2026-12-19T13:00:00Z"]
        self.grant, self.rat, self.rev = Mem(GRANT), Mem(rat_for(GRANT)), Mem(b"")
        self.rt = R.Runtime(os.path.join(self.tmp, "rt"), self.grant, self.rat, self.rev,
                            R.DirAnchors(os.path.join(self.tmp, "anchors")), clock=lambda: self.now[0])
    def call(self, n=1, **k):
        req = {"domain": "D004", "decision_class": "DC1_ORDER", "summary": "order", "reversible": True,
               "invoker": "claude_code_candidate", "request_id": "r%d" % n}
        req.update(k); return self.rt.invoke(req)
    def n(self):
        try: return len(open(self.rt.audit_path, "rb").read().splitlines())
        except FileNotFoundError: return 0

out = []
def rec(case, required, ok, **kw):
    out.append(json.dumps(dict(case=case, required=required, result="PASS" if ok else "FAIL", **kw), sort_keys=True))

def replay_case(case, mutate):
    e = Env(); first = e.call(); mutate(e); before = e.n(); r = e.call()
    rec(case, "refuse, executable=False, zero appended", r.get("executable") is False and "DECIDED_ALLOW" != r.get("outcome") and e.n() == before and first["executable"] is True,
        outcome=r.get("outcome"), executable=r.get("executable"), appended=e.n() - before)

# controls
e = Env(); a = e.call(); b = e.call(); g = e.rt.gate(a)
rec("C1_normal_replay", "previous decision, executable=True, zero appended", b.get("replayed") is True and b["executable"] is True and b["record_sha256"] == a["record_sha256"] and e.n() == 1, appended=e.n() - 1)
rec("C2_gate_current_record", "executable=True", g["executable"] is True)

replay_case("T1_replay_after_revocation", lambda e: setattr(e.rev, "b", REVOKE))
replay_case("T2_replay_unreadable_revocation", lambda e: setattr(e.rev, "b", OSError("unreadable")))
replay_case("T3_replay_malformed_revocation", lambda e: setattr(e.rev, "b", b"{not json\n"))
replay_case("T4_replay_after_validity_window", lambda e: e.now.__setitem__(0, "2027-02-01T00:00:00Z"))
def swap(e):
    g2 = json.loads(GRANT); g2["note"] = "swapped"; nb = json.dumps(g2).encode(); e.grant.b = nb; e.rat.b = rat_for(nb)
replay_case("T5_replay_after_grant_swap", swap)

# T6: a FRESH request is a decision attempt; refusal is audited (exactly one appended REFUSED/RECOMMEND_ONLY record), never executable
e = Env(); e.rev.b = REVOKE; before = e.n(); r = e.call()
rec("T6_fresh_request_after_revocation", "refuse, executable=False, exactly one audited non-allow record appended",
    r.get("executable") is False and r.get("outcome") != "DECIDED_ALLOW" and e.n() == before + 1, outcome=r.get("outcome"), executable=r.get("executable"), appended=e.n() - before)

def gate_case(case, make):
    e = Env(); a = e.call(); rcd = make(e, a); before = e.n(); g = e.rt.gate(rcd)
    rec(case, "gate executable=False, zero appended", g["executable"] is False and e.n() == before and a["executable"] is True, executable=g["executable"], appended=e.n() - before)

def revoked(e, a): e.rev.b = REVOKE; return a
gate_case("T7_gate_revoked_record", revoked)
gate_case("T8_gate_forged_record", lambda e, a: dict(a, record_sha256="0" * 64))
gate_case("T9_gate_altered_record", lambda e, a: dict(a, domain="D001"))

body = "\n".join(out) + "\n"
sys.stdout.write(body)
fails = sum(1 for l in out if '"result": "FAIL"' in l)
print("SUMMARY cases=%d fail=%d" % (len(out), fails))
print("OUTPUT_SHA256 " + hashlib.sha256(body.encode()).hexdigest())
