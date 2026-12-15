'use strict';
// Portable admission transaction (JS twin of _claim/_fenced/reserve/release_unused/_commit/_finish/_replay in d009_consume_strict.py).
// Needs ONLY a create-only store: io = { create(path, Buffer)->bool (false if exists), read(path)->Buffer|null, list(dir)->string[] }.
// No flock, no rename, no overwrite: it binds to a filesystem (fsStore), to SharePoint create-only files, or to the SC-09 log-CAS store.
// Aggregate reservation is serialised by exclusive slot creation (WINDOW/<funding>/<n>), not by a lock: slot n is created only when slots 1..n-1 exist, so the sum it reads is stable.
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const core = require('./admission-core.cjs');
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const J = o => Buffer.from(JSON.stringify(sortKeys(o)));
function sortKeys(o) { if (Array.isArray(o)) return o.map(sortKeys); if (o && typeof o === 'object') { const r = {}; Object.keys(o).sort().forEach(k => r[k] = sortKeys(o[k])); return r; } return o; }
const rd = (io, p) => { const b = io.read(p); return b === null ? null : JSON.parse(b.toString()); };
const ms = s => Date.parse(s);
const res = (grade, why, extra) => Object.assign({ grade, reasons: why, consumable_as_accepted: grade === 'SIGNED_INDEPENDENT' }, extra || {});

function fsStore(root) {
  return {
    create(p, buf) { const f = path.join(root, p); fs.mkdirSync(path.dirname(f), { recursive: true }); try { fs.writeFileSync(f, buf, { flag: 'wx' }); return true; } catch (e) { if (e.code === 'EEXIST') return false; throw e; } },
    read(p) { try { return fs.readFileSync(path.join(root, p)); } catch (e) { if (e.code === 'ENOENT') return null; throw e; } },
    list(d) { try { return fs.readdirSync(path.join(root, d)); } catch (e) { if (e.code === 'ENOENT') return []; throw e; } },
  };
}
function memStore() {
  const m = new Map();
  return { m, create(p, b) { if (m.has(p)) return false; m.set(p, Buffer.from(b)); return true; }, read(p) { return m.has(p) ? m.get(p) : null; },
    list(d) { const pre = d.replace(/\/$/, '') + '/'; const s = new Set(); for (const k of m.keys()) if (k.startsWith(pre)) s.add(k.slice(pre.length).split('/')[0]); return [...s]; } };
}

function gens(io, ck) { return io.list('CLAIMS').filter(f => f.startsWith(ck + '.g') && f.endsWith('.json')).map(f => parseInt(f.slice(ck.length + 2, -5), 10)).filter(Number.isInteger).sort((a, b) => a - b); }
function claim(io, ck, me, nowIso) {
  for (let i = 0; i < 8; i++) {
    const g = gens(io, ck);
    if (!g.length) { if (io.create(`CLAIMS/${ck}.g1.json`, J(me))) return 1; continue; }
    const top = g[g.length - 1]; const cur = rd(io, `CLAIMS/${ck}.g${top}.json`);
    if (cur.holder === me.holder && cur.token === me.token) return top;
    if (ms(cur.expires_utc) > ms(nowIso)) return null;
    // Generation-conditioned commit on a create-only store: the holder of generation g commits by exclusively creating END/<ck>.g<g>;
    // a takeover must first exclusively create the SAME key as SUPERSEDED. Exactly one of the two wins, so a stale holder can never commit after takeover.
    if (!io.create(`END/${ck}.g${top}.json`, J({ kind: 'SUPERSEDED', by: me.holder }))) {
      const e = rd(io, `END/${ck}.g${top}.json`);
      if (e && e.kind === 'CONSUMED') return null;      // the holder committed first: no takeover, caller replays
      if (e && e.kind === 'RELEASED') return null;      // zero-attempt release sealed this generation: terminal, no takeover
    }
    if (io.create(`CLAIMS/${ck}.g${top + 1}.json`, J(me))) return top + 1;
  }
  return null;
}
const fenced = (io, ck, gen) => { const g = gens(io, ck); return g.length > 0 && g[g.length - 1] === gen; };

function reserve(io, a, ck, fund) {
  const fid = a.funding_id, capS = a.cost_cap.usd;
  const wdir = 'WINDOW/' + sha(Buffer.from(fid)).slice(0, 24);
  // idempotent: my job already holds a slot in this window
  const slots = () => io.list(wdir).map(Number).filter(Number.isInteger).sort((x, y) => x - y);
  if (io.read(`RELEASE/${ck}.json`) !== null) return 'RESERVATION_RELEASED';   // terminally released: its capacity may already belong to another job
  for (const n of slots()) { const r = rd(io, `${wdir}/${n}`); if (r.job === ck && r.ok) return (r.funding_id === fid && r.cap === capS) ? 'RESERVED' : 'RESERVATION_DIVERGENCE'; }   // a refused attempt leaves no reservation (as in the reference)
  for (let tries = 0; tries < 64; tries++) {
    const s = slots(); const n = (s.length ? s[s.length - 1] : 0) + 1;
    let used = 0n;
    for (const k of s) {
      const r = rd(io, `${wdir}/${k}`); if (!r.ok || r.released_marker) continue;
      if (io.read(`RELEASE/${r.job}.json`) !== null) continue;
      const st = rd(io, `SETTLE/${r.job}.json`);
      used += st ? moneyBig(st.cost_usd) : moneyBig(r.cap);
    }
    const ok = core.aggregateOk(bigStr(used), capS, fund.window_usd);
    if (io.create(`${wdir}/${n}`, J({ job: ck, funding_id: fid, cap: capS, ok }))) return ok ? 'RESERVED' : 'AGGREGATE_CAP_EXCEEDED';
    // lost the slot race: re-read, the sum may have changed
    for (const k of slots()) { const r = rd(io, `${wdir}/${k}`); if (r.job === ck && r.ok) return 'RESERVED'; }
  }
  return 'AGGREGATE_CAP_EXCEEDED';
}
function moneyBig(x) { const s = String(x); const [i, f = ''] = s.split('.'); return BigInt(i) * 10n ** 18n + BigInt((f + '0'.repeat(18)).slice(0, 18)); }
function bigStr(v) { const i = v / 10n ** 18n, f = (v % 10n ** 18n).toString().padStart(18, '0'); return `${i}.${f}`; }

// release only on proven zero provider attempts after lease expiry; otherwise mark uncertain and keep the cap counted
function releaseUnused(io, ck, nowIso, leaseExpires, attempts) {
  if (consumedRec(io, ck) !== null || ms(leaseExpires) > ms(nowIso)) return false;
  if (attempts !== 0) { io.create(`UNCERTAIN/${ck}.json`, J({ attempts })); return false; }
  if (io.read(`SETTLE/${ck}.json`) !== null) return false;
  // Seal the current generation with the SAME exclusive key a commit needs (END/<ck>.g<gen>): exactly one of {commit, release} wins.
  // With no claim yet, plant an expired tombstone generation so a later commit cannot start at an unsealed g1.
  let g = gens(io, ck);
  if (!g.length) { io.create(`CLAIMS/${ck}.g1.json`, J({ holder: 'RELEASED', token: 'RELEASED', expires_utc: '1970-01-01T00:00:00Z' })); g = gens(io, ck); }
  const top = g[g.length - 1];
  if (!io.create(`END/${ck}.g${top}.json`, J({ kind: 'RELEASED' }))) {
    const e = rd(io, `END/${ck}.g${top}.json`);
    if (!e || e.kind !== 'RELEASED') return false;     // CONSUMED or SUPERSEDED by a live takeover: not releasable now
  }
  if (consumedRec(io, ck) !== null) return false;
  io.create(`RELEASE/${ck}.json`, J({ released: true })); return true;
}

// Canonical full relative path (e.g. 'WO-A/RETURNS/return.md'); never the basename, so identical names under different Work Objects cannot alias.
function canonReturn(name) {
  if (typeof name !== 'string' || !name || name.includes('\0') || name.includes('\\') || name.startsWith('/')) return null;
  const seg = name.split('/'); if (seg.some(x => x === '' || x === '.' || x === '..')) return null;
  return seg.join('/');
}
const retKey = c => 'RETURNS/' + encodeURIComponent(c);   // injective: '/' -> %2F, '%' -> %25
// the committed record is the END record of whichever generation won; CONSUMED/<ck>.json is only a derived marker
function consumedRec(io, ck) {
  for (const g of gens(io, ck)) { const e = rd(io, `END/${ck}.g${g}.json`); if (e && e.kind === 'CONSUMED') return e.rec; }
  return null;
}
function fileReturn(io, name, data) {
  const c = canonReturn(name); if (c === null) return 'INVALID_PATH';
  const p = retKey(c);
  if (io.create(p, data)) return 'FILED';
  return Buffer.compare(io.read(p), data) === 0 ? 'ALREADY_FILED_IDENTICAL' : 'CONFLICT_REFUSED';
}
function costOf(text) { const l = text.split('\n').find(x => x.startsWith('cost_usd:')); return l.split(':').slice(1).join(':').trim(); }

function finish(io, ck, rec, name, text, firstFiling) {
  const want = { cost_usd: rec.cost_usd, return_sha256: rec.return_sha256 };
  io.create(`SETTLE/${ck}.json`, J(want));
  if (JSON.stringify(rd(io, `SETTLE/${ck}.json`)) !== JSON.stringify(sortKeys(want))) return res('REJECTED', ['SETTLEMENT_DIVERGENCE']);
  const st = fileReturn(io, name, Buffer.from(text));
  if (st === 'INVALID_PATH') return res('REJECTED', ['INVALID_RETURN_PATH']);
  if (st === 'CONFLICT_REFUSED') { io.create(`QUARANTINE/${ck}.json`, J({ reason: 'RETURN_FILE_CONFLICT_POST_COMMIT', committed_return_sha256: rec.return_sha256, name: canonReturn(name) })); return res('REJECTED', ['RETURN_FILE_CONFLICT_POST_COMMIT']); }
  return res('SIGNED_INDEPENDENT', [], { filing: firstFiling || st });
}
function replay(io, ck, rec, name, text) {
  const prev = consumedRec(io, ck);
  io.create(`CONSUMED/${ck}.json`, J(prev));   // heal the derived marker after a crash between END and marker
  if (prev.return_sha256 !== rec.return_sha256) return res('REJECTED', ['ALREADY_CONSUMED_CONFLICT']);
  const f = finish(io, ck, prev, name, text);
  if (f.grade !== 'SIGNED_INDEPENDENT') return f;
  return res('REJECTED', ['ALREADY_CONSUMED_IDEMPOTENT']);
}
// a = trusted assignment, lease = {holder,token,expires_utc}, r = verified result ({position}); inputs are those verify_strict has already authenticated
function commit(io, a, ck, lease, r, text, name, nowIso, fund, hooks) {
  hooks = hooks || {};
  const rh = sha(Buffer.from(text)), cost = costOf(text);
  const rec = { return_sha256: rh, packet_sha256: a.packet_sha256, holder: lease.holder, cost_usd: cost, position: r.position };
  const cn = canonReturn(name); if (cn === null) return res('REJECTED', ['INVALID_RETURN_PATH']);
  if (consumedRec(io, ck) !== null) return replay(io, ck, rec, name, text);
  if (io.read(`RELEASE/${ck}.json`) !== null) return res('REJECTED', ['RESERVATION_RELEASED']);
  const rp = retKey(cn); const ex = io.read(rp);
  if (ex !== null && Buffer.compare(ex, Buffer.from(text)) !== 0) return res('REJECTED', ['RETURN_FILE_CONFLICT']);
  const gen = claim(io, ck, { holder: lease.holder, token: lease.token, expires_utc: lease.expires_utc }, nowIso);
  if (gen === null) { return consumedRec(io, ck) !== null ? replay(io, ck, rec, name, text) : res('REJECTED', ['CLAIM_HELD_BY_OTHER']); }
  const rr = reserve(io, a, ck, fund); if (rr !== 'RESERVED') return res('REJECTED', [rr]);
  const sx = rd(io, `SETTLE/${ck}.json`);
  if (sx && JSON.stringify(sx) !== JSON.stringify(sortKeys({ cost_usd: cost, return_sha256: rh }))) return res('REJECTED', ['SETTLEMENT_DIVERGENCE']);
  if (!fenced(io, ck, gen)) return res('REJECTED', ['CLAIM_FENCED']);
  if (hooks.beforeFile) hooks.beforeFile(io);
  const st = fileReturn(io, name, Buffer.from(text));
  if (st === 'CONFLICT_REFUSED') return res('REJECTED', ['RETURN_FILE_CONFLICT']);   // reservation KEPT
  if (st === 'INVALID_PATH') return res('REJECTED', ['INVALID_RETURN_PATH']);
  if (hooks.beforeCommit) hooks.beforeCommit(io);
  if (!fenced(io, ck, gen)) return res('REJECTED', ['CLAIM_FENCED']);
  // single atomic commit point, conditioned on my generation: loses to a takeover that already sealed this generation
  if (!io.create(`END/${ck}.g${gen}.json`, J({ kind: 'CONSUMED', rec }))) {
    return consumedRec(io, ck) !== null ? replay(io, ck, rec, name, text) : res('REJECTED', ['CLAIM_FENCED']);
  }
  io.create(`CONSUMED/${ck}.json`, J(rec));   // derived marker only
  return finish(io, ck, rec, name, text, st);
}
module.exports = { canonReturn, retKey, consumedRec, fsStore, memStore, claim, fenced, reserve, releaseUnused, commit, replay, finish, fileReturn, gens };
