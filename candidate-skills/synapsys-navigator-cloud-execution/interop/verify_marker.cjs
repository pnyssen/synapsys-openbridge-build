'use strict';
// Cross-language verifier for NCE acceptance markers and D007 release tokens (Ed25519 over canonical JSON).
// Canonical JSON = sorted keys, compact separators, ASCII-only (matches nce_crypto.canonical_json).
const crypto = require('node:crypto');
const SPKI = Buffer.from('302a300506032b6570032100', 'hex');

function canon(v) {
  if (Array.isArray(v)) return '[' + v.map(canon).join(',') + ']';
  if (v && typeof v === 'object') return '{' + Object.keys(v).sort().map(k => canon(k) + ':' + canon(v[k])).join(',') + '}';
  return JSON.stringify(v).replace(/[\u007f-￿]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}
function verifySig(pubHex, body, sigHex) {
  const key = crypto.createPublicKey({ key: Buffer.concat([SPKI, Buffer.from(pubHex, 'hex')]), format: 'der', type: 'spki' });
  try { return crypto.verify(null, Buffer.from(canon(body)), key, Buffer.from(sigHex, 'hex')); } catch { return false; }
}
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const keyId = pubHex => sha(Buffer.from(pubHex, 'hex')).slice(0, 16);

// Same refusal order/reasons as nce_engine.consume_acceptance for the checks that need only the marker + job facts.
function checkAcceptance(marker, job, trust) {
  const t = trust[marker.key_id];
  if (!t || keyId(t.pub) !== marker.key_id || !['INDEPENDENT_ACCEPTOR', 'D009_ACCEPTOR'].includes(t.role) || !verifySig(t.pub, marker.body, marker.sig))
    return 'BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR';
  const b = marker.body;
  if ([job.actor_id, job.claimed_by, ...job.builder_ids].includes(b.acceptor_id)) return 'INDEPENDENCE_VIOLATION';
  if (b.verdict !== 'ACCEPT') return 'VERDICT_' + b.verdict;
  if (b.job_id !== job.job_id || b.receipt_sha256 !== job.receipt_sha) return 'RECEIPT_DIGEST_MISMATCH';
  if (b.return_raw_sha256 !== sha(Buffer.from(job.return_utf8))) return 'RETURN_DIGEST_MISMATCH';
  return 'OK';
}
module.exports = { canon, verifySig, checkAcceptance, keyId };

if (require.main === module) {
  const v = require('./vectors.json');
  let bad = 0;
  for (const c of v.cases) {
    const got = checkAcceptance(c.marker, c.job, v.trust);
    const ok = got === c.expect;
    if (!ok) bad++;
    console.log((ok ? 'PASS ' : 'FAIL ') + c.name + ' -> ' + got);
  }
  for (const c of v.canon) { const ok = canon(c.value) === c.expect; if (!ok) bad++; console.log((ok ? 'PASS ' : 'FAIL ') + 'canon ' + c.name); }
  console.log(bad ? bad + ' FAILED' : 'ALL ' + (v.cases.length + v.canon.length) + ' PASSED');
  process.exit(bad ? 1 : 0);
}
