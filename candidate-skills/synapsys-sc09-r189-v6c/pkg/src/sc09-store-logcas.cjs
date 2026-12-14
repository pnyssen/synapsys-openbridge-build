'use strict';
// Existing SC-09 log CAS store, corrected for the _sc09_attempt wire contract (R189 v6). Same namespace and vNNNN file grammar; no replacement writes.
// Wire: stored record = canonical JSON of {v,prev_sha256,body} OR exactly those keys in that order plus a trailing lowercase 64-hex _sc09_attempt
// (added by sc09-reconcile.cjs on LEDGER/CLAIMS writes). prev_sha256 of the next record is the hash of the ACTUAL stored wire (tagged or not).
const crypto = require('node:crypto');
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const pad = n => String(n).padStart(4, '0');
const NAME = /^[A-Za-z0-9_]+$/;
const HEX64 = /^[0-9a-f]{64}$/;
// Reject duplicate object keys anywhere in the raw text (JSON.parse silently keeps the last one).
function noDuplicateKeys(text) {
  let i = 0; const bad = () => { throw Error('STORE_CORRUPT'); };
  const ws = () => { while (i < text.length && ' \t\r\n'.includes(text[i])) i++; };
  const str = () => { if (text[i] !== '"') bad(); const s = i++; while (text[i] !== '"') { if (i >= text.length) bad(); if (text[i] === '\\') i++; i++; } i++; return JSON.parse(text.slice(s, i)); };
  const val = () => { ws(); const c = text[i];
    if (c === '{') { i++; const seen = new Set(); ws(); if (text[i] === '}') { i++; return; }
      for (;;) { ws(); const k = str(); if (seen.has(k)) bad(); seen.add(k); ws(); if (text[i++] !== ':') bad(); val(); ws(); if (text[i] === ',') { i++; continue; } if (text[i++] === '}') return; bad(); } }
    if (c === '[') { i++; ws(); if (text[i] === ']') { i++; return; } for (;;) { val(); ws(); if (text[i] === ',') { i++; continue; } if (text[i++] === ']') return; bad(); } }
    if (c === '"') { str(); return; }
    const m = /^(-?\d+(\.\d+)?([eE][+-]?\d+)?|true|false|null)/.exec(text.slice(i)); if (!m) bad(); i += m[0].length; };
  val(); ws(); if (i !== text.length) bad();
}
// Strict canonical decode. Returns {logical:{v,prev_sha256,body}, attempt:string|null}.
function decodeRecord(raw) {
  if (typeof raw !== 'string') throw Error('STORE_CORRUPT');
  noDuplicateKeys(raw);
  let o; try { o = JSON.parse(raw); } catch { throw Error('STORE_CORRUPT'); }
  if (!o || typeof o !== 'object' || Array.isArray(o)) throw Error('STORE_CORRUPT');
  const keys = Object.keys(o).join(',');
  const tagged = keys === 'v,prev_sha256,body,_sc09_attempt';
  if (!tagged && keys !== 'v,prev_sha256,body') throw Error('STORE_CORRUPT'); // unknown/missing/reordered keys
  if (!Number.isSafeInteger(o.v) || o.v < 1 || typeof o.body !== 'string') throw Error('STORE_CORRUPT');
  if (!(o.prev_sha256 === null || (typeof o.prev_sha256 === 'string' && HEX64.test(o.prev_sha256)))) throw Error('STORE_CORRUPT');
  if (tagged && !(typeof o._sc09_attempt === 'string' && HEX64.test(o._sc09_attempt))) throw Error('STORE_CORRUPT');
  const logical = { v: o.v, prev_sha256: o.prev_sha256, body: o.body };
  if (JSON.stringify(tagged ? { ...logical, _sc09_attempt: o._sc09_attempt } : logical) !== raw) throw Error('STORE_CORRUPT'); // canonical bytes only
  return { logical, attempt: tagged ? o._sc09_attempt : null };
}
function createLogStore(io, dir, opts) {
  const requireMarker = !(opts && opts.requireAttemptMarker === false);
  const file = (name, n) => dir + '/' + name + '__v' + pad(n) + '.json';
  async function chain(name) {
    if (!NAME.test(name)) throw Error('STORE_NAME');
    const listing = await io.list(dir);
    if (!Array.isArray(listing) || listing.some(f => typeof f !== 'string')) throw Error('STORE_LIST_UNKNOWN');
    const prefix = name + '__v', rx = new RegExp('^' + name + '__v([0-9]{4})\\.json$');
    const relevant = listing.filter(f => f.startsWith(prefix));
    const ns = relevant.map(f => { const m = rx.exec(f); if (!m) throw Error('STORE_CORRUPT'); return Number(m[1]); }).sort((a, b) => a - b);
    let prev = null, last = null;
    for (let i = 0; i < ns.length; i++) {
      if (ns[i] !== i + 1) throw Error('STORE_CORRUPT');
      const raw = await io.read(file(name, i + 1));
      const d = decodeRecord(raw);
      if (d.logical.v !== i + 1 || d.logical.prev_sha256 !== prev) throw Error('STORE_CORRUPT');
      prev = sha(raw); last = d.logical; // predecessor hash covers the actual stored (tagged) wire
    }
    return { n: ns.length, prev, last };
  }
  async function get(name) { const x = await chain(name); return x.n ? { body: x.last.body, ver: 'v' + pad(x.n) } : null; }
  async function put(name, body, expectedVer) {
    if (typeof body !== 'string') throw Error('STORE_BODY');
    const x = await chain(name);
    if (expectedVer === null ? x.n !== 0 : typeof expectedVer !== 'string' || !/^v[0-9]{4}$/.test(expectedVer) || x.n === 0 || expectedVer !== 'v' + pad(x.n)) return 'conflict';
    if (x.n >= 9999) throw Error('STORE_VERSION_EXHAUSTED');
    const p = file(name, x.n + 1), intended = { v: x.n + 1, prev_sha256: x.prev, body }, wire = JSON.stringify(intended);
    // io.createOnly is the existing reconciliation port: ambiguous outcomes never permit a fresh POST here (one POST per write).
    const r = await io.createOnly(p, wire);
    if (r === 'exists') return 'conflict';
    if (r !== 'ok') throw Error('STORE_UNKNOWN');
    // Independent readback of the exact stored bytes: strict decode, valid attempt marker, logical record equals the intended record.
    let d; try { d = decodeRecord(await io.read(p)); } catch { throw Error('STORE_WRITE_READBACK_MISMATCH'); }
    if (requireMarker && d.attempt === null) throw Error('STORE_WRITE_READBACK_MISMATCH');
    if (d.logical.v !== intended.v || d.logical.prev_sha256 !== intended.prev_sha256 || d.logical.body !== intended.body) throw Error('STORE_WRITE_READBACK_MISMATCH');
    return 'ok';
  }
  return { get, put };
}
module.exports = { createLogStore, decodeRecord, noDuplicateKeys, sha };
