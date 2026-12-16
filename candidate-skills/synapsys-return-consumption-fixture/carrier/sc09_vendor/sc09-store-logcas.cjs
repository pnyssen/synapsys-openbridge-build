'use strict';
// Log-structured CAS store for the SC-09 ledger on a create-only file primitive (OFFLINE candidate).
// Contract consumed by sc09-ledger_v5.cjs: get(name)->{body,ver}|null ; put(name,body,expectedVer)->'ok'|'conflict' (expectedVer===null means create-only).
// Why: the SharePoint tools offer ONE atomic primitive (create-only, conflictBehavior=fail). sp_replace_existing is check-then-write (not atomic) and is path-allowlisted, so it is NOT used.
// Version N+1 is a new file <name>__vNNNN.json; creating it fails if it exists. Every file carries prev_sha256 of the previous file's bytes (hash chain); a gap or a broken chain throws STORE_CORRUPT.
const crypto = require('node:crypto');
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const pad = n => String(n).padStart(4, '0');
const NAME = /^[A-Za-z0-9_]+$/;
function createLogStore(io, dir) {
  const file = (name, n) => `${dir}/${name}__v${pad(n)}.json`;
  async function versions(name) {
    if (!NAME.test(name)) throw new Error('STORE_NAME');
    const rx = new RegExp('^' + name + '__v(\\d{4})\\.json$');
    const ns = (await io.list(dir)).map(f => rx.exec(f)).filter(Boolean).map(m => Number(m[1])).sort((a, b) => a - b);
    for (let i = 0; i < ns.length; i++) if (ns[i] !== i + 1) throw new Error('STORE_CORRUPT'); // gap or duplicate: refuse, never guess
    return ns.length;
  }
  async function get(name) {
    const n = await versions(name); if (n === 0) return null;
    let prev = null, last = null;
    for (let i = 1; i <= n; i++) { // verify the whole chain on every read: bounded (one fixture run is a handful of versions)
      const raw = await io.read(file(name, i)); let o; try { o = JSON.parse(raw); } catch { throw new Error('STORE_CORRUPT'); }
      if (o.v !== i || o.prev_sha256 !== prev || typeof o.body !== 'string') throw new Error('STORE_CORRUPT');
      prev = sha(raw); last = o;
    }
    return { body: last.body, ver: 'v' + pad(n) };
  }
  async function put(name, body, expectedVer) {
    const n = await versions(name);
    let next, prev = null;
    if (expectedVer === null) { if (n !== 0) return 'conflict'; next = 1; }
    else { if (typeof expectedVer !== 'string' || !/^v\d{4}$/.test(expectedVer) || Number(expectedVer.slice(1)) !== n) return 'conflict'; next = n + 1; prev = sha(await io.read(file(name, n))); }
    const content = JSON.stringify({ v: next, prev_sha256: prev, body });
    const r = await io.createOnly(file(name, next), content); // the single atomic step
    if (r === 'ok') return 'ok'; if (r === 'exists') return 'conflict'; throw new Error('STORE_UNKNOWN');
  }
  return { get, put };
}
module.exports = { createLogStore, sha };
