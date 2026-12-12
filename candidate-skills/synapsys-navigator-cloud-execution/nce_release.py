"""Exact-scope D007 release verification at the effect boundary.

The token is signed by the D007 release signer (private key never held by the
engine or producer). Every field is re-checked when the effect starts."""
from nce_crypto import Verifier

ROLE = "D007_RELEASE"


def verify_release(verifier: Verifier, token: dict, *, now: float, context_id: str, actor_id: str,
                   ops, target: str, source_sha256: str, hold_nano: int):
    if not token or "body" not in token:
        return False, "NO_TOKEN"
    b = token["body"]
    if not verifier.verify(token.get("key_id", ""), b, token.get("sig", ""), ROLE):
        return False, "BAD_SIGNATURE_OR_UNTRUSTED_KEY"
    if now > b["expires_at"]:
        return False, "EXPIRED"
    if b["context_id"] != context_id:
        return False, "CONTEXT_MISMATCH"
    if b["actor_id"] != actor_id:
        return False, "ACTOR_MISMATCH"
    if not set(ops) <= set(b["ops"]):
        return False, "OPERATION_NOT_IN_SCOPE"
    if b["target"] != target:
        return False, "TARGET_MISMATCH"
    if b["source_sha256"] != source_sha256:
        return False, "SOURCE_DIGEST_MISMATCH"
    if hold_nano > b["max_cost_nano"]:
        return False, "COST_ABOVE_RELEASE_CAP"
    if not b.get("rollback_ref"):
        return False, "NO_ROLLBACK_REF"
    return True, "OK"
