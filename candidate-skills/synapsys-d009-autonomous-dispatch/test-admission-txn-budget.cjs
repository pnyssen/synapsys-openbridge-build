'use strict';
// Shared-budget integrity regression (Codex D009 defect 1, 15 Dec 2026): a released reservation must never be resurrected.
const T = require('./admission-txn.cjs'), fs = require('fs'), os = require('os'), path = require('path');
let pass = 0, fail = 0; const ck = (n, ok) => { if (ok) pass++; else { fail++; console.log('FAIL ' + n); } };
const F = { approved_usd: '1', window_usd: '0.4' };
const A = { funding_id: 'f', cost_cap: { usd: '0.4' }, packet_sha256: 'pa' }, B = { ...A, packet_sha256: 'pb' };
const ka = 'a'.repeat(40), kb = 'b'.repeat(40), kc = 'c'.repeat(40);
const L = { holder: 'h', token: 'new', expires_utc: '2026-12-15T03:00:00Z' }, now = '2026-12-15T02:00:00Z', past = '2026-12-15T01:00:00Z';
const old = { holder: 'h0', token: 'old', expires_utc: past };
const txt = (c) => 'status: ok\ncost_usd: ' + c;
const settled = (io) => io.list('SETTLE').map(k => JSON.parse(io.read('SETTLE/' + k)).cost_usd);
const total = (io) => settled(io).reduce((s, x) => s + Number(x), 0);
const stores = { mem: () => T.memStore(), fs: () => T.fsStore(fs.mkdtempSync(path.join(os.tmpdir(), 'bud-'))) };
for (const [sn, mk] of Object.entries(stores)) {
  { // 1 Codex scenario: A reserves, expires, released; B takes window; A returns with new lease
    const io = mk(); T.claim(io, ka, old, '2026-12-15T00:00:00Z');
    ck(sn + ' A reserved', T.reserve(io, A, ka, F) === 'RESERVED');
    ck(sn + ' release true', T.releaseUnused(io, ka, now, past, 0) === true);
    ck(sn + ' B reserves freed window', T.reserve(io, B, kb, F) === 'RESERVED');
    const ra = T.commit(io, A, ka, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/a.md', now, F);
    ck(sn + ' released A rejected', ra.grade === 'REJECTED' && ra.reasons.includes('RESERVATION_RELEASED'));
    const rb = T.commit(io, B, kb, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/b.md', now, F);
    ck(sn + ' B accepted', rb.consumable_as_accepted === true);
    ck(sn + ' total settled <= window', total(io) <= 0.4 && settled(io).length === 1);
    ck(sn + ' A return file not created', io.read('RETURNS/WO/RETURNS/a.md') === null && !io.list('').includes('x'));
    ck(sn + ' reserve of released job refused directly', T.reserve(io, A, ka, F) === 'RESERVATION_RELEASED');
  }
  { // 2 release before any claim: tombstone blocks later commit and later claim
    const io = mk();
    ck(sn + ' release with no claim', T.releaseUnused(io, kc, now, past, 0) === true);
    const r = T.commit(io, A, kc, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/c.md', now, F);
    ck(sn + ' commit after tombstone release rejected', r.grade === 'REJECTED');
    ck(sn + ' claim after tombstone release refused', T.claim(io, kc, { holder: 'z', token: 'z', expires_utc: '2027-01-01T00:00:00Z' }, now) === null);
    ck(sn + ' nothing settled', settled(io).length === 0);
  }
  { // 3 race: release lands between A's reserve and A's commit point -> exactly one of {commit, release}
    const io = mk(); T.claim(io, ka, old, '2026-12-15T00:00:00Z');
    let rel = null;
    const ra = T.commit(io, A, ka, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/a.md', now, F, { beforeCommit: (s) => { rel = T.releaseUnused(s, ka, now, past, 0); } });
    ck(sn + ' race: release sealed the generation first', rel === true);
    ck(sn + ' race: A loses at commit point', ra.grade === 'REJECTED' && ra.consumable_as_accepted === false);
    ck(sn + ' race: B can reserve and commit', T.reserve(io, B, kb, F) === 'RESERVED' && T.commit(io, B, kb, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/b.md', now, F).consumable_as_accepted === true);
    ck(sn + ' race: total <= window', total(io) <= 0.4);
  }
  { // 4 the other order: commit wins, release refused
    const io = mk(); T.claim(io, ka, old, '2026-12-15T00:00:00Z');
    const ra = T.commit(io, A, ka, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/a.md', now, F);
    ck(sn + ' commit first accepted', ra.consumable_as_accepted === true);
    ck(sn + ' release after commit refused', T.releaseUnused(io, ka, now, past, 0) === false);
    ck(sn + ' B refused by cap', T.reserve(io, B, kb, F) === 'AGGREGATE_CAP_EXCEEDED');
    const rp = T.commit(io, A, ka, L, { position: 'p' }, txt('0.4'), 'WO/RETURNS/a.md', now, F);
    ck(sn + ' exact replay after commit idempotent, not double settled', rp.reasons.includes('ALREADY_CONSUMED_IDEMPOTENT') || rp.consumable_as_accepted === true);
    ck(sn + ' still one settlement', settled(io).length === 1);
  }
  { // 5 attempts > 0 or live lease: not released, cap stays counted
    const io = mk(); T.claim(io, ka, old, '2026-12-15T00:00:00Z'); T.reserve(io, A, ka, F);
    ck(sn + ' attempts>0 not released', T.releaseUnused(io, ka, now, past, 1) === false);
    ck(sn + ' live lease not released', T.releaseUnused(io, ka, now, '2026-12-15T05:00:00Z', 0) === false);
    ck(sn + ' B refused while A counted', T.reserve(io, B, kb, F) === 'AGGREGATE_CAP_EXCEEDED');
  }
  { // 6 takeover then release: takeover supersedes older generation, release seals newest only
    const io = mk(); T.claim(io, ka, old, '2026-12-15T00:00:00Z');
    const g2 = T.claim(io, ka, { holder: 'h2', token: 't2', expires_utc: '2026-12-15T01:30:00Z' }, now);
    ck(sn + ' takeover g2', g2 === 2);
    T.reserve(io, A, ka, F);
    ck(sn + ' release after takeover', T.releaseUnused(io, ka, now, '2026-12-15T01:30:00Z', 0) === true);
    const r = T.commit(io, A, ka, { holder: 'h2', token: 't2', expires_utc: '2026-12-15T01:30:00Z' }, { position: 'p' }, txt('0.4'), 'WO/RETURNS/a.md', now, F);
    ck(sn + ' stale holder cannot commit after release', r.grade === 'REJECTED');
  }
}
console.log(`admission-txn-budget: ${pass} passed, ${fail} failed`); process.exit(fail ? 1 : 0);
