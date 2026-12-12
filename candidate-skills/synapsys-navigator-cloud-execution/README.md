# synapsys-navigator-cloud-execution (CANDIDATE, offline)

Engineering delta for task266/SC-09 "Navigator autonomous cloud execution". It **extends the existing
`synapsys-navigator-transport-fabric`** (resolver, replay validator, claim rules, return bridge are imported
unchanged via `_fabric.py`; its 93 tests still pass). It is not a new carrier, controller, ledger of record,
queue or schedule; it is the portable, tested realisation of the continuity contract the fabric left abstract.

## Why this is needed (challenge of the existing solution)
| Existing | Gap found | Delta here |
|---|---|---|
| Fabric: pure functions, "true atomicity belongs to live wiring" | no durable CAS, fencing, restart | `nce_store` SQLite WAL + hash-chained ledger; epoch fencing in every write |
| Stage 3 fixture cycles: 2 Steward taps each, builder-written markers (D009 PASS_WITH_CONDITIONS, 0/2 unattended) | acceptance not independently attributable | `nce_acceptor` + Ed25519 trust anchor: engine holds public keys only; producer/builder acceptors refused; criteria hash-bound before the effect |
| Release = tap + mechanical record | no effect-boundary scope check | `nce_release`: signed exact scope (context, actor, ops, target, source digest, expiry, max effects, cost cap, rollback ref) re-verified when the effect starts |
| Fixed route tables | no capability/FFE/health/cost selection or safe re-selection | `nce_selector`: hard filters then deterministic score; re-select on failure; circuit breaker; neutral/backward/forward/hold motion |
| Cost: ledger USD settle | no reservation-before-call/overrun handling | reserve → settle/refund; overrun and ambiguous ACK keep reservation as unknown liability and hold locally |
| V6/V7 regressions (wrapper vs raw hash, J2 abstain, expiry/finality, stale epoch) | not executable | tests below |

## Run
```
pip install -r requirements.txt
python3 run_acceptance.py          # pytest A01-A10 + 9-mutant check + fabric suite + load 1/3/10/50 -> results/ACCEPTANCE_RESULTS.json
```
Stdlib + `cryptography`; no network, no provider call, no spend, no protected system touched.

## Acceptance map (what is and is NOT demonstrated)
| ID | Offline evidence | Live gap (boundary owner) |
|---|---|---|
| A01 | raw-byte digest required, wrapper digest refused; config-digest and cross-Context denial | live source retrieval from SharePoint/GitHub (adapter) |
| A02 | Form→Nyssen / Flow→SynapSys selection; availability change reroutes; transient failure reselects with 1 effect; circuit breaker; motion; no-eligible = local HOLD | real availability/health feeds |
| A03 | valid exact release runs; 8 scope violations, forged key, replay past max-effects refused; protected effect without release = HOLD, 0 adapter calls | actual cloud canary through d007 gate (D007 release) |
| A04 | receipts redact secrets, keep digests; receipt durable before cleanup | mounts/socket/rotation on host (not testable offline) |
| A05 | not covered beyond reselect-on-transient | immutable cross-server artefact transfer |
| A06 | effect never starts without rollback ref | backup/restore on isolated target |
| A07 | 8-thread single winner; idempotent submit; zombie fenced; crash-after-effect recovered with 1 effect; ambiguous ACK and unknown status hold (no blind retry); funding cap; overrun hold; bounded retries; single-flight; backpressure refuses not drops; tamper detected | shared SharePoint ledger CAS parity |
| A08 | independent signed acceptance; builder/producer/untrusted/forged/altered/wrong-job/wrapper-hash/replay/late-criteria refused; ABSTAIN yields nothing | D009 key custody and trust-anchor registration (Steward/D007) |
| A09 | goal plan continues automatically, deterministic attributable next jobs, 2 consecutive offline cycles with 0 interventions; recovery mid-goal | **0 real accepted unattended cycles.** Counter requires origin `real_work_object` + D009-registered acceptor role + zero interventions |
| A10 | 1/3/10/50 loads, 0 duplicate effects, single-flight honoured, chain intact | real VPS headroom (not measured; 2 CPU/8 GB per mission baseline) |

## Deployment (held, needs D007 release; nothing here deploys)
1. Reuse existing n8n carrier / d007 gate as `Adapter` (`submit/status/cleanup` in `nce_adapters.py`); no new carrier.
2. D007 registers the release-signer public key (`role D007_RELEASE`) and D009 registers the acceptor public key (`role D009_ACCEPTOR`) in the trust anchor. Private keys never enter the engine host.
3. Run one engine process per Context set against a durable volume; set `max_concurrency=1` per provider resource until concurrency is proved.
4. Canary: one harmless routine job through the real adapter on an authorised isolated target; confirm ledger chain `verify_chain()`.

## Recovery
- Process death: restart, call `Engine.recover()`. Completed effects are adopted under a new epoch; never-started effects requeue; unknown effects become HELD with reservation retained. Nothing is retried blindly.
- Stale worker result after takeover: rejected (`ZOMBIE_RESULT_REJECTED`).
- HELD jobs (FUNDING, AWAITING_RELEASE, RELEASE_REFUSED, AMBIGUOUS_*, COST_OVERRUN) need the named owner; engine continues unrelated jobs.
- Ledger tamper: `Store.verify_chain()` returns the first bad position.

## Limits (stated, not hidden)
SQLite is single-host; multi-host needs the shared ledger CAS. Load figures use a 20 ms simulated adapter and batch acceptance, so latency is mechanism evidence, not VPS capacity. Hostinger/Odoo/N8N/SharePoint adapters are not provided (live wiring needs D007 release). Commercial/IP outcomes O4–O9 are not engineered here (owners: commercial, SC-08/SM-03).

## Interop with the v5b/Stage 3 JS runner (added after the Steward chose the v5b pilot)
`interop/verify_marker.cjs` verifies the same Ed25519-over-canonical-JSON acceptance markers in Node (no deps), with
Python-generated vectors (`make_vectors.py`, `vectors.json`). It is the bridge for D009/D007 to adopt independent
acceptance in v5b without a second runner, register or ledger. v5b's own job register and SharePoint ledger stay the
carrier; this package supplies the marker/release contract and the regression vectors. Not wired into v5b (needs D007).

## D009 acceptor key registration (Steward ruling 2026-12-12: D009 holds the acceptance key)
1. D009 generates an Ed25519 keypair in its own custody (private key never leaves D009; never in chat, logs, receipts or the engine host).
2. D009 supplies only the 32-byte public key (hex). `key_id` = first 16 hex of SHA-256 of the raw public key.
3. D007 registers it in the trust anchor with role `D009_ACCEPTOR` (`Verifier.trust(key_id, "D009_ACCEPTOR", pub)`); registration is a recorded D007 action, not performed by the builder.
4. Check: `python3 interop/make_vectors.py && node interop/verify_marker.cjs` style vector with the D009 key must verify; builder/producer ids must be refused.
5. Rotation/revocation: `Verifier.revoke(key_id)`; old-key markers are then refused. The standing-acceptance scope (bounded routine criteria) is a separate pending Steward decision.

## Evolve loop (offline)
Independent-acceptor results feed `outcomes(resource, capability)`; selection adds a bounded learned-quality term (weight 0.15, Laplace prior, neutral at no evidence). It breaks near-ties toward resources whose results are accepted and away from rejected ones; it cannot override a clearly better FFE fit (tested). Weights are unvalidated engineering defaults pending real acceptance data.
