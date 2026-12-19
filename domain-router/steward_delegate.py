"""Agentic Steward: delegated decisions on Phil's behalf, inside bounds Phil ratifies. OFFLINE, proposal-only, stdlib only.

Principles (from the Steward ruling and the kernel): the Steward owns every domain by default; AI creates no authority; the delegate
decides only inside a grant that Phil ratified by sha256; protected effects are never released by the delegate (D007 releases,
D009 assures); every decision leaves a hash-chained audit record; silence is never consent; unknown means escalate.

Modes: DECIDE (grant ratified, valid, not revoked) or RECOMMEND_ONLY (anything else: the same evaluation runs and is recorded, but the
outcome is a recommendation, not a decision).
"""
import hashlib, json, os
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OUTCOMES = ("DECIDED_ALLOW", "ESCALATE_STEWARD", "ROUTE_D007", "ROUTE_D009", "REFUSED")


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def load_grant(path=None):
    p = path or os.path.join(HERE, "steward_delegation_grant_v0.1.json")
    raw = open(p, "rb").read()
    g = json.loads(raw)
    g["_sha256"] = sha(raw)
    return g


def _t(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def mode(grant, ratification, revocations, now):
    """DECIDE only when: ratification names this grant id and exact sha256, cites a Steward message id, is by the grantor; the grant is within its
    validity window; and no revocation names it. Anything else: RECOMMEND_ONLY with the reason."""
    gid = grant["grant_id"]
    if any(r.get("grant_id") == gid for r in (revocations or [])):
        return "RECOMMEND_ONLY", "revoked"
    if not ratification:
        return "RECOMMEND_ONLY", "not ratified"
    if ratification.get("grant_id") != gid or ratification.get("grant_sha256") != grant["_sha256"]:
        return "RECOMMEND_ONLY", "ratification does not match this exact grant file"
    if ratification.get("ratified_by") != "Phil" or not ratification.get("steward_message_id"):
        return "RECOMMEND_ONLY", "ratification lacks the Steward's own message id"
    if not (_t(grant["valid_from"]) <= _t(now) < _t(grant["valid_until"])):
        return "RECOMMEND_ONLY", "outside validity window"
    return "DECIDE", "ratified and valid"


def evaluate(req, grant, state=None):
    """Pure rule evaluation. Returns (outcome, rule_ids, reason). Order matters: Steward-only and protected effects before delegable classes."""
    state = state if state is not None else {"decisions_today": 0}
    rules = []
    if req.get("domain") not in grant["domains"]:
        return "REFUSED", ["R00_UNKNOWN_DOMAIN"], "domain not in the registry; the delegate never creates a domain"
    tags = set(req.get("touches", []))
    hit = tags & set(grant["steward_only_tags"])
    if hit:
        return "ESCALATE_STEWARD", ["R01_STEWARD_ONLY:" + t for t in sorted(hit)], "Steward-only: " + ", ".join(sorted(hit))
    if req.get("protected_effect") or req.get("release_claim"):
        return "ROUTE_D007", ["R02_PROTECTED_EFFECT"], "protected effect or release claim: request D007 release; the delegate never releases"
    if req.get("acceptance_claim"):
        return "ROUTE_D009", ["R03_ACCEPTANCE_CLAIM"], "acceptance claim: independent D009 assurance required"
    if req.get("reversible") is not True and grant["limits"]["reversible_only"]:
        return "ESCALATE_STEWARD", ["R04_NOT_PROVEN_REVERSIBLE"], "reversibility not stated true; unknown escalates"
    if req.get("external") or req.get("spend", 0) > grant["limits"]["spend_cap_usd"]:
        return "ESCALATE_STEWARD", ["R05_EXTERNAL_OR_SPEND"], "external commitment or spend above cap"
    cls = req.get("decision_class")
    if cls not in grant["delegable_classes"]:
        return "ESCALATE_STEWARD", ["R06_CLASS_NOT_DELEGABLE"], f"decision class {cls!r} is not delegated"
    if cls == "DC4_CR_CHANGE":
        if not req.get("within_cr") or not req.get("test_evidence") or req.get("new_right"):
            return "ESCALATE_STEWARD", ["R07_CR_CHANGE_CONDITIONS"], "CR change needs an approved CR id, test evidence and no new right"
    if state["decisions_today"] >= grant["limits"]["max_decisions_per_day"]:
        return "ESCALATE_STEWARD", ["R08_RATE_LIMIT"], "daily decision limit reached"
    return "DECIDED_ALLOW", ["R09_WITHIN_GRANT:" + cls], "within delegated class, reversible, no protected effect, no Steward-only tag"


def decide(req, grant, ratification, revocations, now, chain, state=None, extra=None):
    """Evaluate, then record. Outcome is a decision only in DECIDE mode; otherwise it is a recommendation (would_be). Appends to chain."""
    state = state if state is not None else {"decisions_today": 0}
    m, mwhy = mode(grant, ratification, revocations, now)
    outcome, rules, why = evaluate(req, grant, state)
    final = outcome
    if m != "DECIDE" and outcome == "DECIDED_ALLOW":
        final = "RECOMMEND_ONLY"
    if m == "DECIDE" and outcome == "DECIDED_ALLOW":
        state["decisions_today"] += 1
    rec = {"at": now, "grant_id": grant["grant_id"], "grant_sha256": grant["_sha256"], "mode": m, "mode_reason": mwhy,
           "request_sha256": sha(json.dumps(req, sort_keys=True, separators=(",", ":"))), "domain": req.get("domain"),
           "summary": req.get("summary", "")[:200], "evaluation": outcome, "outcome": final, "rules": rules, "reason": why,
           "acts_as": "AGENTIC_STEWARD on behalf of Phil (Steward)", "authority_note": "no authority created; decision exists only inside the ratified grant"}
    if final == "ESCALATE_STEWARD":
        rec["steward_card"] = card(req, rules, why)
    if extra:
        rec.update({k: v for k, v in extra.items() if k not in rec})   # runtime fields bound into the hashed record
    return append(chain, rec)


def card(req, rules, why):
    return {"question": ("Decide: " + req.get("summary", "")[:90]).strip(), "why_steward_only": why, "rules": rules,
            "options": ["Approve", "Decline", "Delegate with new bounds"], "recommended": "Approve" if req.get("recommend", "Approve") == "Approve" else req["recommend"]}


def append(chain, rec):
    prev = chain[-1]["record_sha256"] if chain else "0" * 64
    rec = dict(rec, prev_sha256=prev)
    rec["record_sha256"] = sha(json.dumps({k: v for k, v in rec.items() if k != "record_sha256"}, sort_keys=True, separators=(",", ":")))
    chain.append(rec)
    return rec


def verify_chain(chain):
    prev = "0" * 64
    for i, r in enumerate(chain):
        body = {k: v for k, v in r.items() if k != "record_sha256"}
        if r.get("prev_sha256") != prev or r.get("record_sha256") != sha(json.dumps(body, sort_keys=True, separators=(",", ":"))):
            return False, i
        prev = r["record_sha256"]
    return True, None


def to_jsonl(chain):
    return "".join(json.dumps(r, sort_keys=True) + "\n" for r in chain)
