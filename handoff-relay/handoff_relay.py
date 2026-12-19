"""Handoff relay (candidate, offline-tested, non-authorising). Stdlib only.
Turns any filed candidate or relay brief into a verified, pinned handoff folder plus a per-owner create-only pointer chain
(stable 'latest'), and lands owner returns by exact path + packet hash. Writes nothing the Worker owns (INBOX, RETURNS, ledger, capsule):
consumption and route weights are PROPOSALS for the Worker. No credential is read or written; content that looks like a secret is refused.
Layout inside any sink (GitHub working tree, Working Memory mirror, local outbox):
  handoff/<owner>/<id>/<files>, BRIEF.md, SHA256SUMS, MANIFEST.json   (MANIFEST is the commit marker, written last)
  handoff/<owner>/POINTER_<seq>.json   create-only chain: {seq, handoff_id, manifest_sha256, prev_pointer_sha256}
  handoff/<owner>/LATEST.json          optional mirror, only on sinks that allow replace; readers never trust it alone."""
import hashlib, json, os, re, tempfile

def sha(b): return hashlib.sha256(b).hexdigest()
def canon(o): return (json.dumps(o, sort_keys=True, indent=1) + "\n").encode()
OWNER_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
SECRET_RE = re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._~+/=-]{20,}|"
                       r"\bX-[A-Za-z0-9-]{3,60}\s*[:=]\s*[A-Za-z0-9_+/=.-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")

class SinkError(Exception):
    def __init__(self, msg, kind="error"): super().__init__(msg); self.kind = kind
class Conflict(SinkError):
    def __init__(self, msg): super().__init__(msg, "conflict")
class SecretRefused(Exception): pass

class DirSink:
    """Create-only directory sink. put -> 'created' | 'exists_identical'; differing bytes at an existing path -> Conflict (never overwrite)."""
    def __init__(self, name, root, weight=0, replace=True):
        self.name, self.root, self.weight, self.replace_ok = name, root, weight, replace; os.makedirs(root, exist_ok=True)
    def _p(self, rel): return os.path.join(self.root, rel)
    def get(self, rel):
        try:
            with open(self._p(rel), "rb") as f: return f.read()
        except FileNotFoundError: return None
    def put(self, rel, b):
        p = self._p(rel); cur = self.get(rel)
        if cur is not None:
            if cur == b: return "exists_identical"
            raise Conflict(f"{rel} exists with different bytes")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p)); os.write(fd, b); os.fsync(fd); os.close(fd); os.replace(tmp, p)
        return "created"
    def replace(self, rel, b):
        if not self.replace_ok: raise SinkError("replace not allowed on this sink", "denied")
        p = self._p(rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p)); os.write(fd, b); os.fsync(fd); os.close(fd); os.replace(tmp, p)
    def list(self, rel):
        try: return sorted(os.listdir(self._p(rel)))
        except FileNotFoundError: return []

def make_manifest(owner, files, brief, expected_return, alternates=(), note=""):
    """Content-addressed: no timestamps, so identical content always yields the identical id and bytes (idempotent re-publish)."""
    if not OWNER_RE.match(owner): raise ValueError("bad owner slug")
    fl = []
    for n, b in sorted(files.items()):
        if not NAME_RE.match(n) or n in ("MANIFEST.json", "SHA256SUMS", "BRIEF.md"): raise ValueError("bad file name " + n)
        fl.append({"name": n, "bytes": len(b), "sha256": sha(b)})
    core = {"owner": owner, "files": fl, "brief_sha256": sha(brief.encode()), "expected_return": expected_return,
            "expected_return_alternates": list(alternates), "note": note}
    hid = "HO-" + sha(canon(core))[:16]
    return dict(core, handoff_id=hid, return_binding_line=None)  # binding line filled once manifest sha is known (see binding_line)

def binding_line(owner, hid, manifest_sha):
    """The one header line an owner puts at the top of their return so it binds to exactly this handoff."""
    return f"packet: handoff/{owner}/{hid}/MANIFEST.json sha256 {manifest_sha}"

def refuse_secrets(files, brief):
    for n, b in list(files.items()) + [("BRIEF.md", brief.encode())]:
        m = SECRET_RE.search(b.decode("utf-8", "replace"))
        if m: raise SecretRefused(f"{n}: credential-like content refused (rotate it if it was ever pasted)")

def _folder_files(man, files, brief):
    out = dict(files); out["BRIEF.md"] = brief.encode()
    sums = "".join(f"{sha(b)}  {n}\n" for n, b in sorted(out.items())).encode(); out["SHA256SUMS"] = sums
    mb = canon(man); return out, mb

def verify_folder(sink, owner, hid):
    """Re-hash a committed folder from a sink. Returns (ok, manifest, manifest_sha, problems). MANIFEST missing = not committed."""
    base = f"handoff/{owner}/{hid}"; mb = sink.get(base + "/MANIFEST.json")
    if mb is None: return False, None, None, ["no MANIFEST (uncommitted or absent)"]
    try: man = json.loads(mb)
    except Exception: return False, None, None, ["MANIFEST unparseable"]
    probs = []
    if man.get("handoff_id") != hid or man.get("owner") != owner: probs.append("manifest identity mismatch")
    for f in man.get("files", []):
        b = sink.get(f"{base}/{f['name']}")
        if b is None: probs.append("missing " + f["name"])
        elif len(b) != f["bytes"] or sha(b) != f["sha256"]: probs.append("hash mismatch " + f["name"])
    br = sink.get(base + "/BRIEF.md")
    if br is None or sha(br) != man.get("brief_sha256"): probs.append("BRIEF.md missing or mismatch")
    sums = sink.get(base + "/SHA256SUMS")
    if sums is None: probs.append("SHA256SUMS missing")
    return (not probs), man, sha(mb), probs

def _pointers(sink, owner):
    out = {}
    for n in sink.list(f"handoff/{owner}"):
        m = re.match(r"^POINTER_(\d{6})\.json$", n)
        if m: out[int(m.group(1))] = n
    return out

def read_chain(sink, owner):
    """Valid pointer chain on one sink: contiguous from the first, each prev hash matching, each folder verified. Returns list of (seq,pointer) valid prefix + problems."""
    ptrs = _pointers(sink, owner); chain, probs, prev = [], [], None
    for seq in sorted(ptrs):
        b = sink.get(f"handoff/{owner}/{ptrs[seq]}")
        try: p = json.loads(b)
        except Exception: probs.append(f"pointer {seq} unparseable"); break
        if p.get("seq") != seq or p.get("owner") != owner: probs.append(f"pointer {seq} identity"); break
        if p.get("prev_pointer_sha256") != prev: probs.append(f"pointer {seq} chain break"); break
        ok, man, msha, fp = verify_folder(sink, owner, p.get("handoff_id", ""))
        if not ok or msha != p.get("manifest_sha256"): probs.append(f"pointer {seq} folder unverified: {fp or 'manifest sha differs'}"); break
        chain.append((seq, p)); prev = sha(b)
    return chain, probs

class RouteStats:
    """Route-ledger rule from MESH_QUEUE/CURRENT.md: success +0.15 (cap 1.0), failure x0.5, highest weight first. Proposal only: the Worker is the ledger writer."""
    def __init__(self): self.w = {}
    def weight(self, n): return self.w.get(n, 1.0)
    def ok(self, n): self.w[n] = round(min(1.0, self.weight(n) + 0.15), 6)
    def fail(self, n): self.w[n] = round(self.weight(n) * 0.5, 6)
    def order(self, sinks): return sorted(sinks, key=lambda s: (-self.weight(s.name), getattr(s, "weight", 0)))
    def proposal(self): return {"proposal_only": True, "weights": dict(self.w)}

def _write_verified(sink, rel, b):
    r = sink.put(rel, b)
    back = sink.get(rel)
    if back is None or back != b: raise SinkError(f"readback mismatch {rel}", "integrity")
    return r

def publish_to_sink(sink, owner, hid, folder_files, mb, seq_hint=None):
    """One sink: data files, SHA256SUMS, MANIFEST last, verify, then pointer. Idempotent: an already-committed identical handoff gets no new pointer."""
    base = f"handoff/{owner}/{hid}"
    for n, b in sorted(folder_files.items()): _write_verified(sink, f"{base}/{n}", b)
    _write_verified(sink, base + ".BINDING.txt", (binding_line(owner, hid, sha(mb)) + "\n").encode())  # beside the folder: the line an owner pastes first in a return
    _write_verified(sink, base + "/MANIFEST.json", mb)
    ok, man, msha, probs = verify_folder(sink, owner, hid)
    if not ok: raise SinkError("verify failed: " + "; ".join(probs), "integrity")
    chain, _ = read_chain(sink, owner)
    if any(p["handoff_id"] == hid for _, p in chain): return {"pointer": "existing", "seq": [s for s, p in chain if p["handoff_id"] == hid][0]}
    for _ in range(8):  # create-only seq race: bump and retry
        ptrs = _pointers(sink, owner); seq = (max(ptrs) if ptrs else 0) + 1
        prev = sha(sink.get(f"handoff/{owner}/{ptrs[max(ptrs)]}")) if ptrs else None
        pb = canon({"owner": owner, "seq": seq, "handoff_id": hid, "manifest_sha256": msha, "prev_pointer_sha256": prev,
                    "expected_return": man["expected_return"], "binding_line": binding_line(owner, hid, msha)})
        try: _write_verified(sink, f"handoff/{owner}/POINTER_{seq:06d}.json", pb)
        except Conflict: continue
        if getattr(sink, "replace_ok", False):
            try: sink.replace(f"handoff/{owner}/LATEST.json", pb)
            except SinkError: pass
        return {"pointer": "created", "seq": seq}
    raise SinkError("pointer seq race not resolved", "conflict")

def publish(owner, files, brief, expected_return, sinks, stats=None, outbox=None, alternates=(), note=""):
    """Publish to every reachable sink (best route first). Success = at least one sink fully verified. Failures never abort the others.
    If every sink fails the handoff is kept in the local outbox (nothing lost, nothing sent) and drain() retries it."""
    stats = stats or RouteStats(); refuse_secrets(files, brief)
    man = make_manifest(owner, files, brief, expected_return, alternates, note); hid = man["handoff_id"]
    folder_files, mb = _folder_files(man, files, brief)
    res = {"handoff_id": hid, "manifest_sha256": sha(mb), "binding_line": binding_line(owner, hid, sha(mb)), "sinks": {}}
    for s in stats.order(sinks):
        try: res["sinks"][s.name] = dict(status="OK", **publish_to_sink(s, owner, hid, folder_files, mb)); stats.ok(s.name)
        except Exception as e: res["sinks"][s.name] = {"status": "FAILED", "kind": getattr(e, "kind", "error"), "why": str(e)[:120]}; stats.fail(s.name)
    ok = [n for n, r in res["sinks"].items() if r["status"] == "OK"]
    res["status"] = "PUBLISHED" if ok else "ALL_SINKS_FAILED"; res["lagging"] = [n for n in res["sinks"] if n not in ok]
    if not ok and outbox is not None:
        for n, b in folder_files.items(): outbox.put(f"pending/{owner}/{hid}/{n}", b)
        outbox.put(f"pending/{owner}/{hid}/MANIFEST.json", mb); res["outbox"] = f"pending/{owner}/{hid}"
    res["route_weights_proposal"] = stats.proposal(); return res

def resolve_latest(owner, sinks, stats=None):
    """Highest fully-verified pointer across all reachable sinks; a corrupt or stale sink is skipped, never trusted, and reported as lag."""
    stats = stats or RouteStats(); best, seen = None, {}
    for s in stats.order(sinks):
        try: chain, probs = read_chain(s, owner)
        except Exception as e: stats.fail(s.name); seen[s.name] = {"status": "UNREACHABLE", "why": str(e)[:100]}; continue
        stats.ok(s.name) if chain or not probs else stats.fail(s.name)
        top = chain[-1] if chain else None; seen[s.name] = {"status": "OK" if not probs else "PARTIAL", "top_seq": top[0] if top else 0, "problems": probs}
        if top and (best is None or top[0] > best[0]): best = (top[0], top[1], s.name)
    if best is None: return {"status": "NONE_VERIFIED", "sources": seen}
    for n, r in seen.items(): r["lag"] = best[0] - r.get("top_seq", 0) if r["status"] != "UNREACHABLE" else None
    return {"status": "OK", "owner": owner, "seq": best[0], "handoff_id": best[1]["handoff_id"], "manifest_sha256": best[1]["manifest_sha256"],
            "expected_return": best[1]["expected_return"], "from": best[2], "sources": seen}

def reconcile(owner, sinks, stats=None):
    """Repair lagging sinks by copying verified folders and pointers from the best verified chain, create-only. No duplicate effect: identical bytes are no-ops."""
    stats = stats or RouteStats(); chains = {}
    for s in sinks:
        try: chains[s.name] = (s,) + read_chain(s, owner)
        except Exception: pass
    if not chains: return {"status": "NO_REACHABLE_SINK"}
    src = max(chains.values(), key=lambda c: len(c[1]))[0]; chain = max(chains.values(), key=lambda c: len(c[1]))[1]; fixed = {}
    for s in sinks:
        if s is src: continue
        try:
            for seq, p in chain:
                hid = p["handoff_id"]; base = f"handoff/{owner}/{hid}"
                man = json.loads(src.get(base + "/MANIFEST.json"))
                for n in [f["name"] for f in man["files"]] + ["BRIEF.md", "SHA256SUMS"]: _write_verified(s, f"{base}/{n}", src.get(f"{base}/{n}"))
                _write_verified(s, base + "/MANIFEST.json", src.get(base + "/MANIFEST.json"))
                _write_verified(s, f"handoff/{owner}/POINTER_{seq:06d}.json", src.get(f"handoff/{owner}/POINTER_{seq:06d}.json"))
            fixed[s.name] = "SYNCED"; stats.ok(s.name)
        except Exception as e: fixed[s.name] = f"FAILED: {str(e)[:100]}"; stats.fail(s.name)
    return {"status": "OK", "source": src.name, "sinks": fixed}

def drain(outbox, sinks, stats=None):
    """Retry handoffs held in the local outbox; publish is idempotent so a retry never duplicates."""
    done = []
    root = os.path.join(outbox.root, "pending")
    for owner in (os.listdir(root) if os.path.isdir(root) else []):
        for hid in sorted(os.listdir(os.path.join(root, owner))):
            base = f"pending/{owner}/{hid}"; mb = outbox.get(base + "/MANIFEST.json"); man = json.loads(mb)
            files = {f["name"]: outbox.get(f"{base}/{f['name']}") for f in man["files"]}; brief = outbox.get(base + "/BRIEF.md").decode()
            r = publish(owner, files, brief, man["expected_return"], sinks, stats, None, man.get("expected_return_alternates", ()), man.get("note", ""))
            if r["status"] == "PUBLISHED":
                for n in os.listdir(os.path.join(root, owner, hid)): os.remove(os.path.join(root, owner, hid, n))
                os.rmdir(os.path.join(root, owner, hid)); done.append(hid)
    return done
