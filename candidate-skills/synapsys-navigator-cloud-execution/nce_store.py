"""Durable, crash-recoverable store: SQLite (WAL) with a hash-chained,
append-only ledger. One writer transaction at a time (BEGIN IMMEDIATE); every
state change is a compare-and-swap inside a transaction, so concurrent workers
and restarts cannot produce duplicate or lost effects.

This is the portable offline realisation of the shared atomic ledger
contract (claim / fence / expiry / reservation / finality). It is NOT the
live SharePoint ledger and does not replace the sole-writer Worker.
"""
import json
import sqlite3
import threading
from contextlib import contextmanager

from nce_crypto import canonical_json, sha256_hex

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT UNIQUE, context_id TEXT, goal_id TEXT, step_id TEXT,
  capability TEXT, idem_key TEXT UNIQUE, state TEXT, epoch INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0,
  claimed_by TEXT, lease_exp REAL, resource_id TEXT, actor_id TEXT, hold_nano INTEGER DEFAULT 0,
  charged_nano INTEGER DEFAULT 0, native_exec_id TEXT, receipt_sha TEXT, return_sha TEXT, return_bytes BLOB,
  predecessor TEXT, origin TEXT, hold_reason TEXT, payload TEXT, created_at REAL, accepted_at REAL,
  effect_started_at REAL, excluded TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state, seq);
CREATE TABLE IF NOT EXISTS budgets(context_id TEXT PRIMARY KEY, cap_nano INTEGER, reserved_nano INTEGER DEFAULT 0, charged_nano INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS effects(idem_key TEXT PRIMARY KEY, job_id TEXT, epoch INTEGER);
CREATE TABLE IF NOT EXISTS release_use(release_id TEXT, idem_key TEXT, PRIMARY KEY(release_id, idem_key));
CREATE TABLE IF NOT EXISTS receipts(job_id TEXT PRIMARY KEY, body TEXT, sha TEXT);
CREATE TABLE IF NOT EXISTS acceptances(job_id TEXT PRIMARY KEY, marker TEXT, marker_sha TEXT, acceptor_id TEXT, acceptor_role TEXT);
CREATE TABLE IF NOT EXISTS criteria(criteria_id TEXT PRIMARY KEY, body TEXT, sha TEXT, registered_at REAL);
CREATE TABLE IF NOT EXISTS goals(goal_id TEXT PRIMARY KEY, context_id TEXT, plan TEXT);
CREATE TABLE IF NOT EXISTS interventions(id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT, job_id TEXT, kind TEXT, actor TEXT, at REAL);
CREATE TABLE IF NOT EXISTS outcomes(resource_id TEXT, capability TEXT, accepted INTEGER DEFAULT 0, rejected INTEGER DEFAULT 0, PRIMARY KEY(resource_id, capability));
CREATE TABLE IF NOT EXISTS health(resource_id TEXT PRIMARY KEY, failures INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ledger(seq INTEGER PRIMARY KEY AUTOINCREMENT, prev TEXT, kind TEXT, payload TEXT, hash TEXT);
"""
GENESIS = "0" * 64


class Store:
    def __init__(self, path: str):
        self.path = path
        self._local = threading.local()
        with self.tx() as c:
            for stmt in SCHEMA.strip().split(";"):
                if stmt.strip():
                    c.execute(stmt)

    def _conn(self):
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=60, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=FULL")
            c.execute("PRAGMA busy_timeout=60000")
            self._local.c = c
        return c

    @contextmanager
    def tx(self):
        c = self._conn()
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise

    def read(self, sql, args=()):
        return self._conn().execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self._conn().execute(sql, args).fetchone()

    @staticmethod
    def append(c, kind: str, payload: dict):
        row = c.execute("SELECT hash FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else GENESIS
        body = canonical_json(payload).decode()
        h = sha256_hex((prev + kind + body).encode())
        c.execute("INSERT INTO ledger(prev,kind,payload,hash) VALUES(?,?,?,?)", (prev, kind, body, h))
        return h

    def verify_chain(self):
        prev = GENESIS
        n = 0
        for r in self.read("SELECT * FROM ledger ORDER BY seq"):
            if r["prev"] != prev or sha256_hex((prev + r["kind"] + r["payload"]).encode()) != r["hash"]:
                return False, n
            prev = r["hash"]
            n += 1
        return True, n

    def ledger_kinds(self, job_id=None):
        out = []
        for r in self.read("SELECT kind,payload FROM ledger ORDER BY seq"):
            if job_id is None or json.loads(r["payload"]).get("job_id") == job_id:
                out.append(r["kind"])
        return out
