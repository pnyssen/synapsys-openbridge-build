'use strict';
// Offline. Real vendored SC-09 ledger + real durable Python projection in separate processes. Run: node test_carrier_wiring.cjs
const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path'), cp = require('node:child_process'), crypto = require('node:crypto');
const { L, fileStore, releaseNext, Crash } = require('./carrier_wiring.cjs');
const P = require('./sc09_vendor/sc09-policy.cjs');
const FIX = path.join(__dirname, '..');
const CFG = { epoch: 'SYNF02TESTEPOCH', indexScope: 'SYNF02TESTEPOCH', unitNano: 1e7, slotCount: 500, jobCapNano: 25e7 };   // USD 5 total, USD 0.25 per job, 1 cent units
const job = (w, ret) => ({ wave_id: w, work_object_id: 'WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001', consumed_state_revision: 149, expected_return: ret });
const HAIKU = job('cycle1-haiku', 'RETURN_H.md'), SONNET = job('cycle1-sonnet', 'RETURN_S.md'), OPUS = job('cycle2-opus', 'RETURN_O.md');
const verify = async () => ({ ok: true, producer: 'D009-observer-test' });

function env() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cw-')); const db = path.join(dir, 'd.sqlite');
  cp.execFileSync('python3', ['-I', '-c', `import sys;sys.path.insert(0,${JSON.stringify(FIX)});from durable_store import init;init(${JSON.stringify(db)},[{"id":264,"x_task_id":"T1T4","x_dispatch_status":"routed"},{"id":265,"x_task_id":"T2T3","x_dispatch_status":"routed"},{"id":276,"x_task_id":"TASK275-V20","x_dispatch_status":"routed"}])`]);
  return { dir, db, store: fileStore(path.join(dir, 'ledger')) };
}
const dbq = (db, sql) => JSON.parse(cp.execFileSync('python3', ['-I', '-c', `import sqlite3,json;c=sqlite3.connect(${JSON.stringify(db)});print(json.dumps(c.execute(${JSON.stringify(sql)}).fetchall()))`], { encoding: 'utf8' }));
async function runJob(store, j, actual = 1e7) {                        // admit -> start -> settle (provider call itself is out of scope, offline)
  const res = await L.admit(store, j, 25e7, CFG); await L.start(store, res, CFG); await L.settle(store, res, actual, CFG); return res;
}
const retOf = (tag, res) => ({ bytes: Buffer.from('return ' + tag), producer: 'x', jobName: res.jobName, gen: res.gen });
const step = (e, pred, ret, next, rowK, crashAfter, linkKill, consumer = 'worker-A') =>
  releaseNext({ store: e.store, cfg: CFG, pred, ret, verify, consumer, nextJob: next, bound: 25e7, db: e.db, k: rowK[0], rid: rowK[1], tid: rowK[2], crashAfter, linkKill });
const H = ['T1T4', 264, 'T1T4'], S = ['T2T3', 265, 'T2T3'], O = ['V20', 276, 'TASK275-V20'];

test('w01 Haiku then Sonnet then Opus: each consumed return releases exactly the next job, no controller', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  const r1 = await step(e, h, retOf('H', h), SONNET, H); assert.deepEqual([r1.released, r1.state], [true, 'ADMITTED']);
  const s = { jobName: r1.jobName, gen: r1.gen }; await L.start(e.store, s, CFG); await L.settle(e.store, s, 3e7, CFG);
  const r2 = await step(e, s, retOf('S', s), OPUS, S); assert.deepEqual([r2.released, r2.state], [true, 'ADMITTED']);
  assert.equal(dbq(e.db, 'select count(*) from write_log')[0][0], 2);
  const snap = await L.snapshot(e.store, CFG); assert.equal(Object.keys(snap.next).length, 2);
});
test('w02 process death after dispatch link, before ledger consume: replay releases once, no second dispatch write', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  await assert.rejects(step(e, h, retOf('H', h), SONNET, H, 'link'), Crash);
  assert.equal((await L.snapshot(e.store, CFG)).returns[h.jobName].consumed, null);
  const r = await step(e, h, retOf('H', h), SONNET, H); assert.equal(r.state, 'ADMITTED');
  assert.equal(dbq(e.db, 'select count(*) from write_log')[0][0], 1);
});
test('w03 process death after consume, before admitNext: replay admits once, a third pass is ALREADY_ADMITTED', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  await assert.rejects(step(e, h, retOf('H', h), SONNET, H, 'consume'), Crash);
  const r = await step(e, h, retOf('H', h), SONNET, H); const r2 = await step(e, h, retOf('H', h), SONNET, H);
  assert.deepEqual([r.state, r2.state], ['ADMITTED', 'ALREADY_ADMITTED']);
  assert.equal(Object.keys((await L.snapshot(e.store, CFG)).jobs).length, 2);
});
test('w04 dispatch link process killed mid-transaction: nothing consumed, nothing admitted, recovers', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  const r = await step(e, h, retOf('H', h), SONNET, H, null, 'mid_txn'); assert.deepEqual([r.released, r.at], [false, 'link']);
  const snap = await L.snapshot(e.store, CFG); assert.equal(snap.returns[h.jobName].consumed, null); assert.equal(Object.keys(snap.next).length, 0);
  await assert.rejects(L.admitNext(e.store, h, SONNET, 25e7, CFG), /RETURN_NOT_CONSUMED/);        // carrier itself refuses to release
  assert.equal((await step(e, h, retOf('H', h), SONNET, H)).state, 'ADMITTED');
});
test('w05 ORIGINAL SHAPE (consume before link): successor spend is released while the dispatch record stays unlinked', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  await L.commitReturn(e.store, h, retOf('H', h), CFG, verify); await L.consumeReturn(e.store, h, 'worker-A', CFG);   // consumed first
  const d = require('./carrier_wiring.cjs').linkDispatch(e.db, 'T1T4', 264, 'T1T4', 'mid_txn'); assert.equal(d.died, true);
  const n = await L.admitNext(e.store, h, SONNET, 25e7, CFG);
  assert.equal(n.state, 'ADMITTED');                                                                  // defect: money released with no observable return
  assert.deepEqual(dbq(e.db, 'select x_return_ref, x_dispatch_status from dispatch_task where id=264'), [[null, 'routed']]);
});
test('w06 four concurrent wirings of the same return: one admission, one dispatch write', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  const rs = await Promise.all([1, 2, 3, 4].map(() => step(e, h, retOf('H', h), SONNET, H).catch(x => ({ err: String(x.message) }))));
  const ok = rs.filter(r => r.released), errs = rs.filter(r => r.err);
  assert.ok(ok.length >= 1 && ok.every(r => ['ADMITTED', 'ALREADY_ADMITTED'].includes(r.state)), JSON.stringify(rs));
  assert.equal(Object.keys((await L.snapshot(e.store, CFG)).next).length, 1);
  assert.equal(dbq(e.db, 'select count(*) from write_log')[0][0], 1);
});
test('w07 a different consumer cannot take over a consumed return (CONSUMED_BY_OTHER); same consumer resumes', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU); await step(e, h, retOf('H', h), SONNET, H);
  assert.equal((await L.consumeReturn(e.store, h, 'worker-B', CFG)).state, 'CONSUMED_BY_OTHER');
  assert.equal((await L.consumeReturn(e.store, h, 'worker-A', CFG)).state, 'ALREADY_CONSUMED');
});
test('w08 USD 0.25 per job cap and USD 5 total are enforced by the carrier, not by this wiring', async () => {
  const e = env(); await assert.rejects(L.admit(e.store, HAIKU, 26e7, CFG), /JOB_CAP/);
  const small = { ...CFG, slotCount: 30 }; const e2 = env(); const a = await L.admit(e2.store, HAIKU, 25e7, small); await L.start(e2.store, a, small); await L.settle(e2.store, a, 25e7, small);
  await L.commitReturn(e2.store, a, retOf('H', a), small, verify); await L.consumeReturn(e2.store, a, 'w', small);
  await assert.rejects(L.admitNext(e2.store, a, SONNET, 25e7, small), /BUDGET_EXHAUSTED/);
});
test('w11 another valid return already holds the record (CONFLICTING_RETURN): not consumed, not admitted, never overwritten', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  require('./carrier_wiring.cjs').linkDispatch(e.db, 'T2T3', 264, 'T1T4');                              // T2T3 return claims record 264 first
  const r = await step(e, h, retOf('H', h), SONNET, H); assert.deepEqual([r.released, r.at, r.state], [false, 'link', 'CONFLICTING_RETURN']);
  const snap = await L.snapshot(e.store, CFG); assert.equal(snap.returns[h.jobName].consumed, null); assert.equal(Object.keys(snap.next).length, 0);
  assert.equal(dbq(e.db, 'select count(*) from write_log')[0][0], 1);
});
test('w12 link process dies after the record is linked but before its own state commits: replay is a no-op link, then releases once', async () => {
  const e = env(); const h = await runJob(e.store, HAIKU);
  const a = await step(e, h, retOf('H', h), SONNET, H, null, 'after_dispatch_commit'); assert.deepEqual([a.released, a.at], [false, 'link']);
  assert.equal(dbq(e.db, 'select x_dispatch_status from dispatch_task where id=264')[0][0], 'review');
  const b = await step(e, h, retOf('H', h), SONNET, H); assert.equal(b.state, 'ADMITTED'); assert.equal(dbq(e.db, 'select count(*) from write_log')[0][0], 1);
});
test('w09 carrier policy approves only Haiku and Sonnet: Opus has no approved price (UNAPPROVED_MODEL)', () => {
  assert.deepEqual(Object.keys(P.MODEL), ['haiku', 'sonnet']);
  assert.throws(() => P.reserveBound({ model: 'claude-opus-5-5', ttl: 'off', request: { max_tokens: 10 } }, 100, 1e12), /UNAPPROVED_MODEL/);
});
test('w10 vendored carrier modules equal the hashes embedded in the SC09 runner workflow 5xooCiCB40ZtWEOM', () => {
  const want = { 'sc09-ledger_v5.cjs': '13795e542d7e7053488a45a203db99c93ae11c785fe2b8e3f91e3ab0e6b1c06c', 'sc09-policy.cjs': 'e6c34979b660056d16207e1592807611a1dd739d83a7f1b99b50a283fe62d31a', 'sc09-store-logcas.cjs': '5c99a9454ac64f4b59385ea1976a313003fe807d400a8d8fe86c7f93587b6ca1' };
  for (const [f, h] of Object.entries(want)) assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(__dirname, 'sc09_vendor', f))).digest('hex'), h);
});
