'use strict';
const test = require('node:test'), a = require('node:assert/strict'), crypto = require('node:crypto');
const M = require('./sc09-fixture-session-v3.cjs');
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const TOK = 'one-use-token', NOW = 1000;
const mkConfig = o => ({ allow: { haiku: { agent_id: 'agent_HAIKU', version: 3, env_id: 'env_FIX' } }, tokenSha256: sha(TOK), expiresAtMs: 5000, ...o });
function deps(o = {}) {
  const order = [], claimed = new Set(); let creates = 0;
  const L = { async admit(s, l, b) { order.push('admit'); if (o.admitErr) throw Error(o.admitErr); return { jobName: 'job1', gen: 1, b }; }, async start() { order.push('START'); }, async settle(s, r, act) { order.push('settle'); const st = act === null ? 'RETAINED' : act > 25e7 ? 'OVERRUN_FLAGGED' : 'SETTLED'; return { state: st, flagD007: act !== null && act > 25e7 }; }, async commitReturn(s, r, ret, c, v) { order.push('commit'); const ok = await v({ bind: { w: 'WO', r: 'R', s: 149 } }); return { verified: ok && ok.ok === true, hash: 'h' }; } };
  const good = { id: 'sesn_FIX1', authenticated: true, agent_id: 'agent_HAIKU', agent_version: 3, environment_id: 'env_FIX', metadata: { sc09_job: 'job1', gen: '1' }, stop_reason: 'end_turn', usage: { list_cost_cents: '15' }, final_message: 'out' };
  const T = { async createAndRun() { creates++; order.push('create'); if (o.createThrows) throw Error('t'); return { id: ('createId' in o) ? o.createId : 'sesn_FIX1' }; }, async readback() { order.push('readback'); if (o.rbThrows) throw Error('x'); return o.rb === null ? null : { ...good, ...(o.rb || {}) }; } };
  const claims = { async create(k) { if (o.claimThrows) throw Error('c'); if (claimed.has(k)) return 'exists'; claimed.add(k); return 'ok'; } };
  return { d: { ledger: L, store: {}, cfg: {}, config: ('config' in o) ? o.config : mkConfig(o.cfgO), transport: T, claims, now: () => (o.now === undefined ? NOW : o.now) }, order, creates: () => creates, claimed };
}
const job = (o = {}) => ({ agent_key: 'haiku', budget_cents: 25, instructions: 'x', token: TOK, ledger: { wave_id: 'W', work_object_id: 'WO', expected_return: 'R', consumed_state_revision: 149 }, ...o });
const run = async (o, j) => { const x = deps(o); const r = await M.runFixtureSession(j || job(), x.d); return { r, ...x }; };
test('positive: ordered admit,START,create,readback,settle,commit; verified', async () => { const { r, order } = await run(); a.equal(r.status, 'RETURNED_VERIFIED'); a.deepEqual(order, ['admit', 'START', 'create', 'readback', 'settle', 'commit']); a.equal(r.sessionId, 'sesn_FIX1'); });
for (const k of ['constructor', 'toString', '__proto__', 'hasOwnProperty', 'opus', undefined]) test('F03 agent_key ' + String(k) + ' refused pre-egress', async () => { const { r, creates } = await run({}, job({ agent_key: k })); a.equal(r.refusal, 'AGENT_KEY_NOT_ALLOWED'); a.equal(creates(), 0); });
for (const b of [26, 24, 100, 101, 0, -1, 25.5, '25', NaN, undefined]) test('F03 budget ' + String(b) + ' refused', async () => { const { r, creates, order } = await run({}, job({ budget_cents: b })); a.equal(r.refusal, 'BUDGET_NOT_FIXTURE_ENVELOPE'); a.equal(creates(), 0); a.deepEqual(order, []); });
test('F03 malformed config fails closed', async () => { for (const c of [null, {}, mkConfig({ allow: {} }), mkConfig({ allow: { haiku: { agent_id: 'x', version: 1, env_id: 'env_A' } } }), mkConfig({ allow: { haiku: { agent_id: 'agent_A', version: 1.5, env_id: 'env_A' } } }), mkConfig({ tokenSha256: 'zz' }), mkConfig({ expiresAtMs: 'soon' }), mkConfig({ allow: { haiku: { agent_id: 'agent_A', version: 1, env_id: 'env_A' }, opus: { agent_id: 'agent_B', version: 1, env_id: 'env_B' } } })]) { const { r, creates } = await run({ config: c }); a.equal(r.refusal, 'CONFIG_MALFORMED'); a.equal(creates(), 0); } });
test('F03 expired (pre-egress, at and after expiry)', async () => { for (const n of [5000, 5001, NaN]) { const { r, creates, order } = await run({ now: n }); a.equal(r.refusal, 'EXPIRED'); a.equal(creates(), 0); a.deepEqual(order, []); } });
test('F03 invalid or missing token refused, nothing consumed', async () => { for (const t of ['wrong', '', undefined, 5]) { const { r, claimed, creates } = await run({}, job({ token: t })); a.equal(r.refusal, 'TOKEN_INVALID'); a.equal(claimed.size, 0); a.equal(creates(), 0); } });
test('F03 replayed token: second run never reaches the provider', async () => { const x = deps(); await M.runFixtureSession(job(), x.d); const r2 = await M.runFixtureSession(job(), x.d); a.equal(r2.refusal, 'TOKEN_REPLAYED'); a.equal(x.creates(), 1); });
test('F03 claim store failure holds before any reservation', async () => { const { r, creates, order } = await run({ claimThrows: 1 }); a.equal(r.refusal, 'CLAIM_STORE_UNKNOWN'); a.equal(creates(), 0); a.deepEqual(order, []); });
test('admission hold: no provider call, token stays spent', async () => { const { r, creates, claimed } = await run({ admitErr: 'SINGLE_FLIGHT' }); a.equal(r.status, 'HELD'); a.equal(creates(), 0); a.equal(claimed.size, 1); });
test('F04 foreign receipt fields are never RETURNED_VERIFIED, cost still settled', async () => { for (const rb of [{ metadata: { sc09_job: 'other', gen: '1' } }, { metadata: { sc09_job: 'job1', gen: '9' } }, { environment_id: 'env_OTHER' }, { agent_version: 9 }, { agent_id: 'agent_OTHER' }, { metadata: undefined }]) { const { r, order } = await run({ rb }); a.equal(r.status, 'HELD'); a.equal(r.refusal, 'RECEIPT_IDENTITY_MISMATCH'); a.ok(order.includes('settle')); a.ok(!order.includes('commit')); } });
test('F04 missing, malformed or foreign session id', async () => { for (const id of [undefined, '', 5, 'bad id', 'x_FIX1']) { const { r, order } = await run({ createId: id }); a.equal(r.status, 'HELD'); a.equal(r.refusal, 'SESSION_ID_MISSING'); a.ok(!order.includes('commit')); } const { r } = await run({ rb: { id: 'sesn_OTHER' } }); a.equal(r.refusal, 'READBACK_UNAUTHENTICATED_OR_MISMATCH'); });
test('F04 unauthenticated or absent readback is not accepted', async () => { for (const o of [{ rb: { authenticated: false } }, { rb: null }, { rbThrows: 1 }]) { const { r, order } = await run(o); a.equal(r.status, 'HELD'); a.ok(!order.includes('commit')); a.ok(order.includes('settle')); } });
test('F04 cost over the 25-cent fixture envelope: held, flagged, liability settled, no return', async () => { const { r, order } = await run({ rb: { usage: { list_cost_cents: '26' } } }); a.equal(r.status, 'HELD'); a.equal(r.refusal, 'COST_OVER_FIXTURE_ENVELOPE'); a.equal(r.flagD007, true); a.ok(!order.includes('commit')); });
test('F04 unknown or malformed cost: retained, no return', async () => { for (const u of [null, {}, { list_cost_cents: '1.5' }, { list_cost_cents: 15 }, { list_cost_cents: '-3' }]) { const { r, order } = await run({ rb: { usage: u } }); a.equal(r.refusal, 'COST_UNKNOWN'); a.equal(r.settle, 'RETAINED'); a.ok(!order.includes('commit')); } });
test('cost exactly 25 cents is accepted', async () => { const { r } = await run({ rb: { usage: { list_cost_cents: '25' } } }); a.equal(r.status, 'RETURNED_VERIFIED'); });
test('bad stop and empty output held, no return', async () => { for (const rb of [{ stop_reason: 'error' }, { stop_reason: 'budget_reached' }, { final_message: '' }, { final_message: null }]) { const { r, order } = await run({ rb }); a.equal(r.status, 'HELD'); a.ok(!order.includes('commit')); } });
test('ambiguous create: AMBIGUOUS, reservation retained via null settle, exactly one create, token spent', async () => { const x = deps({ createThrows: 1 }); const r = await M.runFixtureSession(job(), x.d); a.equal(r.status, 'AMBIGUOUS'); a.equal(x.creates(), 1); const r2 = await M.runFixtureSession(job(), x.d); a.equal(r2.refusal, 'TOKEN_REPLAYED'); a.equal(x.creates(), 1); });
test('F01 ledger loader refuses wrong bytes and never aliases', async () => { const fs = require('node:fs'), os = require('node:os'), p = fs.mkdtempSync(os.tmpdir() + '/l-'); fs.writeFileSync(p + '/sc09-ledger_v5.cjs', 'module.exports={}'); a.throws(() => M.loadLedgerV5(p), /LEDGER_HASH_MISMATCH/); a.equal(M.LEDGER_V5_SHA256, '13795e542d7e7053488a45a203db99c93ae11c785fe2b8e3f91e3ab0e6b1c06c'); });
// ---- v3 F04 settlement-provenance regression (15 cases from the D009 package) ----
// Recording ledger: shows exactly what the adapter passed to settle, and whether the reservation would be released.
function recDeps(o) { const x = deps(o); const rec = []; const orig = x.d.ledger.settle; x.d.ledger.settle = async (s, r, act, c) => { rec.push(act); return orig(s, r, act, c); }; return { ...x, rec }; }
const runRec = async o => { const x = recDeps(o); const r = await M.runFixtureSession(job(), x.d); return { r, ...x }; };
const cases = [
  ['foreign session id', { rb: { id: 'sesn_OTHER', usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['unauthenticated zero cost', { rb: { authenticated: false, usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['authenticated undefined', { rb: { authenticated: undefined, usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['authenticated truthy string', { rb: { authenticated: 'true', usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['wrong job', { rb: { metadata: { sc09_job: 'other', gen: '1' }, usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['wrong gen', { rb: { metadata: { sc09_job: 'job1', gen: '9' }, usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['wrong agent', { rb: { agent_id: 'agent_OTHER', usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['wrong version', { rb: { agent_version: 9, usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['wrong environment', { rb: { environment_id: 'env_OTHER', usage: { list_cost_cents: '0' } } }, null, 'HELD'],
  ['unknown cost', { rb: { usage: null } }, null, 'HELD'],
  ['malformed cost', { rb: { usage: { list_cost_cents: '1.5' } } }, null, 'HELD'],
  ['trusted zero', { rb: { usage: { list_cost_cents: '0' } } }, 0, 'RETURNED_VERIFIED'],
  ['trusted 25c', { rb: { usage: { list_cost_cents: '25' } } }, 25e7, 'RETURNED_VERIFIED'],
  ['trusted 26c', { rb: { usage: { list_cost_cents: '26' } } }, 26e7, 'HELD'],
  ['trusted bad stop', { rb: { stop_reason: 'error', usage: { list_cost_cents: '7' } } }, 7e7, 'HELD'],
];
for (const [name, o, act, status] of cases) test('F04v3 settle provenance: ' + name, async () => { const { r, rec, creates, order } = await runRec(o); a.equal(creates(), 1); a.equal(rec.length, 1); a.strictEqual(rec[0], act); a.equal(r.status, status); if (status === 'HELD') a.ok(!order.includes('commit')); });
test('F04v3 missing session id: settle null, HELD', async () => { const { r, rec } = await runRec({ createId: undefined }); a.deepEqual(rec, [null]); a.equal(r.status, 'HELD'); });
test('F04v3 ambiguous create: settle null, AMBIGUOUS, one create', async () => { const { r, rec, creates } = await runRec({ createThrows: 1 }); a.deepEqual(rec, [null]); a.equal(r.status, 'AMBIGUOUS'); a.equal(creates(), 1); });
test('F04v3 readback absent or throws: settle null', async () => { for (const o of [{ rb: null }, { rbThrows: 1 }]) { const { rec } = await runRec(o); a.deepEqual(rec, [null]); } });
test('F04v3 exactly one create and one settle for every receipt case', async () => { for (const [, o] of cases) { const { rec, creates } = await runRec(o); a.equal(creates(), 1); a.equal(rec.length, 1); } });
