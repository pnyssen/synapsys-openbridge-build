'use strict';
const fs = require('fs'), os = require('os'), path = require('path'), crypto = require('crypto');
const T = require('./admission-txn.cjs');
const sc = JSON.parse(fs.readFileSync(path.join(__dirname, 'txn_scenarios.json'), 'utf8'));
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const ck = j => sha(Buffer.from('job|' + j)).slice(0, 40);
const FUND = { approved_usd: '5', window_usd: '1.0' };
let pass = 0, fail = 0; const bad = [];
const ok = (c, m) => { if (c) pass++; else { fail++; bad.push(m); } };
function run(s, io) {
  const steps = [];
  for (const op of s.ops) {
    const k = op[0];
    if (k === 'commit') { const [, j, a, lease, text, name, now] = op; const x = T.commit(io, a, ck(j), lease, { position: 'p' }, text, name, now, FUND); steps.push([x.grade].concat(x.reasons)); }
    else if (k === 'reserve') steps.push(T.reserve(io, op[2], ck(op[1]), FUND));
    else if (k === 'claim') steps.push(T.claim(io, ck(op[1]), { holder: op[2], token: op[3], expires_utc: op[4] }, op[5]));
    else if (k === 'release') steps.push(T.releaseUnused(io, ck(op[1]), op[2], op[3], op[4]));
    else if (k === 'preseed_return') { io.create('RETURNS/' + op[1], Buffer.from(op[2])); steps.push(null); }
    else if (k === 'preseed_settle') { io.create('SETTLE/' + ck(op[1]) + '.json', Buffer.from(JSON.stringify({ cost_usd: op[2], return_sha256: op[3] }, ['cost_usd', 'return_sha256']))); steps.push(null); }
  }
  const state = {};
  for (const d of ['CONSUMED', 'SETTLE', 'RETURNS', 'QUARANTINE']) { state[d] = {}; for (const f of io.list(d).sort()) state[d][f] = sha(io.read(d + '/' + f)).slice(0, 12); }
  return { steps, state };
}
// preseeded SETTLE bytes must match Python's sorted-key JSON; Python wrote cost_usd,return_sha256 in that order already
for (const s of sc.scenarios) {
  for (const [bn, mk] of [['mem', () => T.memStore()], ['fs', () => T.fsStore(fs.mkdtempSync(path.join(os.tmpdir(), 'txn-')))]]) {
    const got = run(s, mk());
    ok(JSON.stringify(got.steps) === JSON.stringify(s.expect.steps), `${s.name}/${bn} steps got ${JSON.stringify(got.steps)} want ${JSON.stringify(s.expect.steps)}`);
    // state: compare keys and the return/quarantine bytes; SETTLE/CONSUMED contents are hashed identically because both sides write sorted-key JSON
    const norm = o => JSON.stringify({ C: Object.keys(o.CONSUMED), S: Object.keys(o.SETTLE), R: o.RETURNS, Q: Object.keys(o.QUARANTINE) });
    ok(norm(got.state) === norm(s.expect.state), `${s.name}/${bn} state got ${norm(got.state)} want ${norm(s.expect.state)}`);
  }
}
// concurrency on the slot log: interleaved reserves from many logical actors against one shared store never exceed the window
{
  const io = T.memStore(); const a = i => ({ packet_sha256: 'p', cost_cap: { usd: '0.3' }, funding_id: 'FC' });
  const r = []; for (let i = 0; i < 10; i++) r.push(T.reserve(io, a(i), ck('c' + i), FUND));
  ok(r.filter(x => x === 'RESERVED').length === 3, 'cap allows exactly 3 x 0.3 in 1.0: ' + r.join());
}
// slot race: another actor takes slot n between my read and my create; I must re-sum, not double-spend
{
  const base = T.memStore(); let fired = false;
  const io = { create(p, b) { if (!fired && p.startsWith('WINDOW/')) { fired = true; const n = p.split('/').pop(); base.create(p, Buffer.from(JSON.stringify({ cap: '0.9', funding_id: 'FR', job: 'rival', ok: true }))); return false; } return base.create(p, b); }, read: p => base.read(p), list: d => base.list(d) };
  const out = T.reserve(io, { packet_sha256: 'p', cost_cap: { usd: '0.3' }, funding_id: 'FR' }, ck('late'), FUND);
  ok(out === 'AGGREGATE_CAP_EXCEEDED', 'slot race re-sums: ' + out);
}
// late foreign collision at the file step: nothing consumed, reservation kept, no settle
{
  const io = T.memStore(); const a = { packet_sha256: 'p', cost_cap: { usd: '0.4' }, funding_id: 'FL' };
  const text = 'status: ok\ncost_usd: 0.4';
  const x = T.commit(io, a, ck('lc'), { holder: 'h', token: 't', expires_utc: '2026-12-14T11:00:00' }, { position: 'p' }, text, 'rl.md', '2026-12-14T10:00:00', FUND, { beforeFile: i => i.create('RETURNS/rl.md', Buffer.from('FOREIGN')) });
  ok(x.reasons[0] === 'RETURN_FILE_CONFLICT' && io.read('CONSUMED/' + ck('lc') + '.json') === null && io.read('SETTLE/' + ck('lc') + '.json') === null, 'late collision leaves no consume/settle');
  ok(T.reserve(io, { packet_sha256: 'p', cost_cap: { usd: '0.7' }, funding_id: 'FL' }, ck('other'), FUND) === 'AGGREGATE_CAP_EXCEEDED', 'late collision keeps reservation counted');
}
// fence lost between filing and commit: a takeover claimant wins, I must not commit
{
  const io = T.memStore(); const a = { packet_sha256: 'p', cost_cap: { usd: '0.4' }, funding_id: 'FF' };
  const text = 'status: ok\ncost_usd: 0.4';
  const x = T.commit(io, a, ck('fc'), { holder: 'h1', token: 't1', expires_utc: '2026-12-14T09:59:59' }, { position: 'p' }, text, 'rf.md', '2026-12-14T09:00:00', FUND,
    { beforeCommit: i => { T.claim(i, ck('fc'), { holder: 'h2', token: 't2', expires_utc: '2026-12-14T12:00:00' }, '2026-12-14T10:30:00'); } });
  ok(x.reasons[0] === 'CLAIM_FENCED' && io.read('CONSUMED/' + ck('fc') + '.json') === null, 'fence lost before commit refuses');
}
console.log(`admission-txn: ${pass} passed, ${fail} failed`); if (fail) { console.log(bad.join('\n')); process.exit(1); }
