// Registered assurance-scope admission (replaces the three hardcoded tuples in live Core node d009-eq-5).
// Pure, offline, dependency-free except node:crypto. Shaped so a Code node can host admit() and verifyManifest()
// with I/O injected (fetchBytes, store). It authenticates nothing itself and never weakens the existing
// state/hash/controller-return checks: it only replaces "is this separate assurance return allowed?".
'use strict';
const crypto = require('crypto');
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');
const canon = (o) => JSON.stringify(sortKeys(o));
function sortKeys(o){ if(Array.isArray(o)) return o.map(sortKeys); if(o&&typeof o==='object'){const r={};for(const k of Object.keys(o).sort())r[k]=sortKeys(o[k]);return r;} return o; }
const RET_RE = /^RETURN_D009_[A-Z0-9_]+_V[0-9]+$/;
const HEX = /^[0-9a-f]{64}$/;
const WO_RE = /^WO-[A-Z0-9][A-Z0-9-]{4,}$/;
const H = '05_AI_RETURNS_HASHED/';

// ---- self-hash for records and manifests (hash over canonical JSON with the self field blanked)
function selfHash(obj, field){ const c = JSON.parse(JSON.stringify(obj)); c[field] = ''; return sha(Buffer.from(canon(c))); }
function seal(obj, field){ const c = JSON.parse(JSON.stringify(obj)); c[field] = selfHash(c, field); return c; }

function safePath(p){ return typeof p==='string' && p.length>0 && !p.includes('..') && !p.includes('\\') && !p.startsWith('/') && !/[\u0000-\u001f]/.test(p); }

// ---- multipart evidence: exact hash-bound manifest
// manifest = {manifest_id, work_object_id, members:[{path,bytes,sha256}], manifest_sha256}
function verifyManifest(m, opts, fetchBytes){
  const o = Object.assign({maxMembers:40, allowedRoots:[], }, opts||{});
  if(!m || typeof m!=='object') return {ok:false, code:'MANIFEST_INVALID'};
  if(!WO_RE.test(m.work_object_id||'')) return {ok:false, code:'MANIFEST_WO_INVALID'};
  if(!Array.isArray(m.members) || m.members.length<1 || m.members.length>o.maxMembers) return {ok:false, code:'MANIFEST_MEMBER_COUNT'};
  if(!HEX.test(m.manifest_sha256||'') || selfHash(m,'manifest_sha256')!==m.manifest_sha256) return {ok:false, code:'MANIFEST_SELF_HASH_MISMATCH'};
  const seen = new Set();
  for(const mem of m.members){
    if(!mem || !safePath(mem.path) || !HEX.test(mem.sha256||'') || !Number.isInteger(mem.bytes) || mem.bytes<0) return {ok:false, code:'MANIFEST_MEMBER_INVALID', path:mem&&mem.path};
    if(seen.has(mem.path)) return {ok:false, code:'MANIFEST_DUPLICATE_MEMBER', path:mem.path};
    seen.add(mem.path);
    const inRoot = o.allowedRoots.some(r=>mem.path.startsWith(r));
    if(!inRoot) return {ok:false, code:'MANIFEST_MEMBER_OUT_OF_ROOT', path:mem.path};
    const b = fetchBytes(mem.path);
    if(!b) return {ok:false, code:'MANIFEST_MEMBER_MISSING', path:mem.path};
    if(b.length!==mem.bytes) return {ok:false, code:'MANIFEST_MEMBER_BYTES_MISMATCH', path:mem.path};
    if(sha(b)!==mem.sha256) return {ok:false, code:'MANIFEST_MEMBER_HASH_MISMATCH', path:mem.path};
  }
  return {ok:true, code:'MANIFEST_OK', members:m.members.length};
}

// ---- registered scope record (privileged object; created only by the release authority, never by this lane)
// rec = {scope_id, context, work_object_id, state_revision, state_sha256, controller_expected_return,
//        assurance_expected_return, manifest_sha256, route:'EXECUTABLE'|'STATIC', reviewer_ids:[...],
//        status:'ACTIVE'|'REVOKED'|'CONSUMED', not_before, expires_at, max_claims:1, registrar_ref, record_sha256}
function checkRecord(rec, cfg, now){
  if(!rec) return {ok:false, code:'SCOPE_UNREGISTERED'};
  if(!HEX.test(rec.record_sha256||'') || selfHash(rec,'record_sha256')!==rec.record_sha256) return {ok:false, code:'SCOPE_RECORD_TAMPERED'};
  if(!(cfg.registrars||[]).includes(rec.registrar_ref)) return {ok:false, code:'SCOPE_REGISTRAR_UNAUTHORISED'};
  if(rec.status!=='ACTIVE') return {ok:false, code:'SCOPE_NOT_ACTIVE:'+rec.status};
  if(Date.parse(rec.not_before)>now) return {ok:false, code:'SCOPE_NOT_YET_VALID'};
  if(!(Date.parse(rec.expires_at)>now)) return {ok:false, code:'SCOPE_AUTHORITY_EXPIRED'};
  if(rec.max_claims!==1) return {ok:false, code:'SCOPE_MAX_CLAIMS_INVALID'};
  if(rec.route!=='EXECUTABLE' && rec.route!=='STATIC') return {ok:false, code:'SCOPE_ROUTE_INVALID'};
  return {ok:true};
}

// ---- admission. Input p is the same packet the Caller/Core already validate; ctx is injected state.
// ctx = {registry:[rec], claims:{claim_key:{packet_sha256,state}}, now, cfg:{registrars,contexts}, stateExpectedReturn,
//        stateRawHash, evidenceRawHash, fetchBytes, readManifest(path)->object|null, reviewer}
function admit(p, ctx){
  const r = (ok, code, extra) => Object.assign({ok, code}, extra||{});
  // 0. unchanged pre-conditions (Core d009-eq-2/5 keep these): grammar, state binding, controller return
  if(!WO_RE.test(p.work_object_id||'')) return r(false,'WORK_OBJECT_ID_INVALID');
  if(!RET_RE.test(p.expected_return||'')) return r(false,'EXPECTED_RETURN_INVALID');
  if(!HEX.test(p.state_sha256||'') || p.state_sha256!==ctx.stateRawHash) return r(false,'STATE_HASH_MISMATCH');
  if(!HEX.test(p.evidence_package_sha256||'') || p.evidence_package_sha256!==ctx.evidenceRawHash) return r(false,'EVIDENCE_HASH_MISMATCH');
  if(p.controller_expected_return!==ctx.stateExpectedReturn) return r(false,'CONTROLLER_RETURN_MISMATCH'); // never altered
  if(p.expected_return===p.controller_expected_return) return r(true,'SAME_RETURN_NO_SEPARATE_SCOPE_NEEDED',{separate:false});
  // 1. separate assurance return must be a registered scope, found by exact return name
  const recs = (ctx.registry||[]).filter(x=>x.assurance_expected_return===p.expected_return);
  if(recs.length===0) return r(false,'SCOPE_UNREGISTERED');
  if(recs.length>1) return r(false,'SCOPE_AMBIGUOUS');
  const rec = recs[0];
  const rc = checkRecord(rec, ctx.cfg||{}, ctx.now);
  if(!rc.ok) return r(false, rc.code);
  // 2. packet must equal every bound field of the record
  if(rec.work_object_id!==p.work_object_id) return r(false,'SCOPE_WORK_OBJECT_MISMATCH');
  if(!((ctx.cfg&&ctx.cfg.contexts)||[]).includes(rec.context) || rec.context!==p.context) return r(false,'SCOPE_CONTEXT_MISMATCH');
  if(rec.state_revision!==p.state_revision) return r(false,'SCOPE_STATE_REVISION_MISMATCH');
  if(rec.state_sha256!==p.state_sha256) return r(false,'SCOPE_STATE_HASH_MISMATCH');
  if(rec.controller_expected_return!==p.controller_expected_return) return r(false,'SCOPE_CONTROLLER_RETURN_MISMATCH');
  if(rec.manifest_sha256!==p.evidence_package_sha256) return r(false,'SCOPE_MANIFEST_HASH_MISMATCH');
  // 3. multipart evidence: manifest and every member exactly as hashed
  const man = ctx.readManifest(p.evidence_package_path);
  const mv = verifyManifest(man, {allowedRoots:rec.member_roots||[H+rec.work_object_id+'/']}, ctx.fetchBytes);
  if(!mv.ok) return r(false, mv.code, {path:mv.path});
  if(man.manifest_sha256!==rec.manifest_sha256) return r(false,'SCOPE_MANIFEST_IDENTITY_MISMATCH');
  // 4. route and reviewer: static review can never carry signing clearance
  const reviewer = ctx.reviewer||{};
  if(rec.route==='EXECUTABLE' && !(reviewer.can_execute===true && rec.reviewer_ids.includes(reviewer.id)))
    return r(false,'REVIEWER_NOT_EXECUTABLE_OR_NOT_BOUND');
  if(rec.route==='STATIC' && !rec.reviewer_ids.includes(reviewer.id)) return r(false,'REVIEWER_NOT_BOUND');
  // 5. claim ledger: exactly one claim per scope; same packet may resume (lost-ack), a different one is refused
  const claimKey = rec.scope_id+'|'+rec.assurance_expected_return;
  const packetHash = sha(Buffer.from(canon({s:rec.scope_id,w:p.work_object_id,r:p.state_revision,m:p.evidence_package_sha256,e:p.expected_return})));
  const prior = (ctx.claims||{})[claimKey];
  if(prior && prior.packet_sha256!==packetHash) return r(false,'DUPLICATE_CLAIM');
  if(prior && prior.state==='RETURNED') return r(false,'SCOPE_ALREADY_CONSUMED');
  return r(true, prior?'ADMITTED_RESUME_SAME_CLAIM':'ADMITTED', {
    separate:true, claim_key:claimKey, packet_sha256:packetHash, resume:!!prior,
    clearance_class: rec.route==='EXECUTABLE' ? 'EXECUTED_ASSURANCE' : 'STATIC_REVIEW_ONLY_NO_SIGNING_CLEARANCE'});
}

// ---- create-only filing with lost-acknowledgement recovery.
// store.putIfAbsent(path, bytes) -> 'CREATED'|'EXISTS' (atomic; throws on transport loss, outcome unknown)
// store.read(path) -> Buffer|null
function fileCreateOnly(store, path, bytes, retries){
  const want = sha(bytes); let lastErr=null;
  for(let i=0;i<=(retries==null?2:retries);i++){
    try{
      const res = store.putIfAbsent(path, bytes);
      if(res==='CREATED') return {ok:true, code:'CREATED', sha256:want, bytes:bytes.length};
      const got = store.read(path);
      if(got && sha(got)===want) return {ok:true, code:'EXISTS_SAME_BYTES', sha256:want, bytes:bytes.length}; // idempotent
      return {ok:false, code:'EXISTS_DIFFERENT_BYTES_NO_OVERWRITE'};
    }catch(e){
      lastErr=e;
      // acknowledgement may have been lost: read back before any retry; never overwrite
      let got=null; try{ got=store.read(path); }catch(_){}
      if(got) return sha(got)===want ? {ok:true, code:'RECOVERED_SAME_BYTES', sha256:want, bytes:bytes.length}
                                      : {ok:false, code:'EXISTS_DIFFERENT_BYTES_NO_OVERWRITE'};
    }
  }
  return {ok:false, code:'FILING_UNCONFIRMED', error:String(lastErr)};
}

module.exports = {sha, canon, selfHash, seal, verifyManifest, checkRecord, admit, fileCreateOnly, RET_RE, H};
