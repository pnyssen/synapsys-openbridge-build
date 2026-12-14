'use strict';
// SC09 task266 candidate: create-once, read-only reconciliation; no provider call.
// Only fresh released epochs; executionId is supplied by native runtime, never body.
const crypto = require('node:crypto');
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
function createReconciler({post, read, sleep, executionId}) {
  if (typeof executionId !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(executionId)) throw Error('NATIVE_EXECUTION_ID_REQUIRED');
  let ordinal = 0;
  async function readBounded(path) {
    for (let n = 0; n < 3; n++) {
      let r;
      try { r = await read(path); } catch { r = {status: 0}; }
      if (r && r.status === 200 && typeof r.text === 'string') return r.text;
      if (!r || ![0,404,429,502,503,504].includes(r.status)) throw Error('IO_READBACK_REFUSED');
      if (n < 2) await sleep([250,1000][n]);
    }
    throw Error('IO_CREATE_OUTCOME_UNRESOLVED');
  }
  return async function createOnly(path, content) {
    if (typeof content !== 'string') throw Error('IO_CONTENT_INVALID');
    if (!/^(LEDGER|CLAIMS|RETURNS)\/[A-Za-z0-9_.-]+$/.test(path) || path.includes('..')) throw Error('IO_SCOPE_INVALID');
    const tagged = !path.startsWith('RETURNS/');
    const attempt = sha(JSON.stringify([executionId, ++ordinal, path, sha(content)]));
    let wire = content;
    if (tagged) {
      let obj; try { obj = JSON.parse(content); } catch { throw Error('IO_CONTENT_INVALID'); }
      if (!obj || Array.isArray(obj) || typeof obj !== 'object' || Object.hasOwn(obj,'_sc09_attempt')) throw Error('IO_CONTENT_INVALID');
      wire = JSON.stringify({...obj,_sc09_attempt:attempt});
    }
    let r;
    try { r = await post(path, wire); } catch { r = {status:0}; }
    const status = r?.status;
    const ok = Number.isInteger(status) && status >= 200 && status < 300;
    // Unknown response must never cause another POST. 401/403 or arbitrary 4xx fail closed.
    if (!ok && ![0,408,409,412,429,500,502,503,504].includes(status)) throw Error('IO_CREATE_REFUSED');
    const stored = await readBounded(path);
    if (!tagged) {
      if (stored !== wire) throw Error('IO_RETURN_CONTENT_MISMATCH');
      // An identical immutable return is reusable evidence, not proof of authorship.
      return ok ? 'ok' : 'exists';
    }
    let actual; try { actual = JSON.parse(stored); } catch { throw Error('IO_READBACK_MALFORMED'); }
    if (!actual || typeof actual !== 'object' || Array.isArray(actual)) throw Error('IO_READBACK_MALFORMED');
    if (actual._sc09_attempt === attempt) {
      if (stored !== wire) throw Error('IO_ATTEMPT_CONTENT_MISMATCH');
      return 'ok';
    }
    if (ok) throw Error('IO_CREATE_SUCCESS_READBACK_CONFLICT');
    // Only treat well-formed, different attempt identities as competing winners.
    // Unmarked legacy data is deliberately unresolved, never silently migrated.
    if (typeof actual._sc09_attempt !== 'string' || !/^[a-f0-9]{64}$/.test(actual._sc09_attempt)) throw Error('IO_UNBOUND_WINNER');
    return 'exists';
  };
}
module.exports={createReconciler};
