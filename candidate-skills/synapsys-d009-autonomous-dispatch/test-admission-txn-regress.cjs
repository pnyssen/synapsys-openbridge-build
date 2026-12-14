'use strict';
// Regression for Lane G reconciliation findings D3/F2/F5 (basename-only return mapping) and D1/F1/F6 (check-then-create fence).
// Usage: node test-admission-txn-regress.cjs [path-to-admission-txn.cjs]   (default: ./admission-txn.cjs; run against the pre-fix blob to reproduce the defects)
const crypto = require('crypto'), path = require('path');
const T = require(path.resolve(process.argv[2] || './admission-txn.cjs'));
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const ck = j => sha(Buffer.from('job|' + j)).slice(0, 40);
const FUND = { approved_usd: '5', window_usd: '1.0' };
const text = 'status: ok\ncost_usd: 0.4';
let pass = 0, fail = 0; const bad = [];
const ok = (c, m) => { if (c) pass++; else { fail++; bad.push('FAIL ' + m); } };
const A = f => ({ packet_sha256: 'p', cost_cap: { usd: '0.4' }, funding_id: f });
const L1 = { holder: 'h1', token: 't1', expires_utc: '2026-12-14T09:59:59' };
const ME2 = { holder: 'h2', token: 't2', expires_utc: '2026-12-14T12:00:00' };
const LATER = '2026-12-14T10:30:00';
const isCommitPoint = (p, k) => p === `CONSUMED/${k}.json` || p.startsWith(`END/${k}.g1.`);   // old code commits at CONSUMED/, fixed code at END/<ck>.g<gen>

// R1 same basename under two Work Objects must not alias (D3/F2/F5)
{
  const io = T.memStore(); const d = Buffer.from('same test bytes');
  const r1 = T.fileReturn(io, 'WO-A/RETURNS/return.md', d), r2 = T.fileReturn(io, 'WO-B/RETURNS/return.md', d);
  ok(r1 === 'FILED' && r2 === 'FILED', `R1 two WOs both filed, got ${r1}/${r2}`);
  ok(T.fileReturn(io, 'WO-A/RETURNS/return.md', Buffer.from('other')) === 'CONFLICT_REFUSED', 'R1 same full path, different bytes refused');
  ok(T.fileReturn(io, 'WO-A/RETURNS/return.md', d) === 'ALREADY_FILED_IDENTICAL', 'R1 same full path, same bytes idempotent');
}
// R2 key injectivity and path hygiene
if (T.canonReturn) {
  ok(T.retKey('a/b') !== T.retKey('a%2Fb') && T.retKey('a/b') !== T.retKey('a_b'), 'R2 key injective');
  for (const bad_ of ['../x.md', '/abs.md', 'a//b.md', 'a/./b.md', 'a\\b.md', '', 'a/../b.md']) ok(T.canonReturn(bad_) === null, 'R2 rejects ' + JSON.stringify(bad_));
  const io = T.memStore();
  const x = T.commit(io, A('FP'), ck('tr'), L1, { position: 'p' }, text, '../escape.md', '2026-12-14T09:00:00', FUND);
  ok(x.reasons[0] === 'INVALID_RETURN_PATH' && io.list('CLAIMS').length === 0 && io.list('WINDOW').length === 0, 'R2 traversal refused before any claim or reservation');
}
// R3 takeover lands after the last fence read and before the commit create (Lane G reproducer): stale holder must not consume
{
  const base = T.memStore(); let fired = false; const k = ck('race');
  const io = { create(p, b) { if (!fired && isCommitPoint(p, k)) { fired = true; T.claim(base, k, ME2, LATER); } return base.create(p, b); }, read: p => base.read(p), list: d => base.list(d) };
  const x = T.commit(io, A('FR3'), k, L1, { position: 'p' }, text, 'WO-A/RETURNS/r3.md', '2026-12-14T09:00:00', FUND);
  const anyConsumed = base.list('CONSUMED').length > 0 || (T.consumedRec ? T.consumedRec(base, k) !== null : false);
  ok(fired, 'R3 interleave fired');
  ok(x.reasons[0] === 'CLAIM_FENCED' && !anyConsumed, `R3 stale holder refused after takeover, got ${x.grade}/${x.reasons} consumed=${anyConsumed}`);
  // the successor can still complete exactly once
  const y = T.commit(base, A('FR3'), k, ME2, { position: 'p' }, text, 'WO-A/RETURNS/r3.md', LATER, FUND);
  ok(y.grade === 'SIGNED_INDEPENDENT', `R3 successor commits, got ${y.grade}/${y.reasons}`);
  const z = T.commit(base, A('FR3'), k, L1, { position: 'p' }, text, 'WO-A/RETURNS/r3.md', '2026-12-14T09:00:00', FUND);
  ok(z.grade !== 'SIGNED_INDEPENDENT' || z.filing !== 'FILED', 'R3 stale holder cannot re-consume afterwards');
}
// R4 holder commits first: a later takeover attempt must not displace the committed generation
{
  const io = T.memStore(); const k = ck('first');
  const x = T.commit(io, A('FR4'), k, L1, { position: 'p' }, text, 'WO-A/RETURNS/r4.md', '2026-12-14T09:00:00', FUND);
  ok(x.grade === 'SIGNED_INDEPENDENT', 'R4 first commit accepted');
  ok(T.claim(io, k, ME2, LATER) === null, 'R4 takeover refused after commit');
  const y = T.commit(io, A('FR4'), k, ME2, { position: 'p' }, text, 'WO-A/RETURNS/r4.md', LATER, FUND);
  ok(y.grade === 'REJECTED' && y.reasons[0] === 'ALREADY_CONSUMED_IDEMPOTENT', `R4 successor replays, got ${y.reasons}`);
  const z = T.commit(io, A('FR4'), k, ME2, { position: 'p' }, 'status: ok\ncost_usd: 0.3', 'WO-A/RETURNS/r4.md', LATER, FUND);
  ok(z.grade === 'REJECTED' && z.reasons[0] !== 'ALREADY_CONSUMED_IDEMPOTENT', 'R4 different bytes after consume refused');
}
// R5 two competing takeovers of one expired generation: exactly one wins
{
  const io = T.memStore(); const k = ck('two'); T.claim(io, k, { holder: 'h1', token: 't1', expires_utc: '2026-12-14T09:59:59' }, '2026-12-14T09:00:00');
  const g2 = T.claim(io, k, ME2, LATER), g3 = T.claim(io, k, { holder: 'h3', token: 't3', expires_utc: '2026-12-14T12:00:00' }, LATER);
  ok(g2 === 2 && g3 === null, `R5 single takeover winner, got ${g2}/${g3}`);
}
// R6 crash between the commit point and the derived marker: replay heals, still exactly one consumption
if (T.consumedRec) {
  const base = T.memStore(); const k = ck('crash'); let boom = true;
  const io = { create(p, b) { if (boom && p === `CONSUMED/${k}.json`) { boom = false; throw new Error('crash'); } return base.create(p, b); }, read: p => base.read(p), list: d => base.list(d) };
  let threw = false; try { T.commit(io, A('FR6'), k, L1, { position: 'p' }, text, 'WO-A/RETURNS/r6.md', '2026-12-14T09:00:00', FUND); } catch (e) { threw = true; }
  ok(threw && T.consumedRec(base, k) !== null, 'R6 commit point durable despite crash');
  const y = T.commit(base, A('FR6'), k, L1, { position: 'p' }, text, 'WO-A/RETURNS/r6.md', '2026-12-14T09:00:00', FUND);
  ok(y.reasons[0] === 'ALREADY_CONSUMED_IDEMPOTENT' && base.read(`CONSUMED/${k}.json`) !== null && base.list('SETTLE').length === 1, `R6 replay heals marker and settles once, got ${y.reasons}`);
}
console.log(`admission-txn-regress: ${pass} passed, ${fail} failed`); if (fail) { console.log(bad.join('\n')); process.exit(1); }
