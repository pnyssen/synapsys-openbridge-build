"""Independent acceptor (D009-role mechanism).

Holds its own signing key; reads only the durable receipt and raw return.
Criteria are evaluated deterministically: ACCEPT / REJECT / ABSTAIN. On
ABSTAIN (insufficient evidence, e.g. an ambiguous J2 interpretation) no
marker is produced and nothing is accepted. In production the key and
trust-anchor registration belong to D009/D007 custody, not to the builder."""
import json

from nce_crypto import Signer, canonical_json, sha256_hex


class IndependentAcceptor:
    def __init__(self, acceptor_id: str, signer: Signer, store):
        self.acceptor_id, self.signer, self.store = acceptor_id, signer, store

    def review(self, job_id: str, check):
        job = self.store.one("SELECT * FROM jobs WHERE job_id=?", (job_id,))
        if job is None or job["state"] != "AWAITING_ACCEPTANCE":
            return None
        p = json.loads(job["payload"])
        crit = self.store.one("SELECT sha FROM criteria WHERE criteria_id=?", (p.get("criteria_id") or "",))
        raw = bytes(job["return_bytes"])
        verdict = check(raw, p)
        if verdict != "ACCEPT":
            return {"verdict": verdict, "job_id": job_id}
        body = dict(job_id=job_id, receipt_sha256=job["receipt_sha"], return_raw_sha256=sha256_hex(raw),
                    criteria_sha256=crit["sha"] if crit else "", verdict="ACCEPT", acceptor_id=self.acceptor_id,
                    scope="bounded_routine")
        return {"body": body, "key_id": self.signer.key_id, "sig": self.signer.sign(body)}
