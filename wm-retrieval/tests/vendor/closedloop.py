"""Closed-loop execution reliability core (offline candidate).

Not a new controller, queue or approval store: a transaction engine that a
single caller (Worker/SC-09 carrier) drives. State lives only in an
append-only journal, so any crash or connector failure resumes from the
journal and reconciles against observation before retrying.
Candidate only: nothing here is installed or natively observed.
"""
import hashlib
import json
import os


class ConnectorError(Exception):
    """Transient connector failure; the operation may or may not have happened."""


class Boundary(Exception):
    """Genuine boundary: names the operation, owner, action and restart condition."""

    def __init__(self, operation, executor, intervention, restart_condition):
        super().__init__(f"{operation} | {executor} | {intervention} | {restart_condition}")
        self.operation = operation
        self.executor = executor
        self.intervention = intervention
        self.restart_condition = restart_condition


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Journal:
    def __init__(self, clock, path=None):
        self.clock = clock
        self.path = path
        self.entries = []
        if path and os.path.exists(path):
            with open(path) as f:
                self.entries = [json.loads(line) for line in f if line.strip()]

    def append(self, tx, kind, **kw):
        e = {"seq": len(self.entries), "t": self.clock.now(), "tx": tx, "kind": kind, **kw}
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(e, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())
        self.entries.append(e)
        return e

    def of(self, tx, kind=None):
        return [e for e in self.entries if e["tx"] == tx and (kind is None or e["kind"] == kind)]

    def has(self, tx, kind):
        return bool(self.of(tx, kind))


class Tx:
    def __init__(self, id, wo, target, prestate, new_ref, source_path, op, requires_assurance=True):
        self.id, self.wo, self.target = id, wo, target
        self.prestate, self.new_ref = prestate, new_ref
        self.source_path, self.op = source_path, op
        self.requires_assurance = requires_assurance


class Engine:
    def __init__(self, journal, source, executors, owners, assurance, advancer, clock,
                 retries=3, return_deadline=300, poll=30, native=False, registry=None):
        self.j, self.source, self.executors, self.owners = journal, source, executors, owners
        self.assurance, self.advancer, self.clock = assurance, advancer, clock
        self.retries, self.return_deadline, self.poll = retries, return_deadline, poll
        self.native = native  # A12: fixtures never report native cycles
        self.registry = registry or {}  # recipient -> authenticated execution identity (carrier-side)

    # 1. decisions: attributable, verified, never fabricated, idempotent
    def record_decision(self, tx, actor, text, source_ref, scope, decided_at=None):
        if not actor or not source_ref:
            raise ValueError("decision must be attributable (actor and source_ref)")
        for e in self.j.of(tx, "DECISION"):
            if e["scope"] == scope:
                self.j.append(tx, "DUPLICATE_DECISION_SUPPRESSED")
                return e
        e = self.j.append(tx, "DECISION", actor=actor, text=text, source_ref=source_ref,
                          scope=scope, decided_at=decided_at)  # None stays None
        assert self.j.of(tx, "DECISION")[-1]["seq"] == e["seq"]  # readback
        return e

    def _retry(self, tx, label, fn):
        last = None
        for i in range(self.retries):
            try:
                return fn()
            except ConnectorError as ex:
                last = ex
                self.j.append(tx, "CONNECTOR_RETRY", label=label, attempt=i + 1, error=str(ex))
                self.clock.sleep(2 ** i)
        raise Boundary(label, self.owners.get("connector", "D007"),
                       f"restore connector for {label}; journal preserved", "journal replay via run(tx)")

    def _boundary(self, tx, b):
        self.j.append(tx.id, "BOUNDARY", operation=b.operation, executor=b.executor,
                      intervention=b.intervention, restart=b.restart_condition)
        return b

    def run(self, tx):
        if self.j.has(tx.id, "ACCEPTED"):
            self.j.append(tx.id, "DUPLICATE_EXECUTION_SUPPRESSED")
            return "ACCEPTED"
        try:
            return self._run(tx)
        except Boundary as b:
            raise self._boundary(tx, b)

    def _run(self, tx):
        scope = {"target": tx.target, "sha256": tx.new_ref}
        if not any(e["scope"] == scope for e in self.j.of(tx.id, "DECISION")):
            raise Boundary("approval", "Steward", f"record decision for {tx.target} sha {tx.new_ref[:8]}",
                           "decision recorded in journal")
        if not self.j.has(tx.id, "APPROVAL_CONSUMED"):
            self.j.append(tx.id, "APPROVAL_CONSUMED")  # consumed once, never re-requested
        data = self._retry(tx.id, "retrieval", lambda: self.source.read_bytes(tx.source_path))
        if sha256(data) != tx.new_ref:
            raise Boundary("source verification", self.owners.get("source", "filing lane"),
                           f"refile {tx.source_path}: got sha {sha256(data)[:8]}, approved {tx.new_ref[:8]}",
                           "source bytes match approved sha")
        self.j.append(tx.id, "SOURCE_VERIFIED", sha256=tx.new_ref)
        if tx.requires_assurance and not self.j.has(tx.id, "ASSURANCE_OK"):
            v = self.assurance.verdict(tx)
            if not v or not v.get("independent") or v.get("verdict") != "PASS":
                raise Boundary("independent assurance", "D009",
                               f"return independent PASS for {tx.id}", "assurance verdict PASS on journal")
            self.j.append(tx.id, "ASSURANCE_OK", lane=v["lane"])
        ex = self.executors.get(tx.op)
        if ex is None:
            raise Boundary(tx.op, self.owners.get(tx.op, "D007"),
                           f"register or attach entitled native executor for {tx.op}",
                           "executor present in registry; run(tx) resumes")
        self._apply(tx, ex)
        return self._accept(tx, ex)

    def _apply(self, tx, ex):
        if self.j.has(tx.id, "APPLY_DONE"):
            return
        interrupted = self.j.has(tx.id, "APPLY_STARTED")
        if not interrupted:
            self.j.append(tx.id, "APPLY_STARTED")
        obs = self._retry(tx.id, "observe", lambda: ex.observe(tx.target))
        if obs == tx.new_ref:  # reconcile before retry: never apply twice
            self.j.append(tx.id, "APPLY_DONE", via="RECONCILED_OBSERVED" if interrupted else "ALREADY_AT_TARGET")
            return
        try:
            ex.apply(tx.id, tx.target, tx.new_ref)
        except ConnectorError as e:
            self.j.append(tx.id, "APPLY_ERROR", error=str(e))
            obs = self._retry(tx.id, "observe", lambda: ex.observe(tx.target))
            if obs != tx.new_ref:
                raise Boundary("apply", self.owners.get("connector", "D007"),
                               "connector failed before mutation; re-run", "run(tx) resumes after reconcile")
            self.j.append(tx.id, "APPLY_DONE", via="RECONCILED_AFTER_ERROR")
            return
        self.j.append(tx.id, "APPLY_DONE", via="APPLIED")

    def _await_return(self, tx, ex):
        waited = 0
        while waited <= self.return_deadline:
            r = ex.return_for(tx.id)
            if r:
                if r.get("tx") == tx.id and r.get("sha256") == tx.new_ref:
                    return "RETURNED"
                self.j.append(tx.id, "RETURN_UNVERIFIED", receipt=r)
                return "UNVERIFIED"
            self.clock.sleep(self.poll)
            waited += self.poll
        return "MISSING"

    def _accept(self, tx, ex):
        ret = self._await_return(tx, ex)
        obs = self._retry(tx.id, "readback", lambda: ex.observe(tx.target))
        if ret != "RETURNED":  # A07: only a verified return can give FULL acceptance
            self.j.append(tx.id, "RETURN_MISSING", reconciled_by_observation=(obs == tx.new_ref), basis=ret)
            if ret == "MISSING" and obs != tx.new_ref:  # unverified return + bad state falls through to rollback
                raise Boundary("execution return", self.owners.get(tx.op, "D007"),
                               f"re-dispatch or inspect executor for {tx.id}", "return or observation matches")
        if obs != tx.new_ref:
            self.j.append(tx.id, "READBACK_FAIL", observed=obs)
            ex.rollback(tx.target, tx.prestate)
            back = self._retry(tx.id, "observe", lambda: ex.observe(tx.target))
            if back == tx.prestate:
                self.j.append(tx.id, "ROLLED_BACK", observed=back)
                return "ROLLED_BACK"
            raise Boundary("rollback", self.owners.get(tx.op, "D007"),
                           f"manual restore of {tx.target} to {tx.prestate[:8]}", "observe == prestate")
        self.j.append(tx.id, "READBACK_OK", observed=obs, evidence="returned" if ret == "RETURNED" else "observed")
        self.j.append(tx.id, "ACCEPTED", level="FULL" if ret == "RETURNED" else "PARTIAL")
        self.advancer.advance(tx.wo, tx.id)
        self.j.append(tx.id, "WO_ADVANCED", wo=tx.wo)
        return "ACCEPTED"

    # F01: a handoff is complete only on recipient consumption evidence (SC-09 carrier port).
    # D007 interim: the return must bind exact packet, Work Object and processing evidence, and the
    # recipient is attested by the carrier's authenticated execution identity against the registry,
    # never by a name inside the payload.
    def _verify_consumption(self, tx_id, recipient, packet_sha, wo, hid, carrier, r):
        if not r or r.get("sha256") != packet_sha or r.get("wo") != wo or not r.get("processing_evidence"):
            return "receipt does not bind packet sha, Work Object and processing evidence"
        want = self.registry.get(recipient)
        if not want:
            return "recipient not in entitled registry"
        att = carrier.attest(hid, r)
        if not att or att.get("identity") != want or att.get("dispatch_id") != hid:
            return "carrier attestation missing or not bound to registry identity and dispatch"
        return None

    def handoff(self, tx_id, recipient, packet_sha, carrier, wo):
        if self.j.has(tx_id, "HANDOFF_CONSUMED"):
            self.j.append(tx_id, "DUPLICATE_HANDOFF_SUPPRESSED")
            return "CONSUMED"
        if recipient not in self.registry:
            raise Boundary("handoff recipient", self.owners.get("carrier", "D007 SC-09 carrier"),
                           f"register {recipient} execution identity in the entitled recipient registry",
                           "recipient present in registry")
        if not self.j.has(tx_id, "HANDOFF_DISPATCHED"):
            hid = self._retry(tx_id, "dispatch", lambda: carrier.dispatch(tx_id, recipient, packet_sha))
            self.j.append(tx_id, "HANDOFF_DISPATCHED", recipient=recipient, sha256=packet_sha, wo=wo, handoff_id=hid)
        hid = self.j.of(tx_id, "HANDOFF_DISPATCHED")[0]["handoff_id"]
        waited = 0
        while waited <= self.return_deadline:
            r = self._retry(tx_id, "consumption", lambda: carrier.consumption(hid))
            why = self._verify_consumption(tx_id, recipient, packet_sha, wo, hid, carrier, r) if r else None
            if r and why is None:
                self.j.append(tx_id, "HANDOFF_CONSUMED", receipt=r, attestation=carrier.attest(hid, r))
                return "CONSUMED"
            if r:
                self.j.append(tx_id, "HANDOFF_RECEIPT_REJECTED", receipt=r, reason=why)
            self.clock.sleep(self.poll)
            waited += self.poll
        raise Boundary("handoff consumption", self.owners.get("carrier", "D007 SC-09 carrier"),
                       f"inspect carrier delivery of {hid} to {recipient}; no attested consumption receipt",
                       "receipt binding packet sha, Work Object, processing evidence and carrier attestation")

    def run_queue(self, txs):
        """Continue after acceptance or boundary without manual NEXT."""
        out = {}
        for tx in txs:
            try:
                out[tx.id] = self.run(tx)
            except Boundary as b:
                out[tx.id] = f"BOUNDARY:{b.operation}"
        return out

    def _tail_full(self, accepted):
        n = 0
        for e in reversed(accepted):
            if e.get("level") != "FULL":
                break
            n += 1
        return n

    def metrics(self):
        k = [e["kind"] for e in self.j.entries]
        applies = {}
        for e in self.j.entries:
            if e["kind"] == "APPLY_DONE" and e["via"] == "APPLIED":
                applies[e["tx"]] = applies.get(e["tx"], 0) + 1
        accepted = [e for e in self.j.entries if e["kind"] == "ACCEPTED"]
        unsupported = sum(1 for e in accepted if not any(
            r["kind"] == "READBACK_OK" for r in self.j.of(e["tx"])))
        return {
            "steward_boundaries": sum(1 for e in self.j.entries if e["kind"] == "BOUNDARY" and e["executor"] == "Steward"),
            "boundaries_total": k.count("BOUNDARY"),
            "manual_relays": 0,
            "duplicate_applies": sum(max(0, n - 1) for n in applies.values()),
            "duplicates_suppressed": k.count("DUPLICATE_EXECUTION_SUPPRESSED") + k.count("DUPLICATE_DECISION_SUPPRESSED") + k.count("DUPLICATE_HANDOFF_SUPPRESSED"),
            "false_handoff_completions": sum(1 for e in self.j.entries if e["kind"] == "HANDOFF_CONSUMED" and not (e.get("receipt") and e.get("attestation"))),
            "unsupported_completion_claims": unsupported,
            "accepted": len(accepted),
            "full_accepted": sum(1 for e in accepted if e.get("level") == "FULL"),
            "consecutive_full_cycles": self._tail_full(accepted),
            "native_cycles": self._tail_full(accepted) if self.native else 0,
            "connector_retries": k.count("CONNECTOR_RETRY"),
            "elapsed_s": (self.j.entries[-1]["t"] - self.j.entries[0]["t"]) if self.j.entries else 0,
        }
