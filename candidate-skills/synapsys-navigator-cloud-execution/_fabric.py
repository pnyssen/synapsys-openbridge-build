"""Reuse shim: put the existing transport-fabric package on sys.path (no copy)."""
import os
import sys

_FABRIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "synapsys-navigator-transport-fabric")
if _FABRIC not in sys.path:
    sys.path.insert(0, _FABRIC)

from return_bridge import consume_return  # noqa: E402,F401
from transport_types import RuntimeInvocationResult  # noqa: E402,F401
from claim_state_machine import is_stale  # noqa: E402,F401
