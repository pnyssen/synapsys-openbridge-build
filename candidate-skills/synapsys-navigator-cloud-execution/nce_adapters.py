"""Adapter contract + offline fakes. Live adapters (n8n carrier, d007 gate,
Hostinger, Odoo, SharePoint) bind to this same contract; none is provided here
because live wiring needs D007 release and credentials (held)."""
import threading
import time
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class AdapterResult:
    native_execution_id: str
    return_bytes: bytes
    cost_nano: int = 0


class TransientError(Exception):
    """Failed before any effect: safe to retry elsewhere."""


class AmbiguousError(Exception):
    """Effect may or may not have happened (lost ACK): never blind-retry."""


class FakeAdapter:
    """Deterministic offline runtime with failure injection and effect accounting."""

    def __init__(self, name, latency=0.0, cost_nano=0, produce=None):
        self.name = name
        self.latency = latency
        self.cost_nano = cost_nano
        self.produce = produce or (lambda req: b'{"classification":"POSITIVE","job":"%s"}' % req["job_id"].encode())
        self.effects = defaultdict(int)       # idem_key -> real effect count (must stay 1)
        self.completed = {}                    # idem_key -> AdapterResult
        self.fail_next = []                    # "transient" | "ambiguous_after_effect" | "crash_after_effect"
        self.cleaned = []
        self.calls = 0
        self._lock = threading.Lock()
        self.in_flight = 0
        self.max_in_flight = 0

    def submit(self, req):
        with self._lock:
            self.calls += 1
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            mode = self.fail_next.pop(0) if self.fail_next else None
        try:
            if mode == "transient":
                raise TransientError("provider 503 before effect")
            if self.latency:
                time.sleep(self.latency)
            with self._lock:
                self.effects[req["idem_key"]] += 1
                res = AdapterResult(f"{self.name}-exec-{len(self.completed) + 1:06d}", self.produce(req), self.cost_nano)
                self.completed[req["idem_key"]] = res
            if mode == "ambiguous_after_effect":
                raise AmbiguousError("ACK lost after effect")
            if mode == "crash_after_effect":
                raise SystemExit("worker crashed after effect")
            return res
        finally:
            with self._lock:
                self.in_flight -= 1

    def status(self, idem_key):
        if idem_key in self.completed:
            return "COMPLETED", self.completed[idem_key]
        return "NOT_STARTED", None

    def cleanup(self, native_id):
        self.cleaned.append(native_id)


class OpaqueAdapter(FakeAdapter):
    """Runtime that cannot report status: ambiguity must end in a local HOLD."""

    def status(self, idem_key):
        return "UNKNOWN", None
