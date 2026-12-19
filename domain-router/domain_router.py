"""Domain router: change request -> owner domain(s) -> ordered hops -> verified outcome, with no Steward transport.

OFFLINE, READ-ONLY, PROPOSAL-ONLY. It resolves owners, builds the hop plan, and on each tick reads exact return paths
(never lists RETURNS) to compute where every item is and what the next move is. It writes nothing: the Worker is the only
state writer, D007 releases protected effects, D009 assures. Routing never confers authority.

Reuses: handoff-relay return landing convention (binding line 'packet: <path> sha256 <hex>', dedupe sha256(id+return sha)),
closed-loop level words (candidate/filed/dispatched/consumed/installed/tested/accepted/realised), domain-routing skill tie-break.
"""
import hashlib, json, os, re
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
LEVELS = ["candidate", "filed", "dispatched", "consumed", "released", "installed", "tested", "tested_independent", "accepted", "realised"]
BIND = re.compile(r"^packet:\s*(\S+)\s+sha256\s+([0-9a-f]{64})\s*$", re.I)


def load_table(path=None):
    with open(path or os.path.join(HERE, "domain_routing_table_v0.2.json"), encoding="utf-8") as f:
        t = json.load(f)
    t["_by"] = {d["code"]: d for d in t["domains"]}
    return t


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def classify(item, table):
    """Return (primary, dependents, reason). Explicit item['domain'] wins; else keyword score; ties by table order; none -> gap to D001.
    Never creates a domain. Items spanning domains name ONE primary plus dependents."""
    by = table["_by"]
    explicit = item.get("domain")
    if explicit is not None:
        if explicit not in by:
            return table["gap_route"], [], f"unknown domain {explicit!r}: refused, flagged as gap to {table['gap_route']}"
        dep = [d for d in item.get("depends_on", []) if d in by and d != explicit]
        return explicit, dep, "explicit"
    text = (item.get("title", "") + " " + item.get("text", "")).lower()
    scores = {c: sum(1 for k in d["keywords"] if k in text) for c, d in by.items()}
    hit = {c: s for c, s in scores.items() if s > 0}
    if not hit:
        return table["gap_route"], [], "no domain matched: gap flagged to D001 (not force-fitted)"
    order = table["tie_break_order"]
    ranked = sorted(hit, key=lambda c: (-hit[c], order.index(c)))
    return ranked[0], ranked[1:3], "keyword"


def triggers(item):
    """Mandatory D007/D009 triggers only (SOLUTION FIRST, ROUTING). UIQ never decides whether a trigger applies."""
    t = item.get("triggers", {})
    protected = bool(t.get("protected_effect") or t.get("beyond_cr"))
    rights = bool(t.get("authority_change") or t.get("rights_change") or t.get("risk_change") or t.get("evidence_change"))
    claim = bool(t.get("release_claim") or t.get("acceptance_claim"))
    return {"d007": protected or rights or bool(t.get("release_claim")),
            "d009": claim or protected or rights, "protected_effect": protected, "rights_or_authority": rights, "claim": claim}


def packet_id(item):
    canon = json.dumps({k: item[k] for k in sorted(item) if not k.startswith("_")}, sort_keys=True, separators=(",", ":"))
    return "PK-" + sha(canon)[:16]


def _ret_path(table, work_object, domain, slug, day, n=1):
    d = table["_by"][domain]
    return (table["return_root"].format(work_object=work_object) +
            table["return_name"].format(domain=domain, slug=slug, yyyymmdd=day, n=n))


def plan(item, table, day="20261219"):
    """Ordered hops. Every hop has one owner domain, an exact expected return path and the binding line the return must start with."""
    primary, deps, why = classify(item, table)
    trg = triggers(item)
    by = table["_by"]
    wo = item.get("work_object", "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001")
    pid = packet_id(item)
    slug = re.sub(r"[^A-Z0-9]+", "_", item.get("slug", item.get("title", "ITEM")).upper()).strip("_")[:40] or "ITEM"
    hops = []

    def hop(stage, domain, level, mandatory=True):
        d = by[domain]
        manifest = sha(pid + stage + domain)
        hops.append({"stage": stage, "domain": domain, "owner_seat": d["owner"]["seat"], "owner_confidence": d["owner"]["confidence"],
                     "executor_seat": (d.get("working_seat") or {}).get("seat"),
                     "level_on_return": level, "mandatory": mandatory,
                     "expected_return": _ret_path(table, wo, domain, f"{slug}_{stage}", day),
                     "binding_line": table["binding_line"].format(owner=domain.lower(), handoff_id=pid, manifest_sha256=manifest),
                     "manifest_sha256": manifest})

    hop("S1_INTAKE", table["gap_route"], "candidate")
    hop("S2_BUILD", primary, "tested")
    ho = by[primary].get("handoff")
    if item.get("use_handoff") and ho:   # reuse an already published pinned handoff instead of minting a new path
        h2 = hops[-1]
        h2["expected_return"] = ho["expected_return"]; h2["manifest_sha256"] = ho["manifest_sha256"]
        h2["binding_line"] = table["binding_line"].format(owner=primary.lower(), handoff_id=ho["id"], manifest_sha256=ho["manifest_sha256"])
        h2["handoff_id"] = ho["id"]
        hops[0]["satisfied_by"] = "published pointer " + ho["id"]   # intake already done by the published handoff; no second intake hop
    if item.get("needs_ruling") or why.startswith("no domain") or why.startswith("unknown"):
        hop("S3_OWNER_RULING", primary if not why.startswith(("no domain", "unknown")) else table["gap_route"], "filed", False)
    if trg["d007"]:
        hop("S4_RELEASE", "D007", "released", True)
        hop("S5_EXECUTE", "D007", "installed", True)
    if trg["d009"]:
        hop("S6_ASSURE", "D009", "tested_independent", True)
    hop("S7_CONSUME", "D010", "consumed")
    hop("S8_ACCEPT", item.get("acceptor_domain", "D006"), "accepted")
    return {"packet_id": pid, "primary": primary, "dependents": deps, "classification": why, "triggers": trg, "work_object": wo, "hops": hops,
            "rule": "no hop may be skipped by urgency; optional hops exist only where a mandatory trigger applies; owner gaps are listed, never silently reassigned"}


def owner_gaps(plan_):
    return [h for h in plan_["hops"] if h["owner_confidence"] in ("OWNER_GAP", "UNCERTAIN", "UNVERIFIED")]


def bound(b):
    for l in b.decode("utf-8", "replace").splitlines()[:30]:
        m = BIND.match(l.strip())
        if m:
            return m.group(1), m.group(2).lower()
    return None


class NotFound(Exception):
    pass


def check_hop(h, read, consumed):
    """Exact-path read only. A read error is UNVERIFIED, never 'absent'. A return not bound to this hop's manifest is held."""
    try:
        b = read(h["expected_return"])
    except NotFound:
        return {"status": "PENDING", "why": "nothing at the exact path (not proof of absence if the reader cannot see it)"}
    except Exception as e:
        return {"status": "UNVERIFIED_NOT_RETRIEVED", "why": str(e)[:100]}
    rs = sha(b)
    bp = bound(b)
    base = {"return_sha256": rs, "bytes": len(b)}
    if bp is None:
        return dict(base, status="UNBOUND", why="no packet binding line; held, not consumed")
    if bp[1] != h["manifest_sha256"]:
        return dict(base, status="BOUND_TO_OTHER", why="binding hash differs; not consumed")
    key = sha(h["manifest_sha256"] + rs)
    if key in consumed:
        return dict(base, status="ALREADY_CONSUMED", key=key)
    return dict(base, status="RETURN_PRESENT_VERIFIED", key=key)


def tick(items, table, read, consumed, now, state=None, stall_main_h=24, stall_other_h=72, day="20261219"):
    """One controller pass. state[packet_id] = {'since': iso, 'hops': {stage: status}}. Returns per-item position, next action, stalls
    and proposals. Level reported = highest level whose hop is RETURN_PRESENT_VERIFIED/ALREADY_CONSUMED; never rounded up."""
    state = state if state is not None else {}
    out = []
    for item in items:
        p = plan(item, table, day)
        st = state.setdefault(p["packet_id"], {"since": item.get("since", now), "hops": {}})
        level, nxt, blocked = "none", None, []
        for h in p["hops"]:
            r = {"status": "ALREADY_CONSUMED"} if h.get("satisfied_by") else check_hop(h, read, consumed)
            st["hops"][h["stage"]] = r["status"]
            if r["status"] in ("RETURN_PRESENT_VERIFIED", "ALREADY_CONSUMED"):
                if level == "none" or LEVELS.index(h["level_on_return"]) > LEVELS.index(level):
                    level = h["level_on_return"]
                if r["status"] == "RETURN_PRESENT_VERIFIED":
                    consumed[r["key"]] = p["packet_id"]
                continue
            if nxt is None and h["mandatory"]:
                nxt = {"stage": h["stage"], "domain": h["domain"], "owner_seat": h["owner_seat"], "executor_seat": h.get("executor_seat"), "status": r["status"],
                       "action": f"{h['domain']} working seat files return at {h['expected_return']} starting with the binding line",
                       "binding_line": h["binding_line"]}
            if r["status"] in ("UNBOUND", "BOUND_TO_OTHER", "UNVERIFIED_NOT_RETRIEVED"):
                blocked.append({"stage": h["stage"], **r})
        age_h = (datetime.fromisoformat(now.replace("Z", "+00:00")) - datetime.fromisoformat(st["since"].replace("Z", "+00:00"))).total_seconds() / 3600
        limit = stall_main_h if item.get("main_path") else stall_other_h
        gaps = owner_gaps(p) if nxt and nxt["stage"] in [h["stage"] for h in owner_gaps(p)] else []
        out.append({"packet_id": p["packet_id"], "title": item.get("title"), "primary": p["primary"], "level": level,
                    "complete": nxt is None, "next": nxt, "blocked": blocked, "age_h": round(age_h, 1),
                    "stalled": nxt is not None and age_h >= limit,
                    "owner_gap_on_next": bool(gaps),
                    "escalation": ("Steward: name an owner for " + nxt["domain"]) if gaps else None})
    return out


def render(results):
    lines = ["# Domain router tick", ""]
    for r in results:
        lines.append(f"- {r['packet_id']} {r['title']}: primary {r['primary']}, level {r['level']}, "
                     + ("COMPLETE" if r["complete"] else f"next {r['next']['stage']} at {r['next']['domain']} ({r['next']['status']})")
                     + (", STALLED" if r["stalled"] else "") + (f", ESCALATE: {r['escalation']}" if r["escalation"] else ""))
    return "\n".join(lines) + "\n"
