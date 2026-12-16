"""Offline model of SC-09 shared atomic admission + allocation rules (CANDIDATE).

Not a controller. Pure in-memory decision functions the existing carrier/Worker
could be tested against. Rules modelled (from Steward selections, 2026-12-12/16):
  R1 one shared ledger; reserve-before-run is atomic (single lock)
  R2 cap USD 5 per window, window = 7 days from D007 signature
  R3 order of use: haiku, then sonnet, then opus (first-trial scope: haiku+sonnet)
  R4 concurrency limit (default 0 until host admission qualified)
  R5 one admitted run per Work Object (no double allocation)
  R6 agents never self-assign: the request must name an allocator
  R7 no admission without a signed release naming the window
ASSUMPTION: per-run reservation estimates are inputs, not facts.
"""
import threading
from dataclasses import dataclass, field

ORDER = ("haiku", "sonnet", "opus")
ALLOCATORS = ("worker", "navigator")


@dataclass
class Window:
    cap_usd: float = 5.0
    start: float | None = None  # epoch s of D007 signature; None = unsigned
    days: int = 7
    scope: tuple = ("haiku", "sonnet")  # first trial; opus needs a wider release


@dataclass
class Ledger:
    window: Window
    concurrency: int = 0
    reserved: dict = field(default_factory=dict)   # run_id -> (wo, cls, usd)
    settled: dict = field(default_factory=dict)    # run_id -> usd
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def spent(self):
        return round(sum(self.settled.values()), 6)

    def held(self):
        return round(sum(u for _, _, u in self.reserved.values()), 6)

    def headroom(self):
        return round(self.window.cap_usd - self.spent() - self.held(), 6)


def admit(led, run_id, wo, cls, est_usd, now, allocator):
    """Atomic reserve. Returns (ok, reason)."""
    with led._lock:
        w = led.window
        if w.start is None:
            return False, "NO_SIGNED_WINDOW"
        if now < w.start or now >= w.start + w.days * 86400:
            return False, "WINDOW_EXPIRED"
        if allocator not in ALLOCATORS:
            return False, "SELF_ASSIGN_REFUSED"
        if cls not in ORDER or cls not in w.scope:
            return False, "CLASS_OUT_OF_SCOPE"
        if est_usd <= 0:
            return False, "BAD_ESTIMATE"
        if run_id in led.reserved or run_id in led.settled:
            return False, "DUPLICATE_RUN_ID"
        if any(x[0] == wo for x in led.reserved.values()):
            return False, "WORK_OBJECT_ALREADY_ADMITTED"
        if len(led.reserved) >= led.concurrency:
            return False, "CONCURRENCY_LIMIT"
        if est_usd > led.headroom() + 1e-9:
            return False, "CAP_EXCEEDED"
        led.reserved[run_id] = (wo, cls, est_usd)
        return True, "ADMITTED"


def settle(led, run_id, actual_usd):
    with led._lock:
        if run_id not in led.reserved:
            return False, "UNKNOWN_RESERVATION"
        wo, cls, est = led.reserved.pop(run_id)
        led.settled[run_id] = actual_usd
        return True, "SETTLED"


def release(led, run_id):
    """Failed/abandoned run: free the reservation, spend nothing."""
    with led._lock:
        return led.reserved.pop(run_id, None) is not None


def next_class(done_classes, scope=("haiku", "sonnet")):
    """Cheapest-first order: first in ORDER within scope not yet completed."""
    for c in ORDER:
        if c in scope and c not in done_classes:
            return c
    return None
