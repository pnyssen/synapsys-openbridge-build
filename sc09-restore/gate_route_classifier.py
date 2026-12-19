"""Offline classifier: why a waiting packet is not Worker-actionable, and what transport it needs.

Read-only. Mirrors the observed QUEUE_GATE result (worker_actionable = null) and adds the missing
distinction: ROUTE_WAITING (addressed to another lane, needs a delivery/return leg) vs
WORKER_ACTIONABLE vs UNADDRESSED. It never writes state and grants no authority.
"""
import json, re, sys

WORKER_LANES = {"worker", "mesh_queue_worker", "claude_worker"}
OWNER_LANES = {"d002", "d004", "d007", "d009", "hub", "evolve", "claude_code"}

def lane_of(goal: str):
    m = re.match(r"^\s*EXECUTOR:\s*([A-Za-z0-9_]+)", goal or "")
    return m.group(1).lower() if m else None

def target_hint(pkt: dict):
    t = (pkt.get("target_lane") or "").lower()
    for k in ("d002", "d007", "d009"):
        if re.search(r"\b" + k + r"\b", t):
            return k
    if "owner" in t:
        return "context_owner"
    return None

TRIAD = {"d002", "d007", "d009"}

def classify(pkt: dict) -> dict:
    lane = lane_of(pkt.get("goal", ""))
    hint = target_hint(pkt)
    if pkt.get("_unreadable"):
        cls, leg = "UNREADABLE", "packet body unreadable or not JSON; evidence incomplete, nothing is inferred"
    elif lane and lane not in WORKER_LANES and lane not in OWNER_LANES:
        cls, leg = "AMBIGUOUS", f"unknown executor {lane}; not routed until the owner lane is named"
    elif (lane in OWNER_LANES and lane in TRIAD and hint in TRIAD and hint != lane) or (lane in WORKER_LANES and hint in TRIAD):
        cls, leg = "AMBIGUOUS", f"goal executor {lane} conflicts with target_lane {hint}; not routed until reconciled"
    elif lane in WORKER_LANES:
        cls, leg = "WORKER_ACTIONABLE", "none"
    elif lane in OWNER_LANES:
        cls, leg = "ROUTE_WAITING", f"deliver to {lane} then land return at expected_return"
    elif lane is None and hint:
        cls, leg = "ROUTE_WAITING_UNMARKED", f"packet names {hint} in target_lane but goal has no EXECUTOR prefix; owner must be marked before delivery"
    elif lane is None:
        cls, leg = "UNADDRESSED", "no EXECUTOR prefix and no recognised target lane"
    return {"id": pkt.get("id"), "executor": lane, "target_hint": hint, "class": cls,
            "needed_leg": leg, "expected_return": pkt.get("expected_return")}

def summarize(pkts):
    rows = [classify(p) for p in pkts]
    return {"worker_actionable": sum(r["class"] == "WORKER_ACTIONABLE" for r in rows),
            "route_waiting": sum(r["class"].startswith("ROUTE_WAITING") for r in rows),
            "unaddressed": sum(r["class"] == "UNADDRESSED" for r in rows),
            "ambiguous": sum(r["class"] == "AMBIGUOUS" for r in rows), "unreadable": sum(r["class"] == "UNREADABLE" for r in rows), "rows": rows}

if __name__ == "__main__":
    print(json.dumps(summarize([json.load(open(p)) for p in sys.argv[1:]]), indent=2))
