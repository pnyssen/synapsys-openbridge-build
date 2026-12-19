"""Release interface for CAS-RECOVERY-TX-002: FORWARD ONLY. Exposes preflight, build_successor_pointer and
execute_forward_only. There is no rollback here, and the guarded transport allows exactly one conditional
write, to CURRENT_STATE.json only. Rollback needs separate exact Steward authority and a new, separately tested function."""
import pointer_only_recovery as _P

__all__ = ["preflight", "build_successor_pointer", "execute_forward_only", "POINTER_PATH", "FROZEN"]
preflight, build_successor_pointer = _P.preflight, _P.build_successor_pointer
POINTER_PATH, FROZEN = _P.POINTER_PATH, _P.FROZEN

class _Guard:
    """Forwards read/status/versions and ONE put_if_match to the pointer. Nothing else is reachable."""
    def __init__(self, t): self._t = t; self._puts = 0
    def read(self, p): return self._t.read(p)
    def status(self, p): return self._t.status(p)
    def versions(self, p): return self._t.versions(p)
    def put_if_match(self, p, etag, body):
        if p != POINTER_PATH: raise PermissionError("WRITE_OUTSIDE_POINTER_REFUSED")
        if not etag: raise PermissionError("IF_MATCH_REQUIRED")
        if self._puts >= 1: raise PermissionError("SECOND_WRITE_REFUSED")
        self._puts += 1
        return self._t.put_if_match(p, etag, body)

def execute_forward_only(t, caller, now, c=_P.FROZEN):
    return _P.execute(_Guard(t), caller, now, c)
