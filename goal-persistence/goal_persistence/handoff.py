"""How checker output reaches the Worker: as a CANDIDATE consumed by exact path + sha256.

The checker never writes Capsule, TRACE or queue state. It writes one immutable, content-addressed
candidate file (create-only) to an output folder (WM 05_AI_RETURNS_HASHED mirror or handoff folder).
The Worker, at a FULL run, reads that exact path, recomputes sha256, and decides. This module holds the
reference implementation of both sides so the contract is testable.
"""
import os

from .canon import sha256_bytes, sha256_obj, parse_ts
from .checker import check, dumps_candidate

REQUIRED_KEYS = ("schema", "checker_version", "authority", "as_of", "valid_until", "input_state_sha256",
                 "summary", "goals", "recovery")


def emit_candidate(state, out_dir, now):
    """Create-only write. Identical input+time => identical bytes => same name => no new effect."""
    cand = check(state, now)
    data = dumps_candidate(cand)
    name = "GP_CANDIDATE_%s_%s.json" % (cand["evaluated_at"].replace("-", "").replace(":", ""),
                                         cand["input_state_sha256"][:8])
    path = os.path.join(out_dir, name)
    if os.path.exists(path):
        with open(path, "rb") as fh:
            if fh.read() != data:
                raise FileExistsError("create-only: existing candidate differs: " + path)
        return path, sha256_bytes(data), False
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    return path, sha256_bytes(data), True


def worker_intake(path, expected_sha256, now, held_state=None, consumed_candidates=()):
    """Reference Worker-side acceptance of a candidate as DATA (never as authority).
    Returns {'decision': 'CONSIDER'|'REJECT', 'reason': ...}. CONSIDER means: the Worker may use the
    recovery items under its own existing authority at its next FULL run; it grants nothing."""
    import json
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as e:
        return {"decision": "REJECT", "reason": "UNREADABLE:" + type(e).__name__}
    got = sha256_bytes(raw)
    if got != expected_sha256:
        return {"decision": "REJECT", "reason": "SHA_MISMATCH", "got": got}
    if got in consumed_candidates:
        return {"decision": "REJECT", "reason": "ALREADY_CONSUMED"}
    try:
        c = json.loads(raw.decode())
    except ValueError:
        return {"decision": "REJECT", "reason": "NOT_JSON"}
    if any(k not in c for k in REQUIRED_KEYS):
        return {"decision": "REJECT", "reason": "SCHEMA"}
    if c["authority"] != "NON_AUTHORISING_CANDIDATE":
        return {"decision": "REJECT", "reason": "AUTHORITY_CLAIM"}
    if parse_ts(now) > parse_ts(c["valid_until"]):
        return {"decision": "REJECT", "reason": "EXPIRED"}
    if held_state is not None and sha256_obj(held_state) != c["input_state_sha256"]:
        return {"decision": "REJECT", "reason": "INPUT_STATE_CHANGED", "action": "re-run checker on current state"}
    return {"decision": "CONSIDER", "sha256": got, "recovery_items": len(c["recovery"]),
            "protected_items": sum(1 for r in c["recovery"] if r["protected_effect"])}
