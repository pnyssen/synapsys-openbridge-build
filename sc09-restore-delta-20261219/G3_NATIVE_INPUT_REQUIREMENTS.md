# Goal Persistence G3: what the native register must supply (response to D007 A3). Candidate, no Odoo writes, owner action.
Fact: GP_G3_adapter.py (sha256 6ed210813a9b80aa2eb22c8d0d62730de951de0bf067b9336a60dff2865334b6, read-only, no I/O) cannot establish SCHEDULED, leased or dispatched state from what exists. Its own report lists these as unknown when absent:
1 triggers[]: per Work Object a verified Worker or n8n trigger with id, enabled, verified (without it: "no verified Worker/n8n trigger supplied: SCHEDULED cannot be established").
2 leases[]: per Work Object lease heartbeat_at, step, checkpoint (lanes_without_lease_registry stays true).
3 verified dispatch: dispatch receipt path and sha (handoff MANIFEST) for every packet with an expected_return (expected_return_without_dispatch).
4 structured boundaries: NEEDS_YOU items with owner, intervention and restart condition for every held Work Object.
The INBOX route-state sensor reads INBOX packets only; it cannot supply 1 to 3 per Work Object and this CR line does not claim it does. Owner: the register owner of U03.1 (Odoo, Navigator/D007); this lane has no Odoo write path and creates no fields. Activation of G3 waits for those native inputs and for GP tests run against real rows. State: open, not closed by seq 9.
