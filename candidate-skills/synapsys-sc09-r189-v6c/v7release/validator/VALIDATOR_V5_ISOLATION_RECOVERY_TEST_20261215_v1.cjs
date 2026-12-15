'use strict';
// usage: node v5.test.cjs <validator_v5.js> <gate.cjs> <admission-txn.cjs>
const fs = require('fs'), path = require('path');
const src = fs.readFileSync(process.argv[2], 'utf8'); const G = require(path.resolve(process.argv[3])); const { memStore } = require(path.resolve(process.argv[4]));
const K = { contract_id: 'CONTRACT-VALIDATOR-V4-FIXTURE', provider: 'anthropic', allowed_models: ['claude-sonnet-5-5', 'claude-haiku-5-5'], status_vocabulary: ['RETURNED_COMPLETE', 'RETURNED_PARTIAL', 'RETURNED_HOLD'] };
const ID = i => ({ assignment_id: 'ASG-' + i, task_id: 'T' + (270 + i), execution_id: 'EXE-' + i, collector_id: 'COL-' + i, recipient: 'WORKER' });
const META = i => ({ json: { wave_id: 'W', work_object_id: 'WO-' + i, expected_return: 'RET-' + i, consumed_state_revision: 149, authority_state: 'NO_AUTHORITY_CONFERRED', contract: K, identity: ID(i) } });
const H = 'a'.repeat(64);
const good = i => ({ KNOWN: [{ claim: 'file hash recomputed', evidence_class: 'RECOMPUTED', source: { path: 'P/x.md', sha256: H } }, { claim: 'producer says X', evidence_class: 'SOURCE_CLAIM', source: null }], ASSESSED: [{ claim: 'c', basis: 'b' }], INFERRED: ['i'], completed_delta: 'x', remaining_delta: 'y', evidence_state: 'E', reality_state: 'R', ppv_state: 'NO_MOVEMENT', authority_state: 'NO_AUTHORITY_CONFERRED', contradictions: [], learning: 'l', exactly_one_next_action: { action: 'D007 composes the exact release', owner: 'D007', trigger: 'D009 verdict filed' }, replay_validity: 'v', identity: ID(i), work_object_id: 'WO-' + i, consumed_state_revision: 149, expected_return: 'RET-' + i, status: 'RETURNED_COMPLETE' });
const resp = (i, o, over) => Object.assign({ json: { id: 'msg_0' + i, type: 'message', role: 'assistant', model: 'claude-sonnet-5-5', stop_reason: 'end_turn', content: [{ type: 'text', text: JSON.stringify(o) }] }, pairedItem: { item: i } }, over || {});
function run(mod) { const req = [0, 1, 2].map(META); const res = [0, 1, 2].map(i => resp(i, good(i))); const c = mod(req, res) || { req, res }; const f = new Function('$', '$input', src); try { const o = f(() => ({ all: () => c.req }), { all: () => c.res }); const bad = o.find(x => x.json.status === 'REJECTED_INVALID'); return bad ? ['REFUSE', bad.json.error_code, o] : ['ACCEPT', o]; } catch (e) { return ['REFUSE', e.message]; } }
const R = []; const ck = (n, ok) => R.push([n, !!ok]);
const refuse = (n, code, fn) => { const r = run(fn); ck(n + ' -> ' + code, r[0] === 'REFUSE' && r[1].startsWith(code)); };
const mut = (k, v) => (q, r) => { const o = good(0); o[k] = v; r[0] = resp(0, o); return { req: q, res: r }; };
const r0 = run((q, r) => ({ req: q, res: r }));
ck('V01 control accepted (3 items)', r0[0] === 'ACCEPT' && r0[1].length === 3);
ck('V02 output never accepted; complete candidate linkage_eligible; evidence-class kept', r0[1].every(x => x.json.accepted === false && x.json.status === 'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED' && x.json.linkage_eligible === true && x.json.disposition === 'COMPLETE_CANDIDATE'));
refuse('V03 status outside vocabulary', 'STATUS_NOT_IN_VOCABULARY', mut('status', 'ACCEPTED'));
refuse('V04 failure-word status not in vocabulary', 'STATUS_NOT_IN_VOCABULARY', mut('status', 'FAILED'));
refuse('V05 model not in contract', 'PROVIDER_MODEL_NOT_IN_CONTRACT', (q, r) => { r[0].json.model = 'claude-opus-5-5'; return { req: q, res: r }; });
const rm = run((q, r) => { q.forEach(x => x.json.contract = { ...K, allowed_models: ['claude-haiku-5-5'] }); r.forEach(x => x.json.model = 'claude-haiku-5-5'); });
ck('V06 contract-bound model: another model accepted when the contract lists it (no fixed literal)', rm[0] === 'ACCEPT');
refuse('V07 contract provider other than anthropic', 'PROVIDER_MODEL_NOT_IN_CONTRACT', (q, r) => { q[0].json.contract = { ...K, provider: 'other' }; return { req: q, res: r }; });
refuse('V08 contract missing', 'CONTRACT_MISSING_OR_INVALID', (q, r) => { delete q[0].json.contract; return { req: q, res: r }; });
refuse('V09 contract status vocabulary contains unknown label', 'CONTRACT_MISSING_OR_INVALID', (q, r) => { q[0].json.contract = { ...K, status_vocabulary: ['ACCEPTED'] }; return { req: q, res: r }; });
for (const k of ['assignment_id', 'task_id', 'execution_id', 'collector_id', 'recipient']) refuse('V10 identity.' + k + ' differs from assignment', 'IDENTITY_NOT_BOUND_TO_ASSIGNMENT', (q, r) => { const o = good(0); o.identity[k] = 'OTHER'; r[0] = resp(0, o); return { req: q, res: r }; });
refuse('V11 identity missing keys', 'IDENTITY_NOT_BOUND_TO_ASSIGNMENT', (q, r) => { const o = good(0); delete o.identity.recipient; r[0] = resp(0, o); return { req: q, res: r }; });
refuse('V12 request identity invalid', 'REQUEST_IDENTITY_INVALID', (q, r) => { delete q[0].json.identity.execution_id; return { req: q, res: r }; });
refuse('V13 duplicate assignment within a batch', 'DUPLICATE_ASSIGNMENT_IN_BATCH', (q, r) => { q[1].json.identity = ID(0); const o = good(1); o.identity = ID(0); r[1] = resp(1, o); return { req: q, res: r }; });
refuse('V14 KNOWN element is an untyped string', 'KNOWN_ELEMENT_INVALID', mut('KNOWN', ['plain string']));
refuse('V15 RECOMPUTED claim without provenance', 'KNOWN_PROVENANCE_MISSING', mut('KNOWN', [{ claim: 'c', evidence_class: 'RECOMPUTED', source: null }]));
refuse('V16 provenance with a bad sha256', 'KNOWN_PROVENANCE_MISSING', mut('KNOWN', [{ claim: 'c', evidence_class: 'READBACK', source: { path: 'p', sha256: 'zz' } }]));
refuse('V17 SOURCE_CLAIM carrying a source', 'KNOWN_PROVENANCE_UNEXPECTED', mut('KNOWN', [{ claim: 'c', evidence_class: 'SOURCE_CLAIM', source: { path: 'p', sha256: H } }]));
refuse('V18 unknown evidence class', 'KNOWN_ELEMENT_INVALID', mut('KNOWN', [{ claim: 'c', evidence_class: 'TRUST_ME', source: null }]));
refuse('V19 empty KNOWN', 'KNOWN_EMPTY', mut('KNOWN', []));
refuse('V20 next action is a plain string', 'NEXT_ACTION_NOT_SINGLE_STRUCTURED', mut('exactly_one_next_action', 'do A'));
refuse('V21 next action array', 'NEXT_ACTION_NOT_SINGLE_STRUCTURED', mut('exactly_one_next_action', [{ action: 'a', owner: 'o', trigger: 't' }]));
refuse('V22 next action with two numbered actions', 'NEXT_ACTION_NOT_SINGLE_STRUCTURED', mut('exactly_one_next_action', { action: '1. do A 2. do B', owner: 'o', trigger: 't' }));
refuse('V23 next action with newline', 'NEXT_ACTION_NOT_SINGLE_STRUCTURED', mut('exactly_one_next_action', { action: 'a\nb', owner: 'o', trigger: 't' }));
refuse('V24 next action missing owner', 'NEXT_ACTION_NOT_SINGLE_STRUCTURED', mut('exactly_one_next_action', { action: 'a', trigger: 't' }));
refuse('V24b next action with an extra key', 'NEXT_ACTION_NOT_SINGLE_STRUCTURED', mut('exactly_one_next_action', { action: 'a', owner: 'o', trigger: 't', also: 'b' }));
refuse('V25 extra top-level key (ppv_promotion)', 'RETURN_UNKNOWN_KEY', mut('ppv_promotion', 'PROMOTE'));
refuse('V26 stale consumed revision', 'STALE_OR_UNBOUND_STATE', mut('consumed_state_revision', 148));
refuse('V27 revision as string', 'STALE_OR_UNBOUND_STATE', mut('consumed_state_revision', '149'));
refuse('V28 ppv drift', 'PPV_VARIANCE', mut('ppv_state', 'PROMOTED'));
refuse('V29 authority drift', 'AUTHORITY_VARIANCE', mut('authority_state', 'APPROVED'));
refuse('V30 COMPLETE with contradictions', 'COMPLETE_NOT_SUPPORTED', mut('contradictions', ['two sources disagree']));
refuse('V31 COMPLETE with only SOURCE_CLAIM evidence', 'COMPLETE_NOT_SUPPORTED', mut('KNOWN', [{ claim: 'c', evidence_class: 'SOURCE_CLAIM', source: null }]));
refuse('V32 COMPLETE with only SIMULATED evidence', 'COMPLETE_NOT_SUPPORTED', mut('KNOWN', [{ claim: 'c', evidence_class: 'SIMULATED', source: null }]));
const rh = run((q, r) => { const o = good(0); o.status = 'RETURNED_HOLD'; o.contradictions = ['blocked by missing custody']; o.KNOWN = [{ claim: 'c', evidence_class: 'SOURCE_CLAIM', source: null }]; r[0] = resp(0, o); return { req: q, res: r }; });
ck('V33 HOLD return passes as evidence only: not accepted, not linkage eligible', rh[0] === 'ACCEPT' && rh[1][0].json.disposition === 'HOLD_EVIDENCE_ONLY' && rh[1][0].json.accepted === false && rh[1][0].json.linkage_eligible === false);
const rp = run((q, r) => { const o = good(0); o.status = 'RETURNED_PARTIAL'; r[0] = resp(0, o); return { req: q, res: r }; });
ck('V34 PARTIAL return is evidence only', rp[0] === 'ACCEPT' && rp[1][0].json.disposition === 'PARTIAL_EVIDENCE_ONLY' && rp[1][0].json.linkage_eligible === false);
refuse('V35 duplicate provider message id', 'PROVIDER_IDENTITY_INVALID', (q, r) => { r[1].json.id = r[0].json.id; return { req: q, res: r }; });
refuse('V36 trailing prose', 'RETURN_JSON', (q, r) => { r[0].json.content = [{ type: 'text', text: JSON.stringify(good(0)) + '\nthanks' }]; return { req: q, res: r }; });
refuse('V37 __proto__ key', 'RETURN_UNKNOWN_KEY', (q, r) => { r[0].json.content = [{ type: 'text', text: JSON.stringify(good(0)).replace('{', '{"__proto__":{"x":1},') }]; return { req: q, res: r }; });
refuse('V38 pairedItem swapped duplicate', 'JOB_IDENTITY_BINDING_FAILED', (q, r) => { r[1].pairedItem = { item: 0 }; return { req: q, res: r }; });
refuse('V39 stop_reason max_tokens', 'PROVIDER_STOP_NOT_COMPLETE', (q, r) => { r[0].json.stop_reason = 'max_tokens'; return { req: q, res: r }; });
refuse('V40 tool_use content block', 'PROVIDER_CONTENT_INVALID', (q, r) => { r[0].json.content.push({ type: 'tool_use', id: 'x', name: 'n', input: {} }); return { req: q, res: r }; });
ck('V41 provider usage field ignored (control)', run((q, r) => { r[0].json.usage = { input_tokens: 1 }; return { req: q, res: r }; })[0] === 'ACCEPT');
ck('V42 input mutation: validator does not alter its input', (() => { const q = [0, 1, 2].map(META), r = [0, 1, 2].map(i => resp(i, good(i))); const a = JSON.stringify([q, r]); new Function('$', '$input', src)(() => ({ all: () => q }), { all: () => r }); return a === JSON.stringify([q, r]); })());
// ---- consumption gate (reuses the existing create-only store API; fixture only)
const item = (i, over) => { const rr = run((q, r) => { if (over) { const o = good(i); Object.assign(o, over); r[i] = resp(i, o); } return { req: q, res: r }; }); return rr[1][i].json; };
const A = item(0), B = item(1);
let io = memStore(); const ctx = { current_state_revision: 149 };
let c1 = G.consume(io, A, ctx); ck('G01 first consumption RECORDED as evidence (not linked)', c1.result === 'RECORDED' && io.list('LINKS').length === 0);
let c2 = G.consume(io, A, ctx); ck('G02 lost acknowledgement: same return again is REPLAY, one record only', c2.result === 'REPLAY' && io.list('CONSUMPTION').length === 1);
const A2 = { ...A, return_canonical: A.return_canonical + ' ', return: { ...A.return, learning: 'changed' } };
let c3 = G.consume(io, A2, ctx); ck('G03 duplicate key with different payload: CONFLICT, first retained, nothing overwritten', c3.result === 'CONFLICT_FIRST_RETAINED' && c3.prior.payload_sha256 === c1.rec.payload_sha256);
let c4 = G.consume(memStore(), A, { current_state_revision: 150 }); ck('G04 stale state (Worker moved to revision 150): REJECTED STALE_STATE', c4.result === 'REJECTED' && c4.reason === 'STALE_STATE');
let c5 = G.consume(memStore(), { ...A, accepted: true }, ctx); ck('G05 item claiming accepted=true is rejected (validator output only)', c5.result === 'REJECTED');
ck('G06 no independent acceptance: not linked', G.link(io, A, null).result === 'NOT_ACCEPTED_INDEPENDENTLY' && io.list('LINKS').length === 0);
ck('G07 acceptance naming a different payload hash: not linked', G.link(io, A, { accepted_by: 'D009', accepted_payload_sha256: 'f'.repeat(64) }).result === 'NOT_ACCEPTED_INDEPENDENTLY');
ck('G08 self-acceptance by the producing collector: not linked', G.link(io, A, { accepted_by: A.identity.collector_id, accepted_payload_sha256: G.sha(A.return_canonical) }).result === 'NOT_ACCEPTED_INDEPENDENTLY');
const acc = { accepted_by: 'D009', accepted_payload_sha256: G.sha(A.return_canonical) };
ck('G09 independent acceptance of the exact payload: LINKED, capacity released', G.link(io, A, acc).result === 'LINKED' && io.list('CAPACITY_RELEASED').length === 1);
ck('G10 re-link attempt (lost ack on link): ALREADY_LINKED, no second release', G.link(io, A, acc).result === 'ALREADY_LINKED' && io.list('CAPACITY_RELEASED').length === 1 && io.list('LINKS').length === 1);
const HOLD = item(1, { status: 'RETURNED_HOLD', contradictions: ['custody missing'], KNOWN: [{ claim: 'c', evidence_class: 'SOURCE_CLAIM', source: null }] });
G.consume(io, HOLD, ctx); ck('G11 HOLD return: recorded as evidence, never linked, never releases capacity', G.link(io, HOLD, { accepted_by: 'D009', accepted_payload_sha256: G.sha(HOLD.return_canonical) }).result === 'NOT_LINKABLE' && io.list('LINKS').length === 1 && io.list('CAPACITY_RELEASED').length === 1);
ck('G12 link before any consumption record: NOT_RECORDED', G.link(memStore(), B, acc).result === 'NOT_RECORDED');
// successor selection
const S = (c) => G.selectSuccessor(c).state;
ck('S01 v1.6 -> v1.9(HOLD) -> v2.0: v2.0 head complete+accepted is SELECTED', G.selectSuccessor([{ id: 'v1.6', disposition: 'HOLD_EVIDENCE_ONLY', accepted: false }, { id: 'v1.9', disposition: 'HOLD_EVIDENCE_ONLY', accepted: false, supersedes: ['v1.6'] }, { id: 'v2.0', disposition: 'COMPLETE_CANDIDATE', accepted: true, supersedes: ['v1.9'] }]).id === 'v2.0');
ck('S02 head still HOLD: EVIDENCE_ONLY, nothing selected', S([{ id: 'v1.6', disposition: 'HOLD_EVIDENCE_ONLY', accepted: false }, { id: 'v1.9', disposition: 'HOLD_EVIDENCE_ONLY', accepted: false, supersedes: ['v1.6'] }]) === 'EVIDENCE_ONLY');
ck('S03 superseded accepted v1.6 is never selected over its HOLD successor', S([{ id: 'v1.6', disposition: 'COMPLETE_CANDIDATE', accepted: true }, { id: 'v1.9', disposition: 'HOLD_EVIDENCE_ONLY', accepted: false, supersedes: ['v1.6'] }]) === 'EVIDENCE_ONLY');
ck('S04 two live heads: HOLD_AMBIGUOUS (no guess)', S([{ id: 'a', disposition: 'COMPLETE_CANDIDATE', accepted: true }, { id: 'b', disposition: 'COMPLETE_CANDIDATE', accepted: true }]) === 'HOLD_AMBIGUOUS');
ck('S05 no candidates: NO_RETURN (recorded once, not failure)', S([]) === 'NO_RETURN');
ck('S06 complete but not independently accepted: not selected', S([{ id: 'x', disposition: 'COMPLETE_CANDIDATE', accepted: false }]) === 'EVIDENCE_ONLY');
// capacity release / refill
const cio = memStore(); const rank = ['T1', 'T2', 'T3', 'T4'].map(t => ({ task: t, assignment: 'ASG-' + t }));
let f1 = G.refill(cio, 2, rank); ck('C01 initial fill assigns the two top-ranked tasks', f1.assigned.join() === 'T1,T2' && f1.live === 2);
let f2 = G.refill(cio, 2, rank); ck('C02 refill with no release assigns nothing (capacity full, idempotent)', f2.assigned.length === 0);
const mkItem = (t) => ({ idempotency_key: t + '|ASG-' + t + '|R', return_canonical: '{"t":"' + t + '"}', accepted: false, status: 'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED', disposition: 'COMPLETE_CANDIDATE', return: { consumed_state_revision: 149 }, identity: { task_id: t, assignment_id: 'ASG-' + t, collector_id: 'COL-' + t } });
const t1 = mkItem('T1'); G.consume(cio, t1, ctx); G.link(cio, t1, { accepted_by: 'D009', accepted_payload_sha256: G.sha(t1.return_canonical) });
let f3 = G.refill(cio, 2, rank); ck('C03 accepted T1 releases a slot; refill assigns T3 only', f3.assigned.join() === 'T3' && f3.live === 2);
const t2 = mkItem('T2'); t2.disposition = 'HOLD_EVIDENCE_ONLY'; G.consume(cio, t2, ctx); G.link(cio, t2, { accepted_by: 'D009', accepted_payload_sha256: G.sha(t2.return_canonical) });
let f4 = G.refill(cio, 2, rank); ck('C04 HOLD T2 releases nothing: no refill', f4.assigned.length === 0 && f4.live === 2);
let f5 = G.refill(cio, 2, rank); ck('C05 repeated refill after link is idempotent (T1 never re-assigned)', f5.assigned.length === 0);

// ================= v5 additions: A09 isolation, A10 interruption/restart, A12 bounded retry/overload, A07 challenges =================
const fx = (mutate) => { const q = [0, 1, 2].map(META), r = [0, 1, 2].map(i => resp(i, good(i))); if (mutate) mutate(q, r); const f = new Function('$', '$input', src); return f(() => ({ all: () => q }), { all: () => r }); };
const okN = o => o.filter(x => x.json.status === 'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED').length;
// A09: one invalid item no longer discards valid siblings
let m1 = fx((q, r) => { const o = good(1); o.status = 'ACCEPTED'; r[1] = resp(1, o); });
ck('N01 A09 invalid item 1 rejected with its code; siblings 0 and 2 survive valid', m1[1].json.error_code === 'STATUS_NOT_IN_VOCABULARY' && m1[0].json.linkage_eligible === true && m1[2].json.linkage_eligible === true && okN(m1) === 2);
ck('N02 A09 rejected item is never linkable or accepted', m1[1].json.accepted === false && m1[1].json.linkage_eligible === false && m1[1].json.job_index === 1);
let m2 = fx((q, r) => { r[1].json.id = r[0].json.id; });
ck('N03 A09 duplicate provider message id: both claimants rejected (no guess), unrelated sibling survives', m2[0].json.error_code === 'PROVIDER_IDENTITY_INVALID' && m2[1].json.error_code === 'PROVIDER_IDENTITY_INVALID' && m2[2].json.linkage_eligible === true);
let m3 = fx((q, r) => { r[1].pairedItem = { item: 0 }; });
ck('N04 A09 swapped pairedItem: both claimants rejected, the unclaimed job is not silently matched', m3[0].json.error_code === 'JOB_IDENTITY_BINDING_FAILED' && m3[1].json.error_code === 'JOB_IDENTITY_BINDING_FAILED' && m3[2].json.linkage_eligible === true);
let m4 = fx((q, r) => { q[1].json.identity = ID(0); const o = good(1); o.identity = ID(0); r[1] = resp(1, o); });
ck('N05 A09 duplicate assignment: both rejected, third survives', m4[0].json.error_code === 'DUPLICATE_ASSIGNMENT_IN_BATCH' && m4[1].json.error_code === 'DUPLICATE_ASSIGNMENT_IN_BATCH' && m4[2].json.linkage_eligible === true);
let m5 = fx((q, r) => { q[1].json = null; });
ck('N06 A09 unexpected fault in one item fails closed for that item only (VALIDATOR_FAULT)', m5[1].json.error_code === 'VALIDATOR_FAULT' && okN(m5) === 2);
let m6 = fx((q, r) => { for (let i = 0; i < 3; i++) { const o = good(i); o.status = 'ACCEPTED'; r[i] = resp(i, o); } });
ck('N07 A09 all three invalid: three rejections, nothing linkable', okN(m6) === 0 && m6.length === 3);
let threw = false; try { fx((q, r) => { r.pop(); }); } catch (e) { threw = e.message === 'RETURN_CARDINALITY_MISMATCH'; }
ck('N08 A09 shared control retained: cardinality mismatch still refuses the whole batch', threw);
// A12: overload bounds
let m7 = fx((q, r) => { r[1].json.content = [{ type: 'text', text: 'x'.repeat(300000) }]; });
ck('N09 A12 oversized return rejected as RETURN_TOO_LARGE for that item only', m7[1].json.error_code === 'RETURN_TOO_LARGE' && okN(m7) === 2);
let m8 = fx((q, r) => { const o = good(1); o.KNOWN = Array.from({ length: 201 }, () => ({ claim: 'c', evidence_class: 'SOURCE_CLAIM', source: null })); r[1] = resp(1, o); });
ck('N10 A12 more than 200 KNOWN elements rejected as RETURN_TOO_LARGE', m8[1].json.error_code === 'RETURN_TOO_LARGE' && okN(m8) === 2);
// A07 challenges
let m9 = fx((q, r) => { const o = good(0); o.KNOWN = [{ claim: 'c', evidence_class: 'OBSERVED', source: { path: 'p', sha256: 'A'.repeat(64) } }]; r[0] = resp(0, o); });
ck('N11 A07 uppercase hex sha256 rejected (canonical lowercase only)', m9[0].json.error_code === 'KNOWN_PROVENANCE_MISSING');
let m10 = fx((q, r) => { const o = good(0); o.KNOWN[0].extra = 1; r[0] = resp(0, o); });
ck('N12 A07 extra key on a KNOWN element rejected', m10[0].json.error_code === 'KNOWN_ELEMENT_INVALID');
let m11 = fx((q, r) => { r[0].json.content = [{ type: 'text', text: '```json\n' + JSON.stringify(good(0)) + '\n```' }]; });
ck('N13 A07 fenced JSON control is accepted', m11[0].json.linkage_eligible === true);
let m12 = fx((q, r) => { const o = good(0); o.ASSESSED = []; r[0] = resp(0, o); });
ck('N14 A07 empty ASSESSED rejected', m12[0].json.error_code === 'ASSESSED_ELEMENT_INVALID');
ck('N15 A07 same input twice gives the same canonical return and idempotency key (determinism)', JSON.stringify(fx().map(x => [x.json.idempotency_key, x.json.return_canonical])) === JSON.stringify(fx().map(x => [x.json.idempotency_key, x.json.return_canonical])));
// A10: crash at each durable transition, restart, completion; exact end state
function crashStore(base, failAt, when) { let n = 0; return { read: p => base.read(p), list: p => base.list(p), create: (p, b) => { n++; if (n === failAt && when === 'BEFORE') throw new Error('CRASH'); const r = base.create(p, b); if (n === failAt && when === 'AFTER') throw new Error('CRASH'); return r; } }; }
const pipeline = (io) => { const it = mkItem('T9'); const out = []; out.push(G.consume(io, it, ctx).result); out.push(G.link(io, it, { accepted_by: 'D009', accepted_payload_sha256: G.sha(it.return_canonical) }).result); return out; };
let allOk = true, detail = [];
for (const when of ['BEFORE', 'AFTER']) for (let k = 1; k <= 3; k++) {
  const base = memStore(); try { pipeline(crashStore(base, k, when)); } catch (e) { if (e.message !== 'CRASH') throw e; }
  pipeline(base); G.reconcile(base); pipeline(base);   // restart: re-deliver, reconcile, re-deliver again
  const good1 = base.list('CONSUMPTION').length === 1 && base.list('LINKS').length === 1 && base.list('CAPACITY_RELEASED').length === 1;
  if (!good1) { allOk = false; detail.push(when + k); }
}
ck('N16 A10 crash before/after each of the 3 durable creates, restart: exactly 1 consumption, 1 link, 1 release' + (allOk ? '' : ' [' + detail + ']'), allOk);
{ const base = memStore(); const it = mkItem('T9'); G.consume(base, it, ctx); base.create('LINKS/T9.json', Buffer.from(JSON.stringify({ task: 'T9', assignment: 'ASG-T9', payload_sha256: G.sha(it.return_canonical), accepted_by: 'D009' })));
  const r = G.link(base, it, { accepted_by: 'D009', accepted_payload_sha256: G.sha(it.return_canonical) });
  ck('N17 A10 link present but release lost: re-entry reports ALREADY_LINKED and repairs the release once', r.result === 'ALREADY_LINKED' && r.release_repaired === true && base.list('CAPACITY_RELEASED').length === 1); }
{ const base = memStore(); const it = mkItem('T9'); G.consume(base, it, ctx); base.create('LINKS/T9.json', Buffer.from(JSON.stringify({ task: 'T9', assignment: 'ASG-T9', payload_sha256: G.sha(it.return_canonical), accepted_by: 'D009' })));
  ck('N18 A10 reconcile after restart completes the owed release and is idempotent', G.reconcile(base).repaired === 1 && G.reconcile(base).repaired === 0); }
{ const base = memStore(); G.refill(base, 1, [{ task: 'T1', assignment: 'ASG-T1' }, { task: 'T2', assignment: 'ASG-T2' }]); base.create('LINKS/T1.json', Buffer.from('{"task":"T1","assignment":"ASG-T1"}'));
  ck('N19 A10 linked task whose release is lost still frees its slot at refill (no capacity leak)', G.refill(base, 1, [{ task: 'T1', assignment: 'ASG-T1' }, { task: 'T2', assignment: 'ASG-T2' }]).assigned.join() === 'T2'); }
{ const base = memStore(); const it = mkItem('T9'); G.consume(base, it, ctx); const other = mkItem('T9'); other.return_canonical = '{"t":"other"}';
  G.link(base, it, { accepted_by: 'D009', accepted_payload_sha256: G.sha(it.return_canonical) });
  ck('N20 A10 second acceptance of a different payload for the linked task: LINK_CONFLICT or PAYLOAD_NOT_RECORDED, first retained, one link', ['LINK_CONFLICT_FIRST_RETAINED', 'PAYLOAD_NOT_RECORDED'].includes(G.link(base, other, { accepted_by: 'D009', accepted_payload_sha256: G.sha(other.return_canonical) }).result) && base.list('LINKS').length === 1); }
{ const base = memStore(); const a1 = mkItem('T9'); const a2 = { ...mkItem('T9'), idempotency_key: 'T9|ASG-OTHER|R', return_canonical: '{"t":"T9b"}', identity: { task_id: 'T9', assignment_id: 'ASG-OTHER', collector_id: 'COL' } };
  G.consume(base, a1, ctx); G.consume(base, a2, ctx); G.link(base, a1, { accepted_by: 'D009', accepted_payload_sha256: G.sha(a1.return_canonical) });
  const r2 = G.link(base, a2, { accepted_by: 'D009', accepted_payload_sha256: G.sha(a2.return_canonical) });
  ck('N20b A10 two recorded returns for one task: second acceptance is LINK_CONFLICT_FIRST_RETAINED, one link, no second release', r2.result === 'LINK_CONFLICT_FIRST_RETAINED' && base.list('LINKS').length === 1 && base.list('CAPACITY_RELEASED').length === 1); }
{ const base = memStore(); const it = mkItem('T9'); G.consume(base, it, ctx); const forged = { ...it, return_canonical: '{"t":"forged"}' };
  ck('N21 A10 link of a payload that differs from the recorded consumption: PAYLOAD_NOT_RECORDED', G.link(base, forged, { accepted_by: 'D009', accepted_payload_sha256: G.sha(forged.return_canonical) }).result === 'PAYLOAD_NOT_RECORDED' && base.list('LINKS').length === 0); }
// delayed and duplicate delivery
{ const base = memStore(); const it = mkItem('T9'); G.consume(base, it, ctx);
  ck('N22 delayed redelivery after the Worker advanced revision: REPLAY (effect already committed), not STALE', G.consume(base, it, { current_state_revision: 151 }).result === 'REPLAY');
  ck('N23 delayed first delivery after the Worker advanced revision: STALE_STATE, nothing recorded', (() => { const b = memStore(); const r = G.consume(b, mkItem('T8'), { current_state_revision: 151 }); return r.result === 'REJECTED' && r.reason === 'STALE_STATE' && b.list('CONSUMPTION').length === 0; })()); }
{ const base = memStore(); const it = mkItem('T9'); const res = Array.from({ length: 50 }, () => G.consume(base, it, ctx).result);
  ck('N24 A12 50 duplicate deliveries: 1 RECORDED, 49 REPLAY, one record', res.filter(x => x === 'RECORDED').length === 1 && res.filter(x => x === 'REPLAY').length === 49 && base.list('CONSUMPTION').length === 1); }
// A12 bounded retry
{ const base = memStore(); const seq = Array.from({ length: 6 }, () => G.attempt(base, 'T9|ASG-T9|R', 4, 100, 1000));
  ck('N25 A12 retry bounded at 4: attempts 1..4 with delays 100,200,400,800 then EXHAUSTED', seq.slice(0, 4).map(x => x.n).join() === '1,2,3,4' && seq.slice(0, 4).map(x => x.delay_ms).join() === '100,200,400,800' && seq[4].result === 'EXHAUSTED' && seq[5].result === 'EXHAUSTED');
  ck('N26 A12 exhaustion recorded exactly once (no escalation storm)', seq[4].escalation_recorded_now === true && seq[5].escalation_recorded_now === false && base.list('ESCALATIONS').length === 1);
  ck('N27 A12 delay is capped', G.attempt(memStore(), 'k', 1, 5000, 1000).delay_ms === 1000); }
// successor cycles
ck('N28 A06 cyclic lineage: HOLD_CYCLIC_LINEAGE, nothing selected', S([{ id: 'a', disposition: 'COMPLETE_CANDIDATE', accepted: true, supersedes: ['b'] }, { id: 'b', disposition: 'COMPLETE_CANDIDATE', accepted: true, supersedes: ['a'] }]) === 'HOLD_CYCLIC_LINEAGE');
// integrated: mixed batch -> consume valid siblings -> independent acceptance -> link -> refill, with crash after each step
{ const base = memStore(); const o = fx((q, r) => { const x = good(1); x.status = 'ACCEPTED'; r[1] = resp(1, x); });
  const results = o.filter(x => x.json.status === 'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED').map(x => G.consume(base, x.json, ctx).result);
  ck('N29 integrated: mixed batch consumes only the 2 valid siblings, invalid item leaves no record', results.join() === 'RECORDED,RECORDED' && base.list('CONSUMPTION').length === 2); }
let n = 0, fails = [];
for (const [name, ok] of R) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (ok) n++; else fails.push(name); }
console.log('RESULT pass=' + n + ' fail=' + (R.length - n));
process.exit(fails.length ? 1 : 0);
