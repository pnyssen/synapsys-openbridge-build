"""Child process for AT01: runs one cycle; optionally dies hard (os._exit) at a step boundary."""
import os
import sys

root, state, now, mode = sys.argv[1:5]
sys.path.insert(0, root)
from goal_persistence.canon import parse_ts  # noqa: E402
from goal_persistence.sim import run_cycle  # noqa: E402

hooks = {}
if mode.startswith("die_before_checkpoint:"):
    n = int(mode.split(":")[1])

    def hk(aid, step):
        if step == n:
            os._exit(0)  # conversation/process terminated: no cleanup, no flush
    hooks["before_checkpoint"] = hk
print(os.getpid(), flush=True)
run_cycle(state, parse_ts(now), {"hooks": hooks})
