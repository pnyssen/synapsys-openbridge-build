"""Before/after manual-hop count from inventory.json (Phil carrying bytes). Phases are cumulative and honest about what each needs:
 before : every out and return carried by Phil
 phase1 : publisher + pinned folders + return landing ON (no new D007 release beyond Worker pickup): outbound carry -> 0;
          returns still carried unless a writer already exists (n8n reader)
 phase2 : + D007 releases a lane-reader extension for the API-served owners: only owners with no write path, and irreducible decisions, remain
AFTER numbers are MODELLED from the offline-proven mechanism; nothing here is observed running."""
import json, os
d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventory.json"))); H = d["hops"]
before = sum(h["out"] + h["ret"] for h in H)
irr_out = sum(h["out"] for h in H if h.get("irreducible"))
p1 = irr_out + sum(h["ret"] for h in H if h["return_writer"] not in ("n8n_reader_existing", "n/a"))
p2 = irr_out + sum(h["ret"] for h in H if h["return_writer"] in ("none_exists", "irreducible_decision"))
by = {}
for h in H:
    for b in h["blockers"]: by[b] = by.get(b, 0) + 1
print(json.dumps({"hops": len(H), "before": before, "phase1_publisher_and_landing_on": p1, "phase2_plus_lane_reader_extension": p2,
                  "hops_by_blocker": dict(sorted(by.items())), "status": "MODELLED, not observed"}, indent=1))
