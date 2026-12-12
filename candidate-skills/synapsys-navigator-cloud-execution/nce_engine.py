"""Navigator cloud execution engine (candidate, offline).

Extends the existing transport fabric (resolver / replay / claim / return
bridge are reused, not re-implemented) with what it lacked:
  durable CAS ledger, fencing epochs, lease expiry at effect, cost reservation
  and settlement, exact-scope release check at the effect boundary, dynamic
  capability-typed resource selection with re-selection, restart recovery that
  never blind-retries, redacted receipts persisted before cleanup, independent
  signed acceptance, and automatic attributable continuation of a Goal plan.

It never accepts its own work: acceptance is a signature by a key the engine
does not hold, from an actor that is not any producer of the job.
"""
import json
import threading
from dataclasses import dataclass

import _fabric
from nce_adapters import AmbiguousError, TransientError
from nce_crypto import canonical_json, redact, sha256_hex
from nce_release import verify_release
from nce_selector import Demand, rank
from nce_store import Store

DEFAULTS = dict(lease_seconds=60.0, max_queue=1000, max_attempts=3, breaker_failures=2,
                acceptor_role="INDEPENDENT_ACCEPTOR", real_acceptor_role="D009_ACCEPTOR")


class Backpressure(Exception):
    pass


class SourceIdentityError(Exception):
    pass


@dataclass
class RunOutcome:
    status: str
    job_id: str = ""
    detail: str = ""


class Engine:
    def __init__(self, store: Store, clock, resources_fn, adapters, release_verifier=None,
                 acceptor_verifier=None, builder_ids=("builder",), cfg=None):
        self.s, self.clock, self.resources_fn, self.adapters = store, clock, resources_fn, adapters
        self.release_verifier, self.acceptor_verifier = release_verifier, acceptor_verifier
        self.builder_ids = set(builder_ids)
        self.cfg = {**DEFAULTS, **(cfg or {})}
        self._tl = threading.local()

    # ------------------------------------------------------------ setup
    def set_budget(self, context_id, cap_nano):
        with self.s.tx() as c:
            c.execute("INSERT INTO budgets(context_id,cap_nano) VALUES(?,?) ON CONFLICT(context_id) DO UPDATE SET cap_nano=excluded.cap_nano",
                      (context_id, cap_nano))

    def register_criteria(self, criteria_id, body: dict):
        """Acceptance criteria are fixed (hash-bound) before execution."""
        raw = canonical_json(body)
        with self.s.tx() as c:
            c.execute("INSERT OR IGNORE INTO criteria VALUES(?,?,?,?)", (criteria_id, raw.decode(), sha256_hex(raw), self.clock.now()))
        return sha256_hex(raw)

    # ------------------------------------------------------------ submit
    def submit(self, *, context_id, goal_id, step_id, capability, state_revision, config_digest,
               profile=(1.0, 1.0, 0.0), required_ops=(), effect_class="routine", payload=None,
               origin="offline_synthetic", predecessor=None, source_bytes=None, source_sha256=None,
               criteria_id=None, release=None, target="", max_cost_nano=10**12):
        if source_bytes is not None:
            raw = sha256_hex(source_bytes)
            if source_sha256 is not None and source_sha256 != raw:
                raise SourceIdentityError("declared digest is not the raw-byte digest (wrapper/transformed digest refused)")
            source_sha256 = raw
        idem = sha256_hex(canonical_json([context_id, goal_id, step_id, capability, state_revision]))
        job_id = "job_" + idem[:20]
        body = dict(profile=list(profile), required_ops=sorted(required_ops), effect_class=effect_class,
                    payload=payload or {}, config_digest=config_digest, source_sha256=source_sha256,
                    criteria_id=criteria_id, release=release, target=target, max_cost_nano=max_cost_nano)
        with self.s.tx() as c:
            if c.execute("SELECT 1 FROM jobs WHERE idem_key=?", (idem,)).fetchone():
                return job_id, False
            if c.execute("SELECT COUNT(*) n FROM jobs WHERE state='QUEUED'").fetchone()["n"] >= self.cfg["max_queue"]:
                raise Backpressure("queue full: submission refused, nothing dropped")
            c.execute("INSERT INTO jobs(job_id,context_id,goal_id,step_id,capability,idem_key,state,predecessor,origin,payload,created_at)"
                      " VALUES(?,?,?,?,?,?,'QUEUED',?,?,?,?)",
                      (job_id, context_id, goal_id, step_id, capability, idem, predecessor, origin,
                       json.dumps(body, sort_keys=True), self.clock.now()))
            Store.append(c, "SUBMITTED", {"job_id": job_id, "idem": idem, "predecessor": predecessor})
        return job_id, True

    # ------------------------------------------------------------ resources
    def _resources(self, c):
        failing = {r["resource_id"] for r in c.execute("SELECT resource_id FROM health WHERE failures>=?", (self.cfg["breaker_failures"],))}
        out = []
        for r in self.resources_fn():
            out.append(r if r.resource_id not in failing else type(r)(**{**r.__dict__, "available": False}))
        return out

    # ------------------------------------------------------------ run
    def run_one(self, worker_id: str) -> RunOutcome:
        started = self._start_effect(worker_id)
        if isinstance(started, RunOutcome):
            return started
        job_id, epoch, resource_id, req = started
        adapter = self.adapters[resource_id]
        try:
            res = adapter.submit(req)
        except TransientError as e:
            return self._on_transient(job_id, epoch, resource_id, str(e))
        except AmbiguousError as e:
            return self._hold(job_id, epoch, "AMBIGUOUS_ACK", str(e), keep_reservation=True)
        return self._complete(job_id, epoch, resource_id, res)

    def _start_effect(self, worker_id):
        now = self.clock.now()
        self._tl.holds = []
        with self.s.tx() as c:
            skipped_busy = False
            for job in c.execute("SELECT * FROM jobs WHERE state='QUEUED' ORDER BY seq LIMIT 100").fetchall():
                p = json.loads(job["payload"])
                demand = Demand(context_id=job["context_id"], capability=job["capability"], config_digest=p["config_digest"],
                                learned=self._learned(c, job["capability"]),
                                profile=tuple(p["profile"]), required_ops=frozenset(p["required_ops"]),
                                exclude_ids=frozenset(json.loads(job["excluded"])), max_cost_nano=p["max_cost_nano"])
                ordered, rejected, _ = rank(demand, self._resources(c))
                if not ordered:
                    self._set_hold(c, job, "NO_ELIGIBLE_RESOURCE", json.dumps(rejected, sort_keys=True))
                    continue
                if p["effect_class"] == "consequential" and not p.get("release"):
                    self._set_hold(c, job, "AWAITING_RELEASE", "protected effect needs exact D007 release")
                    continue
                chosen = None
                for r in ordered:
                    inflight = c.execute("SELECT COUNT(*) n FROM jobs WHERE state='EFFECT_STARTED' AND resource_id=?", (r.resource_id,)).fetchone()["n"]
                    if inflight < r.max_concurrency:
                        chosen = r
                        break
                if chosen is None:
                    skipped_busy = True      # backpressure: job stays QUEUED, nothing dropped
                    continue
                hold = chosen.cost_nano
                if hold:
                    b = c.execute("SELECT * FROM budgets WHERE context_id=?", (job["context_id"],)).fetchone()
                    if b is None or b["reserved_nano"] + b["charged_nano"] + hold > b["cap_nano"]:
                        self._set_hold(c, job, "FUNDING", "budget cap would be exceeded")
                        continue
                    c.execute("UPDATE budgets SET reserved_nano=reserved_nano+? WHERE context_id=?", (hold, job["context_id"]))
                if p.get("release") or p["effect_class"] == "consequential":
                    ok, why = verify_release(self.release_verifier, p.get("release"), now=now, context_id=job["context_id"],
                                             actor_id=chosen.actor_id, ops=p["required_ops"], target=p["target"],
                                             source_sha256=p["source_sha256"], hold_nano=hold)
                    if ok:
                        rid = p["release"]["body"]["release_id"]
                        c.execute("INSERT OR IGNORE INTO release_use VALUES(?,?)", (rid, job["idem_key"]))
                        used = c.execute("SELECT COUNT(*) n FROM release_use WHERE release_id=?", (rid,)).fetchone()["n"]
                        if used > p["release"]["body"]["max_effects"]:
                            ok, why = False, "MAX_EFFECTS_EXCEEDED"
                    if not ok:
                        if hold:
                            c.execute("UPDATE budgets SET reserved_nano=reserved_nano-? WHERE context_id=?", (hold, job["context_id"]))
                        self._set_hold(c, job, "RELEASE_REFUSED", why)
                        continue
                try:
                    c.execute("INSERT INTO effects VALUES(?,?,?)", (job["idem_key"], job["job_id"], job["epoch"] + 1))
                except Exception:
                    self._set_hold(c, job, "DUPLICATE_EFFECT_REFUSED", "effect already recorded for this idempotency key")
                    continue
                epoch = job["epoch"] + 1
                c.execute("UPDATE jobs SET state='EFFECT_STARTED',epoch=?,attempts=attempts+1,claimed_by=?,lease_exp=?,resource_id=?,"
                          "actor_id=?,hold_nano=?,effect_started_at=? WHERE job_id=?",
                          (epoch, worker_id, now + self.cfg["lease_seconds"], chosen.resource_id, chosen.actor_id, hold, now, job["job_id"]))
                Store.append(c, "EFFECT_STARTED", {"job_id": job["job_id"], "epoch": epoch, "resource": chosen.resource_id,
                                                    "worker": worker_id, "hold_nano": hold})
                req = dict(job_id=job["job_id"], idem_key=job["idem_key"], epoch=epoch, context_id=job["context_id"],
                           capability=job["capability"], payload=p["payload"], source_sha256=p["source_sha256"])
                return job["job_id"], epoch, chosen.resource_id, req
            if self._tl.holds:
                jid, reason, detail = self._tl.holds[0]
                return RunOutcome("HELD:" + reason, jid, detail)
            return RunOutcome("BUSY" if skipped_busy else "IDLE")

    @staticmethod
    def _learned(c, capability):
        """Evolve: smoothed acceptance rate per resource for this capability (Laplace prior 1/2)."""
        return {r["resource_id"]: (r["accepted"] + 1) / (r["accepted"] + r["rejected"] + 2)
                for r in c.execute("SELECT * FROM outcomes WHERE capability=?", (capability,))}

    def record_rejection(self, job_id, reason):
        """Independent acceptor rejected the result: learn from it and hold (no settle, no continuation)."""
        with self.s.tx() as c:
            j = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if j is None or j["state"] != "AWAITING_ACCEPTANCE":
                return False
            c.execute("INSERT INTO outcomes(resource_id,capability,rejected) VALUES(?,?,1) ON CONFLICT(resource_id,capability) DO UPDATE SET rejected=rejected+1",
                      (j["resource_id"], j["capability"]))
            c.execute("UPDATE jobs SET state='HELD',hold_reason='REJECTED_BY_ACCEPTOR' WHERE job_id=?", (job_id,))
            Store.append(c, "REJECTED_LEARNED", {"job_id": job_id, "resource": j["resource_id"], "reason": reason[:200]})
        return True

    def _set_hold(self, c, job, reason, detail):
        if hasattr(self._tl, "holds"):
            self._tl.holds.append((job["job_id"], reason, detail))
        c.execute("UPDATE jobs SET state='HELD',hold_reason=? WHERE job_id=?", (reason, job["job_id"]))
        Store.append(c, "HELD", {"job_id": job["job_id"], "reason": reason, "detail": detail[:400]})

    def _hold(self, job_id, epoch, reason, detail, keep_reservation):
        with self.s.tx() as c:
            j = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if j["epoch"] != epoch:
                return RunOutcome("ZOMBIE", job_id)
            if not keep_reservation and j["hold_nano"]:
                c.execute("UPDATE budgets SET reserved_nano=reserved_nano-? WHERE context_id=?", (j["hold_nano"], j["context_id"]))
            self._set_hold(c, j, reason, detail)
        return RunOutcome("HELD:" + reason, job_id, detail)

    def _on_transient(self, job_id, epoch, resource_id, detail):
        with self.s.tx() as c:
            j = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if j["epoch"] != epoch or j["state"] != "EFFECT_STARTED":
                return RunOutcome("ZOMBIE", job_id)
            c.execute("INSERT INTO health(resource_id,failures) VALUES(?,1) ON CONFLICT(resource_id) DO UPDATE SET failures=failures+1", (resource_id,))
            c.execute("DELETE FROM effects WHERE idem_key=?", (j["idem_key"],))
            if j["hold_nano"]:
                c.execute("UPDATE budgets SET reserved_nano=reserved_nano-? WHERE context_id=?", (j["hold_nano"], j["context_id"]))
            excluded = sorted(set(json.loads(j["excluded"])) | {resource_id})
            if j["attempts"] >= self.cfg["max_attempts"]:
                c.execute("UPDATE jobs SET hold_nano=0 WHERE job_id=?", (job_id,))
                self._set_hold(c, j, "MAX_ATTEMPTS", detail)
                return RunOutcome("HELD:MAX_ATTEMPTS", job_id, detail)
            c.execute("UPDATE jobs SET state='QUEUED',hold_nano=0,excluded=?,claimed_by=NULL WHERE job_id=?", (json.dumps(excluded), job_id))
            Store.append(c, "RESELECT", {"job_id": job_id, "failed_resource": resource_id, "reason": detail[:200]})
        return RunOutcome("REQUEUED", job_id, detail)

    def _complete(self, job_id, epoch, resource_id, res):
        now = self.clock.now()
        raw_sha = sha256_hex(res.return_bytes)
        with self.s.tx() as c:
            j = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if j["epoch"] != epoch or j["state"] != "EFFECT_STARTED":
                Store.append(c, "ZOMBIE_RESULT_REJECTED", {"job_id": job_id, "epoch": epoch, "current_epoch": j["epoch"], "state": j["state"]})
                return RunOutcome("ZOMBIE", job_id, "stale epoch: result fenced out")
            p = json.loads(j["payload"])
            hold = j["hold_nano"]
            if res.cost_nano > hold:
                # unknown liability: keep reservation, record evidence, hold locally
                c.execute("UPDATE jobs SET return_bytes=?,return_sha=?,native_exec_id=? WHERE job_id=?", (res.return_bytes, raw_sha, res.native_execution_id, job_id))
                self._set_hold(c, j, "COST_OVERRUN", f"actual {res.cost_nano} > hold {hold}")
                return RunOutcome("HELD:COST_OVERRUN", job_id)
            c.execute("UPDATE budgets SET reserved_nano=reserved_nano-?, charged_nano=charged_nano+? WHERE context_id=?", (hold, res.cost_nano, j["context_id"]))
            receipt = redact(dict(job_id=job_id, epoch=epoch, context_id=j["context_id"], goal_id=j["goal_id"], step_id=j["step_id"],
                                  resource_id=resource_id, actor_id=j["actor_id"], config_digest=p["config_digest"],
                                  source_sha256=p["source_sha256"], native_execution_id=res.native_execution_id,
                                  cost_nano=res.cost_nano, started_at=j["effect_started_at"], returned_at=now,
                                  return_raw_sha256=raw_sha, release_id=(p.get("release") or {}).get("body", {}).get("release_id")))
            rb = canonical_json(receipt)
            rsha = sha256_hex(rb)
            c.execute("INSERT INTO receipts VALUES(?,?,?)", (job_id, rb.decode(), rsha))
            consumed = _fabric.consume_return(str(epoch), str(epoch), _fabric.RuntimeInvocationResult(
                status="ATTEMPTED_RETURNED", detail="adapter return", returned_message_id=job_id), job_id)
            if not consumed.accepted:
                self._set_hold(c, j, "RETURN_NOT_CONSUMABLE", consumed.reason)
                return RunOutcome("HELD:RETURN_NOT_CONSUMABLE", job_id)
            c.execute("UPDATE jobs SET state='AWAITING_ACCEPTANCE',return_bytes=?,return_sha=?,native_exec_id=?,receipt_sha=?,charged_nano=?,hold_nano=0 WHERE job_id=?",
                      (res.return_bytes, raw_sha, res.native_execution_id, rsha, res.cost_nano, job_id))
            c.execute("INSERT INTO health(resource_id,failures) VALUES(?,0) ON CONFLICT(resource_id) DO UPDATE SET failures=0", (resource_id,))
            Store.append(c, "RETURNED", {"job_id": job_id, "epoch": epoch, "receipt_sha": rsha, "return_sha": raw_sha})
        # receipt is durable: only now clean up provider-side artefacts
        cleanup = getattr(self.adapters[resource_id], "cleanup", None)
        if cleanup:
            cleanup(res.native_execution_id)
            with self.s.tx() as c:
                Store.append(c, "CLEANED_AFTER_RECEIPT", {"job_id": job_id, "receipt_sha": rsha})
        return RunOutcome("RETURNED", job_id)

    # ------------------------------------------------------------ recovery
    def recover(self):
        """Resolve jobs whose lease expired (worker died). Never blind-retry an effect."""
        now = self.clock.now()
        results = []
        for j in self.s.read("SELECT * FROM jobs WHERE state='EFFECT_STARTED' AND lease_exp<?", (now,)):
            adapter = self.adapters.get(j["resource_id"])
            st, res = ("UNKNOWN", None)
            if adapter is not None and hasattr(adapter, "status"):
                st, res = adapter.status(j["idem_key"])
            if st == "COMPLETED":
                with self.s.tx() as c:                      # take over under a new epoch (fence old worker)
                    c.execute("UPDATE jobs SET epoch=epoch+1 WHERE job_id=?", (j["job_id"],))
                    Store.append(c, "RECOVERED_COMPLETED", {"job_id": j["job_id"], "idem": j["idem_key"]})
                    new_epoch = c.execute("SELECT epoch FROM jobs WHERE job_id=?", (j["job_id"],)).fetchone()["epoch"]
                results.append((j["job_id"], self._complete(j["job_id"], new_epoch, j["resource_id"], res).status))
            elif st == "NOT_STARTED":
                with self.s.tx() as c:
                    c.execute("UPDATE jobs SET epoch=epoch+1,state='QUEUED',claimed_by=NULL WHERE job_id=?", (j["job_id"],))
                    c.execute("DELETE FROM effects WHERE idem_key=?", (j["idem_key"],))
                    if j["hold_nano"]:
                        c.execute("UPDATE budgets SET reserved_nano=reserved_nano-? WHERE context_id=?", (j["hold_nano"], j["context_id"]))
                    c.execute("UPDATE jobs SET hold_nano=0 WHERE job_id=?", (j["job_id"],))
                    Store.append(c, "RECOVERED_REQUEUED", {"job_id": j["job_id"]})
                results.append((j["job_id"], "REQUEUED"))
            else:
                with self.s.tx() as c:
                    c.execute("UPDATE jobs SET epoch=epoch+1 WHERE job_id=?", (j["job_id"],))
                    jj = c.execute("SELECT * FROM jobs WHERE job_id=?", (j["job_id"],)).fetchone()
                    self._set_hold(c, jj, "AMBIGUOUS_UNKNOWN_LIABILITY", "runtime cannot confirm effect; reservation retained")
                results.append((j["job_id"], "HELD"))
        return results

    # ------------------------------------------------------------ acceptance
    def consume_acceptance(self, marker: dict):
        """Verify an independently signed acceptance, settle, and continue the Goal."""
        b = marker["body"]
        job = self.s.one("SELECT * FROM jobs WHERE job_id=?", (b.get("job_id", ""),))
        if job is None:
            return False, "UNKNOWN_JOB"
        if job["state"] != "AWAITING_ACCEPTANCE":
            return False, f"JOB_STATE_{job['state']}"
        role = self.acceptor_verifier.role_of(marker.get("key_id", "")) if self.acceptor_verifier else None
        if role not in (self.cfg["acceptor_role"], self.cfg["real_acceptor_role"]) or \
                not self.acceptor_verifier.verify(marker["key_id"], b, marker["sig"], role):
            return False, "BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR"
        producers = {job["actor_id"], job["claimed_by"]} | self.builder_ids
        if b["acceptor_id"] in producers or b["acceptor_id"] in self.builder_ids:
            return False, "INDEPENDENCE_VIOLATION"
        if b["verdict"] != "ACCEPT":
            return False, f"VERDICT_{b['verdict']}"
        if b["receipt_sha256"] != job["receipt_sha"]:
            return False, "RECEIPT_DIGEST_MISMATCH"
        if b["return_raw_sha256"] != sha256_hex(job["return_bytes"]):
            return False, "RETURN_DIGEST_MISMATCH"
        p = json.loads(job["payload"])
        crit = self.s.one("SELECT * FROM criteria WHERE criteria_id=?", (p.get("criteria_id") or "",))
        if crit is None or b["criteria_sha256"] != crit["sha"] or crit["registered_at"] >= job["effect_started_at"]:
            return False, "CRITERIA_NOT_PRE_REGISTERED_OR_MISMATCH"
        msha = sha256_hex(canonical_json(marker))
        with self.s.tx() as c:
            cur = c.execute("SELECT state FROM jobs WHERE job_id=?", (job["job_id"],)).fetchone()
            if cur["state"] != "AWAITING_ACCEPTANCE":
                return False, "REPLAYED_OR_CONCURRENT_ACCEPTANCE"
            c.execute("INSERT INTO acceptances VALUES(?,?,?,?,?)", (job["job_id"], json.dumps(marker, sort_keys=True), msha, b["acceptor_id"], role))
            c.execute("UPDATE jobs SET state='SETTLED',accepted_at=? WHERE job_id=?", (self.clock.now(), job["job_id"]))
            c.execute("INSERT INTO outcomes(resource_id,capability,accepted) VALUES(?,?,1) ON CONFLICT(resource_id,capability) DO UPDATE SET accepted=accepted+1",
                      (job["resource_id"], job["capability"]))
            Store.append(c, "ACCEPTED_SETTLED", {"job_id": job["job_id"], "marker_sha": msha, "acceptor": b["acceptor_id"], "role": role})
        self.advance(job["goal_id"])
        return True, "SETTLED"

    # ------------------------------------------------------------ goals / continuation
    def start_goal(self, goal_id, plan: dict):
        with self.s.tx() as c:
            c.execute("INSERT OR IGNORE INTO goals VALUES(?,?,?)", (goal_id, plan["context_id"], json.dumps(plan, sort_keys=True)))
        return self.advance(goal_id)

    def advance(self, goal_id):
        """Submit every step whose dependencies are all SETTLED. Deterministic ids make this replay-safe."""
        g = self.s.one("SELECT * FROM goals WHERE goal_id=?", (goal_id,))
        if g is None:
            return []
        plan = json.loads(g["plan"])
        done = {r["step_id"]: r for r in self.s.read("SELECT step_id,job_id,receipt_sha FROM jobs WHERE goal_id=? AND state='SETTLED'", (goal_id,))}
        submitted = []
        for st in plan["steps"]:
            if st["step_id"] in done or not all(d in done for d in st.get("depends_on", [])):
                continue
            deps = sorted(done[d]["receipt_sha"] for d in st.get("depends_on", []))
            rev = sha256_hex(canonical_json(deps)) if deps else "root"
            job_id, new = self.submit(context_id=plan["context_id"], goal_id=goal_id, step_id=st["step_id"], capability=st["capability"],
                                      state_revision=rev, config_digest=plan["config_digest"], profile=tuple(st.get("profile", (1, 1, 0))),
                                      required_ops=st.get("required_ops", ()), effect_class=st.get("effect_class", "routine"),
                                      payload=st.get("payload"), origin=plan.get("origin", "offline_synthetic"),
                                      predecessor=",".join(done[d]["job_id"] for d in st.get("depends_on", [])) or None,
                                      criteria_id=st.get("criteria_id"), release=st.get("release"), target=st.get("target", ""),
                                      source_sha256=st.get("source_sha256"), max_cost_nano=st.get("max_cost_nano", 10**12))
            if new:
                submitted.append(job_id)
        return submitted

    # ------------------------------------------------------------ interventions & reporting
    def record_intervention(self, goal_id, job_id, kind, actor):
        with self.s.tx() as c:
            c.execute("INSERT INTO interventions(goal_id,job_id,kind,actor,at) VALUES(?,?,?,?,?)", (goal_id, job_id, kind, actor, self.clock.now()))
            Store.append(c, "INTERVENTION", {"goal_id": goal_id, "job_id": job_id, "kind": kind, "actor": actor})

    def goal_report(self, goal_id):
        g = self.s.one("SELECT * FROM goals WHERE goal_id=?", (goal_id,))
        plan = json.loads(g["plan"])
        jobs = self.s.read("SELECT * FROM jobs WHERE goal_id=? ORDER BY seq", (goal_id,))
        n_int = self.s.one("SELECT COUNT(*) n FROM interventions WHERE goal_id=?", (goal_id,))["n"]
        accs = {r["job_id"]: r for r in self.s.read("SELECT * FROM acceptances")}
        complete = len(jobs) == len(plan["steps"]) and all(j["state"] == "SETTLED" for j in jobs)
        roles = {accs[j["job_id"]]["acceptor_role"] for j in jobs if j["job_id"] in accs}
        origin = plan.get("origin", "offline_synthetic")
        unattended = complete and n_int == 0
        real_accepted = unattended and origin == "real_work_object" and roles == {self.cfg["real_acceptor_role"]}
        return dict(goal_id=goal_id, origin=origin, complete=complete, interventions=n_int,
                    unattended_mechanism=unattended, unattended_independently_accepted_real=real_accepted,
                    jobs=[dict(job_id=j["job_id"], step=j["step_id"], resource=j["resource_id"], native_exec_id=j["native_exec_id"],
                               attempts=j["attempts"], cost_nano=j["charged_nano"], state=j["state"],
                               request_to_acceptance_s=(j["accepted_at"] - j["created_at"]) if j["accepted_at"] else None,
                               receipt_sha=j["receipt_sha"]) for j in jobs],
                    total_cost_nano=sum(j["charged_nano"] for j in jobs))
