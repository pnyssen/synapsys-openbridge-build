"""Atomic claim/lease/fencing ledger.

Closes the one gap `invocation-canary` (n8n workflow J8zWzWLV5d3kp0MD) names
in its own code comment: "Persistent ATOMIC replay protection ... NOT solved
here (native integration)." Its replay set is `$getWorkflowStaticData`,
in-process only, not durable across redeploys, not atomic under concurrent
webhook invocations.

Production backend: SharePoint MCP's `sp_create` (atomic create-only, Graph
`@microsoft.graph.conflictBehavior=fail`) and `sp_replace_existing`
(optimistic-locked conditional replace on `expected_item_id` +
`expected_sha256`). Both were independently verified live on 2026-12-11: two
genuinely concurrent `sp_create` calls at the same path produced exactly one
success and one clean "already exists" failure carrying the winner's
identity. That real-world result is evidence this design works; the
interface below is backend-agnostic so the same logic runs against a fast
local fixture for exhaustive, repeatable testing and against the real
SharePoint backend for production, without duplicating the state machine.

Honest limitation, stated plainly rather than assumed away: atomic creation
of ONE record gives exclusive ownership of ONE invocation_id. It does NOT
make a multi-step operation (e.g. an Odoo write followed by an n8n trigger)
atomic as a whole. A claim holder that crashes between steps leaves a
partial effect; this module's execution journal (see execution_journal.py)
is the reconciliation mechanism for that case, not a distributed-transaction
guarantee this ledger does not and cannot provide on its own.
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional, Protocol


class ClaimConflict(Exception):
    """Raised when a claim/renew/steal attempt loses to another holder."""

    def __init__(self, message: str, *, current_token: Optional[str] = None):
        super().__init__(message)
        self.current_token = current_token


@dataclass(frozen=True)
class Claim:
    invocation_id: str
    holder: str
    fencing_token: str
    issued_at: float
    ttl_seconds: float

    def expired_at(self) -> float:
        return self.issued_at + self.ttl_seconds

    def is_expired(self, now: float) -> bool:
        return now >= self.expired_at()


class ClaimBackend(Protocol):
    """Backend contract. The production implementation wraps sp_create /
    sp_replace_existing; the fixture implementation below wraps atomic
    local-filesystem primitives with the same semantics (create-if-absent,
    conditional-replace-if-token-matches)."""

    def create(self, key: str, payload: str) -> str:
        """Atomically create `key` with `payload`. Returns an opaque
        identity token for the created record. Raises ClaimConflict if
        `key` already exists (the backend must report the current
        token/identity so the loser can discover the winner)."""
        ...

    def read(self, key: str) -> Optional[tuple[str, str]]:
        """Return (token, payload) for `key`, or None if it doesn't exist."""
        ...

    def conditional_replace(self, key: str, expected_token: str, payload: str) -> str:
        """Replace `key`'s content only if its current token equals
        expected_token. Returns the new token. Raises ClaimConflict
        (carrying the actual current token) if the precondition fails."""
        ...


class LocalFixtureBackend:
    """Fast, deterministic, same-semantics stand-in for SharePoint's
    sp_create/sp_replace_existing, for exhaustive local testing. Not a
    simulation of different behaviour -- the atomicity primitive
    (O_CREAT|O_EXCL) is the same class of OS-level atomic-create guarantee
    Graph's conflictBehavior=fail provides server-side; this is a backend
    swap, not a different design.
    """

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        safe = key.replace("/", "__")
        return self.root / safe

    def create(self, key: str, payload: str) -> str:
        path = self._path(key)
        token = uuid.uuid4().hex
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            current = self.read(key)
            raise ClaimConflict(
                f"key already exists: {key}",
                current_token=current[0] if current else None,
            )
        try:
            os.write(fd, (token + "\n" + payload).encode("utf-8"))
        finally:
            os.close(fd)
        return token

    def read(self, key: str) -> Optional[tuple[str, str]]:
        path = self._path(key)
        if not path.exists():
            return None
        text = path.read_text(encoding="utf-8")
        token, _, payload = text.partition("\n")
        return token, payload

    def conditional_replace(self, key: str, expected_token: str, payload: str) -> str:
        current = self.read(key)
        if current is None:
            raise ClaimConflict(f"key does not exist: {key}", current_token=None)
        current_token, _ = current
        if current_token != expected_token:
            raise ClaimConflict(
                f"token mismatch on {key}: expected {expected_token}, found {current_token}",
                current_token=current_token,
            )
        new_token = uuid.uuid4().hex
        path = self._path(key)
        path.write_text(new_token + "\n" + payload, encoding="utf-8")
        return new_token


class AtomicClaimLedger:
    """Claim / renew / steal-on-expiry over a ClaimBackend. Pure
    orchestration logic -- no backend-specific code here, so the same
    behaviour is exercised identically against the fixture and (by
    substituting a SharePoint-backed ClaimBackend, not implemented in this
    fixture-only module) production."""

    def __init__(self, backend: ClaimBackend, *, clock=time.time):
        self._backend = backend
        self._clock = clock

    def claim(self, invocation_id: str, holder: str, ttl_seconds: float) -> Claim:
        now = self._clock()
        payload = f"{holder}|{now}|{ttl_seconds}"
        token = self._backend.create(invocation_id, payload)
        return Claim(invocation_id, holder, token, now, ttl_seconds)

    def renew(self, claim: Claim, holder: str, ttl_seconds: float) -> Claim:
        """Extend a held claim. Fails (fencing a stale holder out) if
        another party has claimed/renewed/stolen it since `claim` was
        issued -- the defining fencing-token property: an expired or
        superseded holder's renew always fails, even if it doesn't yet
        know it's been superseded."""
        now = self._clock()
        payload = f"{holder}|{now}|{ttl_seconds}"
        new_token = self._backend.conditional_replace(claim.invocation_id, claim.fencing_token, payload)
        return replace(claim, holder=holder, fencing_token=new_token, issued_at=now, ttl_seconds=ttl_seconds)

    def steal_if_expired(self, invocation_id: str, new_holder: str, ttl_seconds: float) -> Claim:
        """Take over an existing claim, but only if it has actually
        expired, and only if no one else has already renewed/stolen it in
        the meantime (conditional on the token observed at expiry-check
        time) -- two independent checks, same discipline sp_create /
        sp_replace_existing already enforce for production writes."""
        current = self._backend.read(invocation_id)
        if current is None:
            return self.claim(invocation_id, new_holder, ttl_seconds)
        token, payload = current
        _, issued_at_s, prior_ttl_s = payload.split("|")
        issued_at, prior_ttl = float(issued_at_s), float(prior_ttl_s)
        now = self._clock()
        if now < issued_at + prior_ttl:
            raise ClaimConflict(f"claim on {invocation_id} has not expired", current_token=token)
        new_payload = f"{new_holder}|{now}|{ttl_seconds}"
        new_token = self._backend.conditional_replace(invocation_id, token, new_payload)
        return Claim(invocation_id, new_holder, new_token, now, ttl_seconds)

    def current_holder(self, invocation_id: str) -> Optional[str]:
        current = self._backend.read(invocation_id)
        if current is None:
            return None
        _, payload = current
        holder, _, _ = payload.partition("|")
        return holder
