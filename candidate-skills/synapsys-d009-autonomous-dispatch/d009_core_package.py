"""Builder and offline validator for the package shape accepted by the existing D009 core
(n8n workflow 7N5mIIiAbGWoFsS2, node 'Validate Exact Assurance Package').

Offline mirror of the core's visible admission rules, read from the live definition on 2026-12-14.
It is NOT the core and NOT an assurance step: a package passing here can still be refused by the core.
Credentials never appear here: the package carries no auth material and validate() refuses any.
"""
import json
import re

MARKER = "D009_EXACT_STATE_ASSURANCE_v1"
REQUIRED = ("control_marker", "work_object_id", "state_register_path", "state_revision",
            "evidence_package_path", "expected_return", "prompt")
HEX = re.compile(r"^[a-f0-9]{64}$", re.I)
WO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,127}$")
RET = re.compile(r"^RETURN_D009_[A-Z0-9_]+$")
SECRET_KEY = re.compile(r"(auth|token|secret|passw|bearer|api[_-]?key|credential|cookie|header)", re.I)
SECRET_VAL = re.compile(r"(?i)bearer\s+\S|\bsk-[A-Za-z0-9]{16,}|BEGIN [A-Z ]*PRIVATE KEY")
ROOT = "05_AI_RETURNS_HASHED/"
ALLOWED = set(REQUIRED) | {"state_sha256", "evidence_package_sha256", "controller_expected_return"}


def _clean(p, kind, wo):
    p = str(p).lstrip("/")
    if any(ord(c) < 32 or ord(c) > 126 for c in p):
        raise ValueError("D009_PATH_NON_ASCII:" + kind)
    if ".." in p or "'" in p or "\\" in p or re.search(r"[?#]", p):
        raise ValueError("D009_PATH_IDENTITY_INVALID:" + kind)
    hashed = ROOT + wo + "/"
    active = "02_ACTIVE_CONTEXTS/" + wo + "/"
    in_h, in_a = p.startswith(hashed), p.startswith(active)
    if not (in_h or in_a):
        raise ValueError("D009_PATH_IDENTITY_INVALID:" + kind)
    if kind == "STATE" and in_h and "/STATE_CONTROL/" not in p:
        raise ValueError("D009_PATH_IDENTITY_INVALID:" + kind)
    if kind == "STATE" and in_a and not re.search(r"CANONICAL_STATE[^/]*\.json$", p, re.I):
        raise ValueError("D009_PATH_IDENTITY_INVALID:" + kind)
    return p


def validate(b):
    """Raise ValueError('CODE[:detail]') on the first defect, mirroring the core; return b if clean."""
    if not isinstance(b, dict):
        raise ValueError("D009_PACKAGE_NOT_OBJECT")
    for k in b:
        if SECRET_KEY.search(k):
            raise ValueError("PACKAGE_CARRIES_AUTH_MATERIAL:key:" + k)
        if k not in ALLOWED:
            raise ValueError("PACKAGE_UNKNOWN_FIELD:" + k)
    for k, v in b.items():
        if isinstance(v, str) and SECRET_VAL.search(v):
            raise ValueError("PACKAGE_CARRIES_AUTH_MATERIAL:value:" + k)
    for k in REQUIRED:
        if b.get(k) is None or str(b[k]) == "":
            raise ValueError("D009_PACKAGE_FIELD_MISSING:" + k)
    if b["control_marker"] != MARKER:
        raise ValueError("D009_CONTROL_MARKER_MISMATCH")
    wo = str(b["work_object_id"]).strip()
    if not WO.match(wo):
        raise ValueError("D009_WORK_OBJECT_INVALID")
    rev = b["state_revision"]
    if isinstance(rev, bool) or not isinstance(rev, int) or rev <= 0:
        raise ValueError("D009_STATE_REVISION_INVALID")
    sh = b.get("state_sha256") or None
    eh = b.get("evidence_package_sha256") or None
    if sh and not HEX.match(sh):
        raise ValueError("D009_STATE_SHA_INVALID")
    if eh and not HEX.match(eh):
        raise ValueError("D009_EVIDENCE_SHA_INVALID")
    ret = str(b["expected_return"])
    ctl = str(b.get("controller_expected_return") or ret)
    if ret != ctl and not RET.match(ret):
        raise ValueError("D009_EXPECTED_RETURN_MISMATCH")
    sp = _clean(b["state_register_path"], "STATE", wo)
    ep = _clean(b["evidence_package_path"], "EVIDENCE", wo)
    prompt = str(b["prompt"])
    if len(prompt) < 500:
        raise ValueError("D009_PROMPT_TOO_SHORT")
    must = [wo, str(rev), ep, ret] + [x.lower() for x in (sh, eh) if x] + ([ctl] if ctl != ret else [])
    for t in must:
        if t not in prompt:
            raise ValueError("D009_PROMPT_REQUIRED_IDENTITY_MISSING:" + t)
    # builder-side extras the core does not state: independence and no builder conclusion
    if re.search(r"(?i)\bverdict\s*[:=]\s*(pass|hold|fail)", prompt):
        raise ValueError("PACKAGE_PROMPT_CARRIES_BUILDER_VERDICT")
    return b


def build(work_object_id, state_path, state_rev, state_sha, evidence_path, evidence_sha,
          assurance_return, controller_return, challenge_lines):
    ctl_part = "" if controller_return == assurance_return else (
        "\nController expected return (distinct, preserved): " + controller_return)
    prompt = (
        "INDEPENDENT ASSURANCE REQUEST. You are the independent reviewer. The builder lane does not and cannot "
        "supply a verdict, and nothing here is approval. Reply with exactly one final position line.\n"
        "Work Object: " + work_object_id + "\nConsumed state revision: " + str(state_rev) + "\nState path: " + state_path
        + "\nState sha256: " + state_sha + "\nEvidence package path: " + evidence_path
        + "\nEvidence package sha256: " + evidence_sha
        + "\nAssignment expected return: " + assurance_return + ctl_part
        + "\nChallenge scope:\n- " + "\n- ".join(challenge_lines)
        + "\nRequired return fields: FINAL_POSITION, SIGNING_CLEARANCE, native acceptance ceiling, "
        "executed/pass/fail/skip counts, produced_state_revision_candidate (null unless authorised).")
    pkg = {"control_marker": MARKER, "work_object_id": work_object_id, "state_register_path": state_path,
           "state_revision": state_rev, "state_sha256": state_sha.lower(), "evidence_package_path": evidence_path,
           "evidence_package_sha256": evidence_sha.lower(), "expected_return": assurance_return,
           "controller_expected_return": controller_return, "prompt": prompt}
    return validate(pkg)


def dumps(pkg):
    return json.dumps(pkg, indent=1, ensure_ascii=True)
