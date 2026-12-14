'use strict';
// Runs against the REAL composed modules: sc09-store-logcas + sc09-reconcile over an in-memory SharePoint-semantics file IO.
// usage: node test-store-reconcile.cjs <store.cjs> <reconcile.cjs> [expectOriginalDefect]
const path = require('path'), crypto = require('crypto');
const storeP = path.resolve(process.argv[2]), recP = path.resolve(process.argv[3]), expectDefect = process.argv[4] === 'defect';
const { createLogStore } = require(storeP); const { createReconciler } = require(recP);
let fail = 0, n = 0; const chk = (name, c, extra) => { n++; if (!c) fail++; console.log((c ? 'PASS ' : 'FAIL ') + name + (extra ? ' ' + extra : '')); };
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
function world(opts = {}) {
  const files = new Map(); const log = { posts: 0 };
  const rawPost = async (p, wire) => { log.posts++; if (files.has(p)) return { status: 409, text: '' }; files.set(p, wire); return opts.lostAck ? { status: 0, text: '' } : { status: 200, text: '' }; };
  const rawRead = async p => files.has(p) ? { status: 200, text: files.get(p) } : { status: 404, text: '' };
  const io = (execId) => { const rec = createReconciler({ post: rawPost, read: rawRead, sleep: async () => {}, executionId: execId });
    return { async list(d) { return [...files.keys()].filter(k => k.startsWith(d + '/')).map(k => k.slice(d.length + 1)); }, async read(p) { if (!files.has(p)) throw Error('IO_READ_404'); return files.get(p); }, createOnly: rec }; };
  return { files, log, io };
}
(async () => {
  // T1 first commit through the real reconciler: original defect is STORE_WRITE_READBACK_MISMATCH after a successful commit
  let w = world(); let s = createLogStore(w.io('exec_1'), 'LEDGER'); let r1; try { r1 = await s.put('EP_LEDGER', 'A', null); } catch (e) { r1 = e.message; }
  if (expectDefect) { chk('F0 original defect reproduced: successful commit reported as readback failure', typeof r1 === 'string' && /STORE_WRITE_READBACK_MISMATCH|STORE_CORRUPT/.test(r1), r1); const f = [...w.files.values()][0]; chk('F0b the stored wire is committed and tagged (false failure after commit)', /"_sc09_attempt":"[0-9a-f]{64}"\}$/.test(f)); }
  else {
    chk('T1 tagged first write commits and reads back', r1 === 'ok');
    const f = [...w.files.values()][0]; chk('T1b stored wire carries valid attempt marker as last key', /^\{"v":1,"prev_sha256":null,"body":"A","_sc09_attempt":"[0-9a-f]{64}"\}$/.test(f));
    chk('T2 get returns body and version', JSON.stringify(await s.get('EP_LEDGER')) === JSON.stringify({ body: 'A', ver: 'v0001' }));
    const r2 = await createLogStore(w.io('exec_2'), 'LEDGER').put('EP_LEDGER', 'B', 'v0001'); chk('T3 second tagged append chains over stored TAGGED wire (separate execution id)', r2 === 'ok');
    const s3 = createLogStore(w.io('exec_3'), 'LEDGER'); const g = await s3.get('EP_LEDGER'); chk('T4 chain reads 2 tagged records', g && g.body === 'B' && g.ver === 'v0002');
    const f2 = w.files.get('LEDGER/EP_LEDGER__v0002.json'); chk('T4b predecessor hash is of the actual stored tagged wire', JSON.parse(f2).prev_sha256 === sha(w.files.get('LEDGER/EP_LEDGER__v0001.json')));
    chk('T5 stale expected version is a conflict, no POST', await s3.put('EP_LEDGER', 'C', 'v0001') === 'conflict');
    const posts0 = w.log.posts;
    // concurrent writers racing for the same next version: exactly one wins, loser gets conflict (create-only + attempt identity)
    const sA = createLogStore(w.io('exec_a'), 'LEDGER'), sB = createLogStore(w.io('exec_b'), 'LEDGER');
    const [ra, rb] = await Promise.all([sA.put('EP_LEDGER', 'X', 'v0002'), sB.put('EP_LEDGER', 'Y', 'v0002')].map(p => p.catch(e => 'ERR:' + e.message)));
    chk('T6 race: exactly one ok and the other conflict/refusal, never two commits', [ra, rb].filter(x => x === 'ok').length === 1 && [ra, rb].filter(x => x === 'conflict' || /^ERR:/.test(x)).length === 1, JSON.stringify([ra, rb]));
    chk('T6b chain still valid with exactly 3 records', (await createLogStore(w.io('exec_c'), 'LEDGER').get('EP_LEDGER')).ver === 'v0003');
    // lost acknowledgement: the POST lands but the response is lost -> exactly one POST, success by attempt-identity readback
    const wl = world({ lostAck: true }); const rl = await createLogStore(wl.io('exec_l'), 'LEDGER').put('EP_LEDGER', 'L', null);
    chk('T7 lost ACK recovered by read-only reconciliation, exactly one POST', rl === 'ok' && wl.log.posts === 1, 'posts=' + wl.log.posts);
    // tampered predecessor
    const wt = world(); await createLogStore(wt.io('e1'), 'LEDGER').put('EP_LEDGER', 'A', null); await createLogStore(wt.io('e2'), 'LEDGER').put('EP_LEDGER', 'B', 'v0001');
    const f2p = 'LEDGER/EP_LEDGER__v0002.json'; const orig = wt.files.get(f2p); wt.files.set(f2p, orig.replace(/"prev_sha256":"[0-9a-f]{64}"/, '"prev_sha256":"' + '0'.repeat(64) + '"'));
    chk('T8 tampered predecessor hash refused', await createLogStore(wt.io('e3'), 'LEDGER').get('EP_LEDGER').then(() => false, e => e.message === 'STORE_CORRUPT'));
    wt.files.set(f2p, orig);
    // malformed / unknown / duplicate / wrong type / noncanonical
    const bad = async (label, wire) => { const wb = world(); wb.files.set('LEDGER/EP_LEDGER__v0001.json', wire); return createLogStore(wb.io('e'), 'LEDGER').get('EP_LEDGER').then(() => false, e => e.message === 'STORE_CORRUPT').then(ok => chk(label, ok)); };
    const A64 = 'a'.repeat(64);
    await bad('T10 malformed marker (short) refused', '{"v":1,"prev_sha256":null,"body":"A","_sc09_attempt":"abc"}');
    await bad('T10b marker uppercase hex refused', '{"v":1,"prev_sha256":null,"body":"A","_sc09_attempt":"' + 'A'.repeat(64) + '"}');
    await bad('T11 unknown key refused', '{"v":1,"prev_sha256":null,"body":"A","x":1}');
    await bad('T12 duplicate key refused', '{"v":1,"prev_sha256":null,"body":"A","body":"B"}');
    await bad('T12b duplicate marker key refused', '{"v":1,"prev_sha256":null,"body":"A","_sc09_attempt":"' + A64 + '","_sc09_attempt":"' + A64 + '"}');
    await bad('T13 wrong type body refused', '{"v":1,"prev_sha256":null,"body":5}');
    await bad('T14 non-canonical whitespace refused', '{"v":1, "prev_sha256":null,"body":"A"}');
    await bad('T15 reordered keys refused', '{"prev_sha256":null,"v":1,"body":"A"}');
    await bad('T15b marker not last refused', '{"v":1,"prev_sha256":null,"_sc09_attempt":"' + A64 + '","body":"A"}');
    const wg = world(); wg.files.set('LEDGER/EP_LEDGER__v0002.json', '{"v":2,"prev_sha256":"' + A64 + '","body":"A"}'); chk('T16 gap (v0002 without v0001) refused', await createLogStore(wg.io('e'), 'LEDGER').get('EP_LEDGER').then(() => false, e => e.message === 'STORE_CORRUPT'));
    // legacy untagged record readable, and the next tagged append chains on its actual bytes
    const wlg = world(); const legacy = JSON.stringify({ v: 1, prev_sha256: null, body: 'old' }); wlg.files.set('LEDGER/EP_LEDGER__v0001.json', legacy);
    const sl = createLogStore(wlg.io('e'), 'LEDGER'); chk('T17 legacy untagged record readable', (await sl.get('EP_LEDGER')).body === 'old');
    chk('T17b tagged append after legacy record chains over legacy bytes', await sl.put('EP_LEDGER', 'new', 'v0001') === 'ok' && JSON.parse(wlg.files.get('LEDGER/EP_LEDGER__v0002.json')).prev_sha256 === sha(legacy));
    // readback detects altered stored content after commit (storage returns different bytes than written)
    const wa = world(); const io = wa.io('e'); const orig2 = io.read; io.read = async p => orig2(p).then(t => t.replace('"body":"A"', '"body":"Q"'));
    chk('T18 altered body after commit detected', await createLogStore(io, 'LEDGER').put('EP_LEDGER', 'A', null).then(() => false, e => e.message === 'STORE_WRITE_READBACK_MISMATCH'));
    // ambiguous failure never retries POST: post throws after landing -> status 0 path
  }
  console.log((fail ? 'FAILED ' : 'ALL_PASS ') + (n - fail) + '/' + n); process.exit(fail ? 1 : 0);
})();
