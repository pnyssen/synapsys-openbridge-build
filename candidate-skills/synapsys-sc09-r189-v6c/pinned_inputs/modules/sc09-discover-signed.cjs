'use strict';
// SC09 v7 delta 2: SIGNED discovery of accepted returns. Replaces author-principal trust (the SharePoint app identity can author any file).
// Marker file ACCEPT_SC09_<A|B>_<hash>.json = {key_id, body:{acceptor_id,criteria_sha256,job_id,receipt_sha256,return_raw_sha256,scope,verdict:'ACCEPT'}, sig}
// signed over canonMarker(body) by a registered D009_ACCEPTOR key. Fail closed when no key is registered. No key material is created here.
const crypto = require('node:crypto');
const { canonMarker, keyId, sha } = require('./successor/acceptance-v5b.cjs');
const SPKI = Buffer.from('302a300506032b6570032100', 'hex');
const HEX = (s, n) => typeof s === 'string' && new RegExp('^[0-9a-f]{' + n + '}$').test(s);
const MK = /^ACCEPT_SC09_([AB])_([a-f0-9]{64})\.json$/;
const RET = /^RETURN_D007_SC09_[A-Za-z0-9_.-]+\.md$/;
const verify = (pub, body, sig) => { try { return HEX(pub, 64) && HEX(sig, 128) && crypto.verify(null, Buffer.from(canonMarker(body)), crypto.createPublicKey({ key: Buffer.concat([SPKI, Buffer.from(pub, 'hex')]), format: 'der', type: 'spki' }), Buffer.from(sig, 'hex')); } catch { return false; } };
async function discoverAcceptedSigned(io, spec, opts) {
  const which = spec && spec.which, count = spec && spec.count;
  if (which !== 'A' && which !== 'B') throw new Error('DISCOVER_WHICH_INVALID');
  if (!Number.isInteger(count) || count < 1 || count > 3) throw new Error('DISCOVER_COUNT_INVALID');
  const trust = opts && opts.trust; if (!trust || typeof trust !== 'object' || !Object.keys(trust).length) throw new Error('DISCOVER_KEYS_NOT_REGISTERED');
  const producers = (opts && opts.producerIds) || [];
  // Only trusted controller-resolved, frozen receipt bindings may define the discovery set.
  const expected = opts && opts.expectedAccepted;
  if (!Array.isArray(expected) || expected.length !== count ||
      expected.some(e => !e || e.which !== which || typeof e.job_id !== 'string' || !e.job_id ||
        !HEX(e.criteria_sha256,64) || !HEX(e.receipt_sha256,64) || !HEX(e.return_raw_sha256,64) ||
        typeof e.scope !== 'string' || !e.scope || !RET.test(e.file || '')) ||
      new Set(expected.map(e=>e.job_id)).size !== count ||
      new Set(expected.map(e=>e.return_raw_sha256)).size !== count)
    throw new Error('DISCOVER_EXPECTED_BINDINGS_REQUIRED');
  const bindings = new Map(expected.map(e=>[e.job_id,e]));
  const names = await io.list('RETURNS'); const skipped = {}; const skip = r => { skipped[r] = (skipped[r] || 0) + 1; }; const good = [];
  for (const n of names.filter(x => MK.test(x) && MK.exec(x)[1] === which)) {
    const hash = MK.exec(n)[2]; let m; try { m = JSON.parse(await io.read('RETURNS/' + n)); } catch { skip('MARKER_CORRUPT'); continue; }
    if (!m || !m.body || !HEX(m.key_id, 16) || !HEX(m.sig, 128)) { skip('SIGNATURE_MISSING'); continue; }
    const t = Object.hasOwn(trust, m.key_id) ? trust[m.key_id] : null;
    if (!t || !HEX(t.pub, 64) || keyId(t.pub) !== m.key_id || t.role !== 'D009_ACCEPTOR' || t.revoked !== false || typeof t.acceptor_id !== 'string' || !t.acceptor_id) { skip('KEY_UNTRUSTED'); continue; }
    if (!verify(t.pub, m.body, m.sig)) { skip('BAD_SIGNATURE'); continue; }
    const b = m.body; if (b.acceptor_id !== t.acceptor_id) { skip('KEY_IDENTITY_MISMATCH'); continue; }
    if (producers.includes(b.acceptor_id)) { skip('INDEPENDENCE_VIOLATION'); continue; }
    if (b.verdict !== 'ACCEPT') { skip('VERDICT_NOT_ACCEPT'); continue; }
    if (b.return_raw_sha256 !== hash) { skip('MARKER_HASH_MISMATCH'); continue; }
    if (Array.isArray(opts.jobIds) && !opts.jobIds.includes(b.job_id)) { skip('JOB_FILTERED'); continue; }
    const binding = bindings.get(b.job_id);
    if (!binding || b.criteria_sha256 !== binding.criteria_sha256 ||
        b.receipt_sha256 !== binding.receipt_sha256 || b.return_raw_sha256 !== binding.return_raw_sha256 ||
        b.scope !== binding.scope) { skip('EXPECTED_BINDING_MISMATCH'); continue; }
    const cands = names.filter(x => RET.test(x)); let file = null, text = null, amb = 0;
    for (const c of cands) { let tx; try { tx = await io.read('RETURNS/' + c); } catch { continue; } if (sha(Buffer.from(tx, 'utf8')) === hash) { amb++; file = c; text = tx; } }
    if (amb === 0) { skip('RETURN_FILE_MISSING_OR_CHANGED'); continue; } if (amb > 1) { skip('RETURN_FILE_AMBIGUOUS'); continue; }
    if (file !== binding.file) { skip('RETURN_PATH_MISMATCH'); continue; }
    const t0 = typeof io.created === 'function' ? Date.parse(await io.created('RETURNS/' + n)) || 0 : 0;
    good.push({ hash, file, text, t: t0, job: b.job_id, acceptor: b.acceptor_id });
  }
  good.sort((x, y) => y.t - x.t || (x.hash < y.hash ? -1 : x.hash > y.hash ? 1 : 0));
  if (good.length !== count || new Set(good.map(p=>p.job)).size !== count || new Set(good.map(p=>p.hash)).size !== count) throw new Error('DISCOVER_EXPECTED_SET_INCOMPLETE');
  const picked = good;
  const text = picked.map(p => '[accepted return ' + p.hash + ']\n' + p.text).join('\n\n');
  return { text, sha256: sha(Buffer.from(text, 'utf8')), sources: picked.map(p => ({ hash: p.hash, file: p.file, job: p.job, acceptor: p.acceptor })), considered: names.filter(x => MK.test(x) && MK.exec(x)[1] === which).length, skipped };
}
module.exports = { discoverAcceptedSigned };
