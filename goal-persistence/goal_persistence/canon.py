"""Canonical serialisation and hashing (shared by checker, worker intake, sim)."""
import hashlib
import json


def canon_bytes(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_obj(obj) -> str:
    return sha256_bytes(canon_bytes(obj))


def parse_ts(s):
    """ISO-8601 UTC 'YYYY-MM-DDTHH:MM:SSZ' -> epoch seconds (int). None passes through."""
    if s is None:
        return None
    import calendar
    import time
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))


def fmt_ts(t: int) -> str:
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
