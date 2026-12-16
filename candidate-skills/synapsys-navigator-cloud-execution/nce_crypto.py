"""Hashing, canonical JSON, Ed25519 signing and secret redaction.

Signing keys are held only by the party that signs (D007 release signer,
independent acceptor). The engine only ever holds public keys, so the
producer/engine cannot forge a release or an acceptance.
"""
import hashlib
import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


class Signer:
    def __init__(self, role: str, private: Ed25519PrivateKey = None):
        self.role = role
        self._priv = private or Ed25519PrivateKey.generate()
        self.public_raw = self._priv.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.key_id = sha256_hex(self.public_raw)[:16]

    def sign(self, obj) -> str:
        return self._priv.sign(canonical_json(obj)).hex()


class Verifier:
    """Trust anchor: key_id -> (role, public key). Holds no private material."""

    def __init__(self):
        self._keys = {}

    def trust(self, key_id: str, role: str, public_raw: bytes):
        if sha256_hex(public_raw)[:16] != key_id:
            raise ValueError("key_id does not match public key")
        self._keys[key_id] = (role, Ed25519PublicKey.from_public_bytes(public_raw))

    def revoke(self, key_id: str):
        self._keys.pop(key_id, None)

    def role_of(self, key_id: str):
        entry = self._keys.get(key_id)
        return entry[0] if entry else None

    def verify(self, key_id: str, obj, signature_hex: str, role: str) -> bool:
        entry = self._keys.get(key_id)
        if entry is None or entry[0] != role:
            return False
        try:
            entry[1].verify(bytes.fromhex(signature_hex), canonical_json(obj))
            return True
        except (InvalidSignature, ValueError):
            return False


_SECRET_KEY = re.compile(r"(token|secret|password|passwd|api[_-]?key|authorization|private|credential)", re.I)
_SECRET_VAL = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]{8,}|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}|[A-Fa-f0-9]{64})")


def redact(obj):
    """Return a copy with secret-looking keys/values replaced. Digests (64 hex)
    are only preserved under keys that name them as digests."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SECRET_KEY.search(str(k)):
                out[k] = "[REDACTED]"
            elif isinstance(v, str) and str(k).endswith(("sha256", "digest", "hash")):
                out[k] = v
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return _SECRET_VAL.sub("[REDACTED]", obj)
    return obj
