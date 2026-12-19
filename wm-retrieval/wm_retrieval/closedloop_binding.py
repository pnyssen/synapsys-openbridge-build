"""Binding to the EXISTING closed-loop engine (closed-loop/closedloop.py, commit b6b9dd41, sha 0bdc1847...).
The engine's retrieval seam is `source.read_bytes(path)` (raises ConnectorError if transient). This adapter makes
that seam use the deterministic resolver; no engine change, no parallel controller. The engine's own journal
(CONNECTOR_RETRY / BOUNDARY / HANDOFF_*) is mapped onto the same event log via journal_events()."""
from . import failures as F, events

class ResolverSource:
    def __init__(self, resolver, connector_error, boundary, owners=None, expected=None):
        self.r, self.CE, self.B, self.owners, self.expected = resolver, connector_error, boundary, owners or {}, expected or {}
    def read_bytes(self, path):
        exp_b, exp_sha = self.expected.get(path, (None, None))
        res = self.r.retrieve(path, exp_b, exp_sha)
        if res.ok: return res.data
        trail = res.receipt["trail"]; last = trail[-1][2] if trail else "UNKNOWN"
        if any(t[2] == "parent_check" and t[3] == "ABSENT" for t in trail):
            raise self.B("retrieval", self.owners.get("source", "filing lane"), f"file {path}: absent per parent listing", "file present at exact path")
        if last in (F.HASH, F.BYTES):
            raise self.B("retrieval", self.owners.get("source", "filing lane"), f"refile {path}: {last} after re-read", "bytes match approved sha")
        raise self.CE(f"{last} after {res.receipt['attempts']} attempts; trail={[(t[0],t[2]) for t in trail]}")

def journal_events(journal, tx, identity="claude_code", env="closedloop"):
    """Map engine journal entries to operational events (same log, no second telemetry)."""
    out = []
    for e in journal.of(tx):
        if e["kind"] == "CONNECTOR_RETRY":
            out.append(events.make_event(attempted_outcome=f"closed-loop {e['label']}", actual_result="RECOVERED", tool="closedloop.engine",
                source=tx, identity=identity, env=env, first_attempt_success=False, failure_mechanism="CONNECTOR_TRANSIENT",
                failure_class=F.classify(e.get("error", "")), recovery_action="engine_retry_with_backoff", autonomous=True,
                evidence_ref=f"journal:{tx}#seq={e['seq']}"))
        elif e["kind"] == "BOUNDARY":
            out.append(events.make_event(attempted_outcome=f"closed-loop {e['operation']}", actual_result="FAILED", tool="closedloop.engine",
                source=tx, identity=identity, env=env, first_attempt_success=False, failure_mechanism="BOUNDARY:" + e["operation"],
                failure_class="BOUNDARY", recovery_action=f"owner action: {e['executor']}", autonomous=False, operator_effort=1,
                remaining_gap=e["intervention"], evidence_ref=f"journal:{tx}#seq={e['seq']}"))
    return out
