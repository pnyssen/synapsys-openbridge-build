"""Adapters that make real carriers look like DirSink. They hold no credentials: the caller injects the carrier functions
(in a Claude session: the sp_read / sp_write / sp_list MCP calls; in CI: gh api). Create-only is enforced here by read-before-write,
because Working Memory filing authority is create-only in 05_AI_RETURNS_HASHED (no overwrite, no new folders outside it)."""
import os
from handoff_relay import SinkError, Conflict

class FnSink:
    """read_fn(path)->bytes|None, write_fn(path, bytes) -> None (raises on failure), list_fn(dirpath)->[names]. prefix maps handoff/... under the carrier root.
    flat=True maps 'a/b/c' to 'a__b__c' (no sub-folder creation) for carriers where folder creation is not authorised."""
    replace_ok = False
    def __init__(self, name, read_fn, write_fn, list_fn, prefix="", flat=False, weight=0):
        self.name, self._r, self._w, self._l, self.prefix, self.flat, self.weight = name, read_fn, write_fn, list_fn, prefix, flat, weight
    def _p(self, rel):
        return f"{self.prefix}/{rel.replace('/', '__')}" if self.flat else f"{self.prefix}/{rel}".lstrip("/")
    def get(self, rel):
        try: return self._r(self._p(rel))
        except FileNotFoundError: return None
    def put(self, rel, b):
        cur = self.get(rel)
        if cur is not None:
            if cur == b: return "exists_identical"
            raise Conflict(f"{rel} exists with different bytes")
        try: self._w(self._p(rel), b)
        except Exception as e: raise SinkError(str(e)[:150], getattr(e, "kind", "carrier"))
        return "created"
    def replace(self, rel, b): raise SinkError("replace not allowed", "denied")
    def list(self, rel):
        if not self.flat: return sorted(self._l(self._p(rel)))
        pre = rel.replace("/", "__") + "__"; base = self.prefix
        return sorted(n[len(pre):] for n in self._l(base) if n.startswith(pre) and "__" not in n[len(pre):])
