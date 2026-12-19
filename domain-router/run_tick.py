"""CLI: python3 run_tick.py items.json mirror_dir [now_iso]. Reads exact return paths under mirror_dir (a read-only mirror of Working Memory).
Writes nothing but stdout. Output is a proposal for the Worker (sole state writer) to consume."""
import json, os, sys
import domain_router as R

def main(items_path, mirror, now):
    T = R.load_table(); items = json.load(open(items_path))
    def read(p):
        f = os.path.join(mirror, p)
        if not os.path.isfile(f): raise R.NotFound(p)
        return open(f, "rb").read()
    res = R.tick(items, T, read, {}, now)
    print(json.dumps({"tick_at": now, "proposal_only": True, "results": res}, indent=1)); print(R.render(res))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "2026-12-19T11:45:00Z")
