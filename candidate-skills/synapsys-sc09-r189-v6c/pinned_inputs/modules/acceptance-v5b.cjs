'use strict';
// Candidate replacement for the acceptance-only boundary of PR78 interop/verify_marker.cjs.
// All job, trust and criterion observations must come from trusted runtime custody.
// Pure check only: caller must perform atomic acceptance/consumption on existing ledger.
const crypto = require('node:crypto');
const SPKI = Buffer.from('302a300506032b6570032100', 'hex');
const hex = (s,n) => typeof s === 'string' && new RegExp('^[0-9a-f]{'+n+'}$').test(s);
const str = s => typeof s === 'string' && s.length > 0;
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const keyId = pub => sha(Buffer.from(pub,'hex')).slice(0,16);
const fields = ['acceptor_id','criteria_sha256','job_id','receipt_sha256','return_raw_sha256','scope','verdict'];
// Marker schema contains only string values. Avoid unsound generic Python/JS number and key-order parity claims.
function canonMarker(b) {
  if (!b || typeof b !== 'object' || Array.isArray(b) || Object.keys(b).sort().join('|') !== fields.join('|') || !fields.every(k => str(b[k]))) throw Error('MARKER_SCHEMA');
  const esc = v => JSON.stringify(v).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
  return '{'+fields.map(k=>esc(k)+':'+esc(b[k])).join(',')+'}';
}
function verifySig(pub,body,sig) {
  try { if(!hex(pub,64)||!hex(sig,128)) return false;
    return crypto.verify(null,Buffer.from(canonMarker(body)),crypto.createPublicKey({key:Buffer.concat([SPKI,Buffer.from(pub,'hex')]),format:'der',type:'spki'}),Buffer.from(sig,'hex'));
  } catch {return false;}
}
function checkAcceptance(marker,job,trust) {
  try {
    if (!marker || !job || !trust || !hex(marker.key_id,16)) return 'INVALID_INPUT';
    const b=marker.body; canonMarker(b);
    if (![b.criteria_sha256,b.receipt_sha256,b.return_raw_sha256].every(x=>hex(x,64))) return 'MARKER_SCHEMA';
    const t=Object.hasOwn(trust,marker.key_id)?trust[marker.key_id]:null;
    if(!t || !hex(t.pub,64)||keyId(t.pub)!==marker.key_id||t.role!=='D009_ACCEPTOR'||t.revoked!==false||!verifySig(t.pub,b,marker.sig)) return 'BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR';
    if(!str(t.acceptor_id)||t.acceptor_id!==b.acceptor_id) return 'KEY_IDENTITY_MISMATCH';
    if(job.state!=='AWAITING_ACCEPTANCE') return 'JOB_STATE_NOT_ACCEPTABLE';
    if(!str(job.actor_id)||!str(job.claimed_by)||!Array.isArray(job.builder_ids)||!job.builder_ids.every(str)) return 'PRODUCER_IDENTITY_UNRESOLVED';
    if([job.actor_id,job.claimed_by,...job.builder_ids].includes(t.acceptor_id)) return 'INDEPENDENCE_VIOLATION';
    if(b.verdict!=='ACCEPT') return 'VERDICT_NOT_ACCEPT';
    if(b.scope!=='bounded_routine'||job.acceptance_scope!==b.scope) return 'SCOPE_MISMATCH';
    if(!str(job.job_id)||b.job_id!==job.job_id||!hex(job.receipt_sha,64)||b.receipt_sha256!==job.receipt_sha) return 'RECEIPT_DIGEST_MISMATCH';
    if(!Buffer.isBuffer(job.return_bytes)||b.return_raw_sha256!==sha(job.return_bytes)) return 'RETURN_DIGEST_MISMATCH';
    if(!Buffer.isBuffer(job.criteria_bytes)||b.criteria_sha256!==sha(job.criteria_bytes)||!Number.isFinite(job.criteria_registered_at)||!Number.isFinite(job.effect_started_at)||job.criteria_registered_at>=job.effect_started_at) return 'CRITERIA_NOT_PRE_REGISTERED_OR_MISMATCH';
    return 'OK';
  } catch {return 'INVALID_INPUT';}
}
module.exports={checkAcceptance,canonMarker,keyId,sha};
