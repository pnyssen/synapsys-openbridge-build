"""Persistent (SQLite) stand-ins for the dispatch table and the Worker consumption state. CANDIDATE, offline.

Why: the in-memory fix proves the decision logic; this proves it survives process death. Rules:
 * dispatch writes are single-statement compare-and-swap inside BEGIN IMMEDIATE (atomic, one writer at a time);
 * consumption is DURABLE ONLY after commit(): the harness's early add() is transient (lost on process death),
   so a crash between the dispatch write and the consumption write replays into ALREADY_LINKED_NOOP and converges.
Test seam: SS_KILL_AT=<point> makes the process die (os._exit(137)) at that point; unset in normal use."""
import json, os, sqlite3

def _kill(point):
    if os.environ.get("SS_KILL_AT") == point: os._exit(137)

def connect(path):
    c = sqlite3.connect(path, timeout=30, isolation_level=None); c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=FULL")
    return c

SCHEMA = """
CREATE TABLE IF NOT EXISTS dispatch_task(id INTEGER PRIMARY KEY, x_task_id TEXT, x_dispatch_status TEXT, x_return_ref TEXT, x_returned_at TEXT);
CREATE TABLE IF NOT EXISTS write_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, rid INTEGER, vals TEXT);
CREATE TABLE IF NOT EXISTS consumed(key TEXT PRIMARY KEY, committed_for_ref TEXT);
"""

def init(path, rows):
    c = connect(path); c.executescript(SCHEMA)
    for r in rows:
        c.execute("INSERT OR IGNORE INTO dispatch_task VALUES(?,?,?,NULL,NULL)", (r["id"], r["x_task_id"], r["x_dispatch_status"]))
    c.close()

class SqliteDispatchTable:
    FIELDS = ("x_task_id", "x_dispatch_status", "x_return_ref", "x_returned_at")
    def __init__(self, path): self.path = path; self.c = connect(path)
    @property
    def writes(self): return [(r, json.loads(v)) for r, v in self.c.execute("SELECT rid, vals FROM write_log ORDER BY seq")]
    def get(self, rid):
        r = self.c.execute("SELECT id,x_task_id,x_dispatch_status,x_return_ref,x_returned_at FROM dispatch_task WHERE id=?", (rid,)).fetchone()
        if r is None: return None
        d = {"id": r[0], "x_task_id": r[1], "x_dispatch_status": r[2], "x_return_ref": r[3] or False, "x_returned_at": r[4] or False}
        return d
    def update_if(self, rid, expect, values):
        where, args = ["id=?"], [rid]
        for k, v in expect.items():
            assert k in self.FIELDS
            if v is False: where.append("%s IS NULL" % k)
            else: where.append("%s=?" % k); args.append(v)
        sets = ", ".join("%s=?" % k for k in values); assert all(k in self.FIELDS for k in values)
        self.c.execute("BEGIN IMMEDIATE")
        try:
            n = self.c.execute("UPDATE dispatch_task SET %s WHERE %s" % (sets, " AND ".join(where)), list(values.values()) + args).rowcount
            if n: self.c.execute("INSERT INTO write_log(rid, vals) VALUES(?,?)", (rid, json.dumps(values, sort_keys=True)))
            _kill("mid_txn")                                    # process death before COMMIT: SQLite rolls the txn back
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK"); raise
        _kill("after_dispatch_commit")                          # record is linked, consumption not yet durable, caller never told
        return n

class DurableConsumed:
    """Set-like for the harness (in / add / discard) plus commit(key). add() is transient; only commit() persists."""
    def __init__(self, path): self.c = connect(path); self.transient = set()
    @staticmethod
    def _k(key): return json.dumps(list(key))
    def __contains__(self, key):
        return key in self.transient or self.c.execute("SELECT 1 FROM consumed WHERE key=?", (self._k(key),)).fetchone() is not None
    def add(self, key): self.transient.add(key)
    def discard(self, key): self.transient.discard(key)
    def commit(self, key, ref=None):
        _kill("before_consumption_commit")                     # the readback -> durable consumption window
        self.c.execute("INSERT OR IGNORE INTO consumed VALUES(?,?)", (self._k(key), ref)); self.transient.discard(key)
        _kill("after_consumption_commit")
    def durable(self): return {r[0] for r in self.c.execute("SELECT key FROM consumed")}
