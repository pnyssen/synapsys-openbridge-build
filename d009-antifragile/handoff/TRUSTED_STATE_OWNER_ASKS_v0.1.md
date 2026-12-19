# D009 operational admission: trusted-state owner asks and independent-run prerequisites (v0.1)

Status: candidate. No acceptance, no PPV movement. D007 releases; D009 independently assures.

## Owner asks (operational admission cannot succeed until these exist; no fixture data is substituted)
1. Context entitlement for the D009 executor identity. CTX-SS member_ids is empty (steward user 10); CTX-BASIN has no steward or members. Owner: Context steward / D007. Today: REJECT_ACTOR_NOT_ENTITLED.
2. Spend state. TOKEN_LEDGER.json is UNKNOWN (no meter reading since 2026-11-01). Owner: Steward meter reading; Worker is the sole ledger writer. Today: HELD_SPEND_UNKNOWN.
3. Revision. Odoo synapsys.work.object state_revision is 0 (unset) versus pointer revision 56 (pointer file dated 2026-10-10, previous pointer sha READBACK_REQUIRED). Owner: Navigator/Hub (pointer writer) and D007/Odoo steward.
4. UIQ/WA. UIQ_VIEW is built against C171, live capsule C182; ranks are not mapped to Work Object codes; no WA source was found. Owner: Navigator/Worker (UIQ writer).
5. Key custody. No D009_ENGAGEMENT_KEY or receipt-seal key issued; carrier command not named. Owner: D007.
6. Registry coverage. Odoo holds one Work Object; packets for others are REJECT_WORK_OBJECT_UNKNOWN. Owner: D007/Odoo steward.
7. Packets. No queue packet begins "EXECUTOR: d009". Worker must consume outbox and ledger_delta (Worker-written).

## Independent execution prerequisites (D009 seat)
- Python 3 stdlib only; run with python3 -I. Node 22 for conformance/decide.mjs.
- Non-root checks: setpriv --reuid=65534 --regid=65534 --clear-groups.
- Suites: tests/test_*.py (121 tests as root). Mutation runs on disposable copies only: run_mutants_v2.sh, run_mutants.sh.
- Reproduction against any tree: python3 -I repro_weaknesses.py SRC_DIR (expects WEAKNESSES_PRESENT=6/6 on 633f43b, 0/6 on this candidate).
- Verify mutation preservation independently with preservation_check.py (shares no code with safe_mutate.py).
