"""Injected clocks. Core modules never read wall-clock directly."""
import datetime as _dt
import time as _time


class SystemClock:
    def now(self) -> float:
        return _time.time()

    def now_iso(self) -> str:
        return _dt.datetime.fromtimestamp(self.now(), _dt.timezone.utc).isoformat().replace("+00:00", "Z")


class FakeClock:
    def __init__(self, start: float = 1_800_000_000.0):
        self.t = start

    def now(self) -> float:
        return self.t

    def now_iso(self) -> str:
        return _dt.datetime.fromtimestamp(self.t, _dt.timezone.utc).isoformat().replace("+00:00", "Z")

    def advance(self, seconds: float):
        self.t += seconds
