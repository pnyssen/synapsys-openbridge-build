'use strict';
// SC-09 ledger v3 (offline/mock-only candidate): single-document compare-and-set (CAS) transaction ledger.
// One document per epoch `<epoch>__LEDGER`; EVERY transition is ONE conditional write against the version read; stale writers lose with CONFLICT.
// Store contract (UNVERIFIED on SharePoint): get(name)->{body,ver}|null ; put(name,body,expectedVer)->'ok'|'conflict' (expectedVer===null = create-only). No non-atomic fallback: STORE_NO_CAS.
// v5: singleFlight defaults ON (only explicit false disables; persisted and guarded); acceptance kind STEWARD_TAP; basis(). v4 (F1 consumed-predecessor, F2 gang single-flight, F3 singleFlight in persisted config, N3 LIVE acknowledgement needs binding + trusted verifier) over v3 over R22N: generation-bound recovery; immutable epoch config; epoch rollover hold + cross-epoch dedup; trusted return bytes (no caller boolean);
// consumer/next-job recovery; provider reconciliation (evidence-gated); KDX transaction records (origin, required seats, fan-in, synthesis, delivery acknowledgement, acceptance).
// Budget authority is NOT expanded: nothing here raises a cap or clears a liability.
const crypto = require('node:crypto');
const { digest } = require('./sc09-policy.cjs');
const fail = m => { throw new Error(m); };
const sha256 = b => crypto.createHash('sha256').update(b).digest('hex');
const unitsFor = (nano, unit) => Math.ceil(nano / unit);
const MAX_RETRY = 8;
const HEX64 = /^[0-9a-f]{64}$/;
const clone = L => JSON.parse(JSON.stringify(L));
const str = s => typeof s === 'string' && s.length > 0 && s.length <= 256;
const validBound = n => typeof n === 'number' && Number.isFinite(n) && n > 0;
const validUsage=n=>n===null||n===undefined||(Number.isSafeInteger(n)&&n>=0);
const UNRESOLVED = new Set(['RESERVED', 'STARTED', 'RETAINED']);
const sfOn = cfg => cfg.singleFlight !== false; // v5: pilot default ON; only an explicit false turns it off
const inFlight = (L, name) => Object.entries(L.jobs).some(([k, j]) => k !== name && UNRESOLVED.has(j.st));
function jobKey(job) { return 'job_' + digest([job.wave_id, job.work_object_id, job.consumed_state_revision, job.expected_return].join('|')); }
const need = s => { if (!s || typeof s.get !== 'function' || typeof s.put !== 'function') fail('STORE_NO_CAS'); };
const ledgerName = cfg => cfg.epoch + '__LEDGER';
const idxName = cfg => (cfg.indexScope || 'GLOBAL') + '__INDEX';
const fresh = cfg => ({ v: 2, epoch: cfg.epoch, cap: cfg.slotCount, unitNano: cfg.unitNano, jobCapNano: cfg.jobCapNano === undefined ? null : cfg.jobCapNano, singleFlight: sfOn(cfg), requireIndependentAcceptance: cfg.requireIndependentAcceptance === true, closed: false, jobs: {}, blocked: null, returns: {}, next: {}, txns: {}, audit: [] });
const held = L => Object.values(L.jobs).reduce((n, j) => n + (j.st === 'VOID' ? 0 : j.hold), 0);
async function load(store, cfg) {
  let r; try { r = await store.get(ledgerName(cfg)); } catch (e) { fail('STORE_UNKNOWN'); }
  return r === null ? { L: fresh(cfg), ver: null } : { L: JSON.parse(r.body), ver: r.ver };
}
// Epoch configuration is immutable once the ledger exists: a different unit, cap, job cap or epoch id is refused (CONFIG_MISMATCH), never recomputed.
function guardCfg(L, cfg) { if (L.unitNano !== undefined && (L.unitNano !== cfg.unitNano || L.cap !== cfg.slotCount || (L.jobCapNano === undefined ? null : L.jobCapNano) !== (cfg.jobCapNano === undefined ? null : cfg.jobCapNano) || L.epoch !== cfg.epoch || (L.singleFlight === true) !== sfOn(cfg) || (L.requireIndependentAcceptance === true) !== (cfg.requireIndependentAcceptance === true))) fail('CONFIG_MISMATCH'); }
async function txn(store, cfg, mut) {
  need(store);
  for (let i = 0; i < MAX_RETRY; i++) {
    const { L, ver } = await load(store, cfg);
    guardCfg(L, cfg);
    const m = mut(L);
    if (!m.L2) return m.result;
    let r; try { r = await store.put(ledgerName(cfg), JSON.stringify(m.L2), ver); } catch (e) { fail('STORE_UNKNOWN'); }
    if (r === 'ok') return m.result;
    if (r !== 'conflict') fail('STORE_UNKNOWN');
  }
  fail('STORE_CONTENTION');
}
function check(cfg) {
  const { unitNano, slotCount, epoch } = cfg;
  if (!Number.isSafeInteger(unitNano) || unitNano < 1 || !Number.isSafeInteger(slotCount) || slotCount < 1 || !str(epoch)) fail('BUDGET_CONFIG');
  if (cfg.jobCapNano !== undefined && !(Number.isSafeInteger(cfg.jobCapNano) && cfg.jobCapNano > 0)) fail('BUDGET_CONFIG');
}
// ---- epoch index: the ONE current epoch for an index scope. A new epoch cannot admit until the previous one is closed AND fully resolved (rollover). Settled job keys are held for cross-epoch dedup.
async function getIndex(store, cfg) { let r; try { r = await store.get(idxName(cfg)); } catch (e) { fail('STORE_UNKNOWN'); } return r === null ? null : { I: JSON.parse(r.body), ver: r.ver }; }
async function gate(store, cfg, key) {
  const x = await getIndex(store, cfg); if (x === null) return; // no index yet: first epoch; registered after the first successful admit
  if (x.I.current !== cfg.epoch) fail('ROLLOVER_HOLD');
  if (x.I.settled[key]) fail('DUPLICATE_JOB');
}
async function register(store, cfg, job) { // after a successful admit: create-only index; a lost race against another first epoch voids this reservation
  for (let i = 0; i < 3; i++) {
    const x = await getIndex(store, cfg);
    if (x) { if (x.I.current === cfg.epoch) return; await recover(store, job, cfg).catch(() => {}); fail('ROLLOVER_HOLD'); }
    try { await store.put(idxName(cfg), JSON.stringify({ v: 1, current: cfg.epoch, settled: {} }), null); } catch (e) { /* re-read decides */ }
  }
  fail('STORE_UNKNOWN');
}
function admitMut(cfg, name, units, job, hook) {
  return L => {
    if (L.closed) return { result: { err: 'EPOCH_CLOSED' } };
    if (L.blocked) return { result: { err: 'BUDGET_EXHAUSTED' } };
    const j = L.jobs[name];
    if (j && j.st !== 'VOID') return { result: { err: 'DUPLICATE_JOB' } };
    if (sfOn(cfg) && inFlight(L, name)) return { result: { err: 'SINGLE_FLIGHT' } };
    if (held(L) + units > L.cap) return { result: { err: 'BUDGET_EXHAUSTED' } };
    const L2 = clone(L);
    if (hook) { const h = hook(L2, name); if (h && h.err) return { result: h }; }
    const gen = j ? j.gen + 1 : 1;
    L2.jobs[name] = { st: 'RESERVED', units, hold: units, gen, bind: { w: job.work_object_id, r: job.expected_return, s: job.consumed_state_revision } };
    if (hook) { const h = hook(L2, name, gen, true); if (h && h.err) return { result: h }; }
    return { L2, result: { jobName: name, gen, units, reservedNano: units * cfg.unitNano } };
  };
}
async function admitCore(store, job, boundNano, cfg, hook) {
  need(store);
  check(cfg);
  if (!validBound(boundNano)) fail('INVALID_BOUND');
  const units = unitsFor(boundNano, cfg.unitNano);
  if (units > cfg.slotCount) fail('BUDGET_EXHAUSTED');
  if (cfg.jobCapNano !== undefined && units * cfg.unitNano > cfg.jobCapNano) fail('JOB_CAP');
  const key = jobKey(job), name = cfg.epoch + '_' + key;
  await gate(store, cfg, key);
  const res = await txn(store, cfg, admitMut(cfg, name, units, job, hook));
  if (res.err) fail(res.err);
  await register(store, cfg, job);
  return res;
}
const admit = (store, job, boundNano, cfg) => admitCore(store, job, boundNano, cfg, null);
async function start(store, res, cfg) {
  const r = await txn(store, cfg, L => {
    const j = L.jobs[res.jobName];
    if (!j || j.gen !== res.gen || j.st === 'VOID') return { result: { err: 'FENCED' } };
    if (j.st !== 'RESERVED') return { result: { err: 'ALREADY_STARTED' } };
    const L2 = clone(L); L2.jobs[res.jobName].st = 'STARTED';
    return { L2, result: { ok: true } };
  });
  if (r.err) fail(r.err);
  return r;
}
function settleMut(res, actualNano, cfg, evidenceHash, failureWire) {
  return L => {
    const j = L.jobs[res.jobName];
    if (!j || j.gen !== res.gen || j.st === 'VOID') return { result: { state: 'FENCED' } };
    if(j.st==='SETTLED'){if(actualNano!=null&&(j.actualNano===undefined||j.actualNano!==actualNano||(evidenceHash!==undefined&&j.costEvidenceHash!==evidenceHash)||(failureWire!==undefined&&j.terminalFailureReceipt!==failureWire)))return {result:{state:'SETTLEMENT_EVIDENCE_CONFLICT',retained:j.hold,charged:j.charged}};return {result:{state:'ALREADY_SETTLED',retained:j.hold,charged:j.charged}};}
    if (j.st === 'RESERVED') return { result: { state: 'NOT_STARTED' } };
    if (actualNano === null || actualNano === undefined) {
      if (j.st === 'RETAINED') return { result: { state: 'RETAINED_UNRECONCILED', retained: j.hold } };
      const L2 = clone(L); L2.jobs[res.jobName].st = 'RETAINED';
      return { L2, result: { state: 'RETAINED_UNRECONCILED', retained: j.hold } };
    }
    const charged = Math.max(1, unitsFor(actualNano, cfg.unitNano));
    const L2 = clone(L); const J = L2.jobs[res.jobName];
    J.st='SETTLED';J.charged=charged;J.hold=charged;J.actualNano=actualNano;if(evidenceHash!==undefined)J.costEvidenceHash=evidenceHash;if(failureWire!==undefined)J.terminalFailureReceipt=failureWire;
    const over = Math.max(0, charged - j.units);
    const unfunded = Math.max(0, held(L2) - L2.cap);
    if (unfunded > 0) L2.blocked = { job: res.jobName, unfunded }; // durable liability: blocks admission; NOT cleared here (needs Steward funding decision + D007 release)
    const overJobCap = cfg.jobCapNano !== undefined && charged * cfg.unitNano > cfg.jobCapNano;
    const out = { state: over ? ((unfunded === 0 && !overJobCap) ? 'OVERRUN_RECONCILED' : 'OVERRUN_FLAGGED') : 'SETTLED', retained: charged, released: Math.max(0, j.units - charged) };
    if (over) Object.assign(out, { overrunNano: over * cfg.unitNano, unfundedUnits: unfunded, flagD007: true, overJobCap });
    return { L2, result: out };
  };
}
async function settle(store,res,actualNano,cfg,evidenceHash,failureWire){
 if(!validUsage(actualNano)||(evidenceHash!==undefined&&(!HEX64.test(evidenceHash)||actualNano==null)))fail('INVALID_USAGE');
 if(failureWire!==undefined){
  let f;try{f=JSON.parse(failureWire)}catch{fail('INVALID_FAILURE_EVIDENCE')}
  if(cfg.requireIndependentAcceptance!==true||typeof failureWire!=='string'||!f||f.jobName!==res.jobName||f.gen!==res.gen||!str(f.sessionId)||!str(f.reason)||!str(f.releaseId)||f.actualNano!==actualNano||actualNano==null||!HEX64.test(evidenceHash||'')||f.evidenceHash!==evidenceHash||!f.evidence||sha256(JSON.stringify(f.evidence))!==evidenceHash)fail('INVALID_FAILURE_EVIDENCE');
 }
 return txn(store,cfg,settleMut(res,actualNano,cfg,evidenceHash,failureWire));
}
// recover: voids a job that was reserved but NEVER started. GENERATION-BOUND: the generation seen on the first attempt is remembered; if a retry finds a different generation the call is SUPERSEDED and writes nothing.
async function recover(store, job, cfg) {
  const name = cfg.epoch + '_' + jobKey(job); let seen = null;
  return txn(store, cfg, L => {
    const j = L.jobs[name]; const g = j ? j.gen : 0;
    if (seen === null) seen = g; else if (g !== seen) return { result: { state: 'SUPERSEDED' } };
    if (!j) return { result: { state: 'NO_RESERVATION' } };
    if (j.st === 'VOID') return { result: { state: 'ALREADY_VOID' } };
    if (j.st !== 'RESERVED') return { result: { state: 'NOT_OPEN' } };
    const L2 = clone(L); L2.jobs[name].st = 'VOID'; L2.jobs[name].hold = 0;
    return { L2, result: { state: 'RECOVERED', released: j.units } };
  });
}
// reconcile: evidence-gated resolution of an AMBIGUOUS started job (STARTED or RETAINED). `verify(ev, ctx)` is trusted code supplied by the release owner; without it nothing changes.
// ev = { providerContacted:boolean, actualNano:number|null, evidenceHash:64hex }. Not contacted => job voided (budget released, audited). Contacted + known charge => settled. Contacted + unknown => stays RETAINED.
async function reconcile(store, res, ev, cfg, verify) {
  if (!ev || typeof ev.providerContacted !== 'boolean' || !HEX64.test(ev.evidenceHash || '') || !validUsage(ev.actualNano)) return { state: 'INVALID_EVIDENCE' };
  const snap = await snapshot(store, cfg); const j0 = snap.jobs[res.jobName];
  if (!j0 || j0.gen !== res.gen || j0.st === 'VOID') return { state: 'FENCED' };
  if (typeof verify !== 'function' || (await verify(ev, { jobName: res.jobName, gen: res.gen, bind: j0.bind })) !== true) return { state: 'UNVERIFIED_EVIDENCE' };
  if (ev.providerContacted) return ev.actualNano === null || ev.actualNano === undefined ? { state: 'STILL_UNRECONCILED' } : settle(store,res,ev.actualNano,cfg,ev.evidenceHash);
  return txn(store, cfg, L => {
    const j = L.jobs[res.jobName];
    if (!j || j.gen !== res.gen || j.st === 'VOID') return { result: { state: 'FENCED' } };
    if (j.st !== 'STARTED' && j.st !== 'RETAINED') return { result: { state: 'NOT_AMBIGUOUS' } };
    const L2 = clone(L); L2.jobs[res.jobName].st = 'VOID'; L2.jobs[res.jobName].hold = 0; L2.audit.push({ job: res.jobName, gen: res.gen, action: 'RECONCILED_NOT_CONTACTED', evidence: ev.evidenceHash });
    return { L2, result: { state: 'RECONCILED_VOID', released: j.hold } };
  });
}
// Terminal failed output: existing ledger only, no new job, no acceptance, no released liability.
// verify is a trusted independent disposition verifier supplied by the released controller. Never accept webhook/model booleans.
async function closeTerminalFailure(store,res,ev,cfg,verify) {
  if(!ev||!str(ev.sessionId)||!str(ev.reason)||!HEX64.test(ev.evidenceHash||'')||!HEX64.test(ev.dispositionHash||'')||!Number.isSafeInteger(ev.actualNano)||ev.actualNano<0||!str(ev.releaseId)||!str(ev.reviewer)||!str(ev.consumer))return {state:'INVALID_FAILURE_EVIDENCE'};
  const before=await snapshot(store,cfg), j0=before.jobs[res.jobName];
  if(!j0||j0.gen!==res.gen)return {state:'FENCED'};
  if(j0.st!=='SETTLED'||j0.actualNano!==ev.actualNano||(j0.costEvidenceHash!==undefined&&j0.costEvidenceHash!==ev.evidenceHash)||j0.charged!==Math.max(1,unitsFor(ev.actualNano,cfg.unitNano))||j0.charged>j0.units||before.blocked)return {state:'FAILURE_LIABILITY_UNRESOLVED'};
  if(before.returns?.[res.jobName])return {state:'RETURN_EXISTS'};
  if(j0.terminalFailureReceipt){let f;try{f=JSON.parse(j0.terminalFailureReceipt)}catch{return {state:'INVALID_FAILURE_EVIDENCE'}}if(f.sessionId!==ev.sessionId||f.reason!==ev.reason||f.releaseId!==ev.releaseId||f.evidenceHash!==ev.evidenceHash||f.actualNano!==ev.actualNano)return {state:'FAILURE_EVIDENCE_CONFLICT'};}
  const proof={kind:'TERMINAL_FAILURE_NO_OUTCOME_ACCEPTANCE',gen:res.gen,sessionId:ev.sessionId,reason:ev.reason,evidenceHash:ev.evidenceHash,dispositionHash:ev.dispositionHash,actualNano:ev.actualNano,releaseId:ev.releaseId,reviewer:ev.reviewer,consumer:ev.consumer};
  if(typeof verify!=='function'||await verify(ev,{jobName:res.jobName,gen:res.gen,bind:j0.bind,charged:j0.charged,proof})!==true)return {state:'UNVERIFIED_FAILURE_DISPOSITION'};
  return txn(store,cfg,L=>{
    const j=L.jobs[res.jobName];
    if(!j||j.gen!==res.gen||JSON.stringify(j.bind)!==JSON.stringify(j0.bind))return {result:{state:'FENCED'}};
    if(j.st!=='SETTLED'||j.charged!==j0.charged||j.actualNano!==ev.actualNano||j.costEvidenceHash!==j0.costEvidenceHash||j.terminalFailureReceipt!==j0.terminalFailureReceipt||j.charged>j.units||L.blocked)return {result:{state:'FAILURE_LIABILITY_UNRESOLVED'}};
    if(L.returns?.[res.jobName])return {result:{state:'RETURN_EXISTS'}};
    if(j.terminalFailure)return {result:{state:JSON.stringify(j.terminalFailure)===JSON.stringify(proof)?'ALREADY_FAILURE_CLOSED':'FAILURE_CLOSURE_CONFLICT'}};
    const L2=clone(L);L2.jobs[res.jobName].terminalFailure=proof;L2.audit.push({job:res.jobName,gen:res.gen,action:'TERMINAL_FAILURE_CLOSED',evidence:ev.evidenceHash,disposition:ev.dispositionHash});
    return {L2,result:{state:'FAILURE_CLOSED_NO_ACCEPTANCE'}};
  });
}

// rollover: close a fully resolved epoch and make the next epoch current. Refused while any job is RESERVED/STARTED/RETAINED or a liability is unresolved. Settled keys move to the index (cross-epoch dedup).
async function rollover(store, fromCfg, toEpoch) {
  const closed = await txn(store, fromCfg, L => {
    const un = Object.entries(L.jobs).filter(([, j]) => UNRESOLVED.has(j.st)).map(([k]) => k);
    const unfinished = Object.entries(L.jobs).filter(([k,j]) => j.st === 'SETTLED' && (j.charged > j.units || !(j.terminalFailure?.kind==='TERMINAL_FAILURE_NO_OUTCOME_ACCEPTANCE' && j.terminalFailure.gen===j.gen && !L.returns?.[k]) && (!L.returns?.[k]?.verified || !L.returns[k].consumed || L.returns[k].gen !== j.gen || (L.requireIndependentAcceptance===true && !L.returns[k].independentAcceptance)))).map(([k]) => k);
    if (un.length || L.blocked || unfinished.length) return { result: { state: 'ROLLOVER_HOLD', unresolved: un, unfinished, blocked: !!L.blocked } };
    if (L.closed) return { result: { state: 'CLOSED', settled: Object.entries(L.jobs).filter(([, j]) => j.st === 'SETTLED').map(([k]) => k) } };
    const L2 = clone(L); L2.closed = true;
    return { L2, result: { state: 'CLOSED', settled: Object.entries(L.jobs).filter(([, j]) => j.st === 'SETTLED').map(([k]) => k) } };
  });
  if (closed.state !== 'CLOSED') return closed;
  for (let i = 0; i < MAX_RETRY; i++) {
    const x = await getIndex(store, fromCfg);
    const I = x ? x.I : { v: 1, current: fromCfg.epoch, settled: {} };
    if (I.current === toEpoch) return { state: 'ALREADY_ROLLED' };
    if (I.current !== fromCfg.epoch) return { state: 'NOT_CURRENT' };
    const I2 = clone(I); I2.current = toEpoch; for (const k of closed.settled) I2.settled[k.slice(fromCfg.epoch.length + 1)] = fromCfg.epoch;
    let r; try { r = await store.put(idxName(fromCfg), JSON.stringify(I2), x ? x.ver : null); } catch (e) { fail('STORE_UNKNOWN'); }
    if (r === 'ok') return { state: 'ROLLED_OVER', from: fromCfg.epoch, to: toEpoch };
    if (r !== 'conflict') fail('STORE_UNKNOWN');
  }
  fail('STORE_CONTENTION');
}
// ---- Returns. The ledger computes the hash from the BYTES itself. `verified` is never taken from the caller: it is the result of trusted verify(ctx) code, bound to the job record and generation. No verifier => unverified.
async function commitReturn(store, res, ret, cfg, verify) {
  if (!ret || !(typeof ret.bytes === 'string' || Buffer.isBuffer(ret.bytes)) || ret.bytes.length === 0 || ret.jobName !== res.jobName || ret.gen !== res.gen) return { state: 'INVALID_RETURN' };
  const hash = sha256(ret.bytes);
  const snap = await snapshot(store, cfg); const j0 = snap.jobs[res.jobName];
  if (!j0 || j0.gen !== res.gen || j0.st === 'VOID') return { state: 'FENCED' };
  let verified = false, producer = null;
  if (typeof verify === 'function') { const v = await verify({ bytes: ret.bytes, hash, jobName: res.jobName, gen: res.gen, bind: j0.bind, producer: ret.producer }); verified = v === true || (v && v.ok === true); producer = v && v.producer ? String(v.producer) : null; }
  return txn(store, cfg, L => {
    const j = L.jobs[res.jobName];
    if (!j || j.gen !== res.gen || j.st === 'VOID') return { result: { state: 'FENCED' } };
    if (j.st !== 'SETTLED') return { result: { state: 'NOT_SETTLED' } };
    if (j.terminalFailure) return { result: { state: 'TERMINAL_FAILURE_ALREADY_CLOSED' } };
    if(j.terminalFailureReceipt)return {result:{state:'TERMINAL_FAILURE_PENDING'}};
    const cur = (L.returns || {})[res.jobName];
    if (cur) {
      if (cur.hash !== hash) return { result: { state: 'RETURN_CONFLICT' } };
      if (!cur.verified && verified) { const L2 = clone(L); L2.returns[res.jobName].verified = true; L2.returns[res.jobName].producer = producer; return { L2, result: { state: 'VERIFIED_UPGRADE', hash } }; }
      return { result: { state: 'ALREADY_COMMITTED', hash } };
    }
    const L2 = clone(L); L2.returns[res.jobName] = { hash, bytes: ret.bytes.length, verified, producer, gen: res.gen, consumed: null };
    return { L2, result: { state: 'COMMITTED', hash, verified } };
  });
}
async function consumeReturn(store, res, consumer, cfg) {
  if (cfg.requireIndependentAcceptance === true) return { state: 'INDEPENDENT_ACCEPTANCE_REQUIRED' };
  if (!str(consumer)) return { state: 'INVALID_CONSUMER' };
  return txn(store, cfg, L => {
    const r = (L.returns || {})[res.jobName];
    if (!r || r.verified !== true || r.gen !== res.gen) return { result: { state: 'NO_VERIFIED_RETURN' } };
    if (r.consumed !== null) return { result: { state: r.consumed === consumer ? 'ALREADY_CONSUMED' : 'CONSUMED_BY_OTHER' } }; // the SAME consumer id may resume after a crash; a different one may not
    const L2 = clone(L); L2.returns[res.jobName].consumed = consumer;
    return { L2, result: { state: 'CONSUMED' } };
  });
}
// PR78: independent acceptance is checked against the exact current ledger generation inside CAS.
// The observation is constructed by the trusted runtime, never from a webhook or provider message.
const { checkAcceptance: checkSignedAcceptance } = require('./acceptance-v5b.cjs');
function signedAcceptance(L, res, obs, consumer) {
  const j = L.jobs[res.jobName], r = (L.returns || {})[res.jobName];
  if (!j || j.st !== 'SETTLED' || !r || r.verified !== true || j.gen !== res.gen || r.gen !== res.gen) return { err: 'NO_VERIFIED_RETURN' };
  if (!obs || !str(consumer) || obs.consumer !== consumer || !obs.job || obs.job.job_id !== res.jobName || obs.job.actor_id !== r.producer || obs.job.claimed_by !== consumer || !obs.binding || obs.binding.workObject !== j.bind.w || obs.binding.expectedReturn !== j.bind.r || obs.binding.stateRevision !== j.bind.s || obs.binding.gen !== res.gen) return { err: 'ACCEPTANCE_BINDING' };
  if (!Buffer.isBuffer(obs.job.return_bytes) || sha256(obs.job.return_bytes) !== r.hash || !Buffer.isBuffer(obs.receiptBytes) || sha256(obs.receiptBytes) !== obs.job.receipt_sha) return { err: 'RAW_EVIDENCE_MISMATCH' };
  const verdict = checkSignedAcceptance(obs.marker, { ...obs.job, state: 'AWAITING_ACCEPTANCE' }, obs.trust);
  if (verdict !== 'OK') return { err: verdict };
  const proof = { markerHash: sha256(Buffer.from(JSON.stringify(obs.marker))), receiptHash: obs.job.receipt_sha, criteriaHash: sha256(obs.job.criteria_bytes), acceptor: obs.marker?.body?.acceptor_id, keyId: obs.marker?.key_id, consumer, gen: res.gen, returnHash: r.hash };
  // Existing consumed state without matching signed proof cannot be retroactively certified.
  if (r.consumed !== null) {
    if (r.consumed !== consumer || !r.independentAcceptance || JSON.stringify(r.independentAcceptance) !== JSON.stringify(proof)) return { err: 'ACCEPTANCE_CONFLICT' };
    return { proof, already: true };
  }
  return { proof, already: false };
}
function inspectAcceptance(snapshot, res, obs, consumer) { const v = signedAcceptance(snapshot,res,obs,consumer); return v.err || 'OK'; }
function applySignedAcceptance(L, res, proof) {
  L.returns[res.jobName].independentAcceptance = proof;
  L.returns[res.jobName].consumed = proof.consumer;
}
async function acceptAndConsume(store, res, obs, consumer, cfg) {
  return txn(store, cfg, L => {
    const v = signedAcceptance(L, res, obs, consumer);
    if (v.err) return { result: { state: v.err } };
    if (v.already) return { result: { state: 'ALREADY_CONSUMED' } };
    const L2 = clone(L); applySignedAcceptance(L2, res, v.proof);
    return { L2, result: { state: 'CONSUMED' } };
  });
}
// admitNext: ONE CAS: verified return required; one next-claim per predecessor; a claim whose reservation was VOIDED (never started) may be re-claimed (recovery); budget/closed/blocked/single-flight honoured.
async function admitNext(store, pred, nextJob, boundNano, cfg, signed) {
  need(store);
  check(cfg);
  if (!validBound(boundNano)) fail('INVALID_BOUND');
  const units = unitsFor(boundNano, cfg.unitNano), key = jobKey(nextJob), nextName = cfg.epoch + '_' + key;
  if (cfg.jobCapNano !== undefined && units * cfg.unitNano > cfg.jobCapNano) fail('JOB_CAP');
  await gate(store, cfg, key);
  const r = await txn(store, cfg, L => {
    if (L.closed) return { result: { err: 'EPOCH_CLOSED' } };
    const ret = (L.returns || {})[pred.jobName];
    if (!ret || ret.verified !== true || ret.gen !== pred.gen) return { result: { err: 'NO_VERIFIED_RETURN' } };
    const acc = signed ? signedAcceptance(L, pred, signed.obs, signed.consumer) : null;
    if (acc && acc.err) return { result: { err: acc.err } };
    if (acc && (nextJob.work_object_id !== L.jobs[pred.jobName].bind.w || nextJob.consumed_state_revision !== L.jobs[pred.jobName].bind.s || nextJob.expected_return === L.jobs[pred.jobName].bind.r)) return { result: { err: 'NEXT_BINDING_MISMATCH' } };
    if (cfg.requireIndependentAcceptance === true && !acc) return { result: { err: 'INDEPENDENT_ACCEPTANCE_REQUIRED' } };
    const cur = (L.next || {})[pred.jobName]; const curJob = cur ? L.jobs[cur.name] : null;
    if (cur && curJob && curJob.st !== 'VOID') {
      if (cur.name !== nextName) return { result: { err: 'NEXT_CONFLICT' } };
      if (acc && !acc.already) return { result: { err: 'NEXT_WITHOUT_ACCEPTANCE_PROOF' } };
      return { result: { state: 'ALREADY_ADMITTED', jobName: nextName, gen: curJob.gen, units: curJob.units, reservedNano: curJob.units * cfg.unitNano } };
    }
    if (sfOn(cfg) && ret.consumed === null && !acc) return { result: { err: 'RETURN_NOT_CONSUMED' } }; // v4 F1: pilot requires the predecessor return to be consumed, not only verified
    if (L.blocked) return { result: { err: 'BUDGET_EXHAUSTED' } };
    const j = L.jobs[nextName];
    if (j && j.st !== 'VOID') return { result: { err: 'DUPLICATE_JOB' } };
    if (sfOn(cfg) && inFlight(L, nextName)) return { result: { err: 'SINGLE_FLIGHT' } };
    if (held(L) + units > L.cap) return { result: { err: 'BUDGET_EXHAUSTED' } };
    const gen = j ? j.gen + 1 : 1; const L2 = clone(L);
    if (acc && !acc.already) applySignedAcceptance(L2, pred, acc.proof);
    L2.jobs[nextName] = { st: 'RESERVED', units, hold: units, gen, bind: { w: nextJob.work_object_id, r: nextJob.expected_return, s: nextJob.consumed_state_revision } }; L2.next[pred.jobName] = { name: nextName, gen };
    return { L2, result: { state: 'ADMITTED', jobName: nextName, gen, units, reservedNano: units * cfg.unitNano } };
  });
  if (r.err) fail(r.err);
  return r;
}
// ---- KDX transaction records (additive, same document, same CAS discipline). Origin and required seats are immutable once opened.
const txHash = t => sha256(JSON.stringify([t.txnId, t.origin, t.required]));
const validOrigin = o => o && str(o.lane) && str(o.conversationRef) && str(o.workObjectId) && str(o.expectedReturn) && str(o.contextId) && Number.isSafeInteger(o.stateRev);
async function openTxn(store, t, cfg) {
  if (!t || !str(t.txnId) || !validOrigin(t.origin) || !Array.isArray(t.required) || !t.required.length || t.required.some(s => !str(s.seat) || !str(s.domain) || !str(s.expectedReturn) || !['ENGAGE', 'PREPARE_ONLY'].includes(s.mode)) || new Set(t.required.map(s => s.seat)).size !== t.required.length) return { state: 'INVALID_TXN' };
  const h = txHash(t);
  return txn(store, cfg, L => {
    if (L.closed) return { result: { state: 'EPOCH_CLOSED' } };
    const cur = L.txns[t.txnId]; if (cur) return { result: { state: cur.hash === h ? 'ALREADY_OPEN' : 'TXN_CONFLICT' } };
    const L2 = clone(L); L2.txns[t.txnId] = { hash: h, origin: t.origin, required: t.required, seatJobs: {}, unavailable: {}, synthesis: null, delivery: null, acceptance: null };
    return { L2, result: { state: 'OPENED', hash: h } };
  });
}
// admitSeat: ONE CAS: reserves the seat's job AND binds it to the transaction. The job identity is derived from the transaction, so a duplicate dispatch of a seat is DUPLICATE_JOB.
async function admitSeat(store, txnId, seat, boundNano, cfg) {
  const snap = await snapshot(store, cfg); const t = snap.txns[txnId]; if (!t) fail('NO_TXN');
  const s = t.required.find(x => x.seat === seat); if (!s) fail('NOT_REQUIRED_SEAT');
  const job = { wave_id: txnId + ':' + seat, work_object_id: t.origin.workObjectId, consumed_state_revision: t.origin.stateRev, expected_return: s.expectedReturn };
  const hook = (L2, name, gen, after) => { const T = L2.txns[txnId]; if (!T) return { err: 'NO_TXN' }; if (!after) { const b = T.seatJobs[seat]; if (b && L2.jobs[b.jobName] && L2.jobs[b.jobName].st !== 'VOID') return { err: 'DUPLICATE_JOB' }; if (T.unavailable[seat]) delete T.unavailable[seat]; } else T.seatJobs[seat] = { jobName: name, gen }; };
  return admitCore(store, job, boundNano, cfg, hook);
}
// admitSeats: GANG reservation. ONE CAS reserves every listed seat of a transaction or none, so concurrent transactions cannot deadlock by each holding part of the budget.
async function admitSeats(store, txnId, seats, boundNano, cfg) {
  need(store); check(cfg);
  if (!validBound(boundNano)) fail('INVALID_BOUND');
  const units = unitsFor(boundNano, cfg.unitNano);
  if (units > cfg.slotCount) fail('BUDGET_EXHAUSTED');
  if (cfg.jobCapNano !== undefined && units * cfg.unitNano > cfg.jobCapNano) fail('JOB_CAP');
  const snap = await snapshot(store, cfg); const t = snap.txns[txnId]; if (!t) fail('NO_TXN');
  const items = seats.map(seat => { const s = t.required.find(x => x.seat === seat); if (!s) fail('NOT_REQUIRED_SEAT'); const job = { wave_id: txnId + ':' + seat, work_object_id: t.origin.workObjectId, consumed_state_revision: t.origin.stateRev, expected_return: s.expectedReturn }; return { seat, job, key: jobKey(job), name: cfg.epoch + '_' + jobKey(job) }; });
  for (const it of items) await gate(store, cfg, it.key);
  const res = await txn(store, cfg, L => {
    if (L.closed) return { result: { err: 'EPOCH_CLOSED' } };
    if (L.blocked) return { result: { err: 'BUDGET_EXHAUSTED' } };
    if (!L.txns[txnId]) return { result: { err: 'NO_TXN' } };
    for (const it of items) { const j = L.jobs[it.name]; if (j && j.st !== 'VOID') return { result: { err: 'DUPLICATE_JOB' } }; }
    if (sfOn(cfg) && (items.length > 1 || items.some(it => inFlight(L, it.name)))) return { result: { err: 'SINGLE_FLIGHT' } }; // v4 F2: pilot gang admits at most one unresolved job
    if (held(L) + units * items.length > L.cap) return { result: { err: 'BUDGET_EXHAUSTED' } };
    const L2 = clone(L); const out = [];
    for (const it of items) { const j = L.jobs[it.name]; const gen = j ? j.gen + 1 : 1; L2.jobs[it.name] = { st: 'RESERVED', units, hold: units, gen, bind: { w: it.job.work_object_id, r: it.job.expected_return, s: it.job.consumed_state_revision } }; L2.txns[txnId].seatJobs[it.seat] = { jobName: it.name, gen }; delete L2.txns[txnId].unavailable[it.seat]; out.push({ seat: it.seat, jobName: it.name, gen, units, reservedNano: units * cfg.unitNano }); }
    return { L2, result: { reserved: out } };
  });
  if (res.err) fail(res.err);
  for (const it of items) await register(store, cfg, it.job);
  return res.reserved;
}
async function markSeatUnavailable(store, txnId, seat, reason, cfg) {
  return txn(store, cfg, L => {
    const T = L.txns[txnId]; if (!T) return { result: { state: 'NO_TXN' } };
    if (!T.required.some(x => x.seat === seat)) return { result: { state: 'NOT_REQUIRED_SEAT' } };
    const b = T.seatJobs[seat]; if (b && L.jobs[b.jobName] && L.jobs[b.jobName].st !== 'VOID') return { result: { state: 'SEAT_ACTIVE' } };
    if (T.unavailable[seat]) return { result: { state: 'ALREADY_UNAVAILABLE' } };
    const L2 = clone(L); L2.txns[txnId].unavailable[seat] = String(reason).slice(0, 120); return { L2, result: { state: 'UNAVAILABLE' } };
  });
}
function seatState(L, T, s) {
  if (T.unavailable[s.seat]) return 'UNAVAILABLE';
  const b = T.seatJobs[s.seat]; const j = b && L.jobs[b.jobName]; if (!j || j.st === 'VOID') return 'NOT_DISPATCHED';
  const r = L.returns[b.jobName];
  if (r) return r.verified ? 'RETURNED_VERIFIED' : 'RETURNED_UNVERIFIED';
  return j.st === 'SETTLED' ? 'SETTLED_NO_RETURN' : j.st === 'RESERVED' ? 'RESERVED' : 'DISPATCHED_NO_RETURN';
}
function reconcileDoc(L, txnId) {
  const T = L.txns[txnId]; if (!T) return null;
  const seats = T.required.map(s => ({ seat: s.seat, domain: s.domain, mode: s.mode, state: seatState(L, T, s), job: T.seatJobs[s.seat] || null }));
  const outstanding = seats.filter(s => s.state !== 'RETURNED_VERIFIED').map(s => s.seat);
  return { seats, outstanding, fanInComplete: outstanding.length === 0 };
}
async function reconcileTxn(store, txnId, cfg) { const { L } = await load(store, cfg); return reconcileDoc(L, txnId); }
// commitSynthesis: only when every required seat has a verified return (else PARTIAL_FAN_IN, unless syn.partial === true which records a PARTIAL synthesis that can never reach COMPLETE). First wins; same hash idempotent.
async function commitSynthesis(store, txnId, syn, cfg) {
  if (!syn || !(typeof syn.bytes === 'string' && syn.bytes) || !(typeof syn.promptBytes === 'string' && syn.promptBytes)) return { state: 'INVALID_SYNTHESIS' };
  const hash = sha256(syn.bytes), promptHash = sha256(syn.promptBytes);
  return txn(store, cfg, L => {
    const T = L.txns[txnId]; if (!T) return { result: { state: 'NO_TXN' } };
    const rd = reconcileDoc(L, txnId);
    if (!rd.fanInComplete && syn.partial !== true) return { result: { state: 'PARTIAL_FAN_IN', outstanding: rd.outstanding } };
    if (T.synthesis) return { result: { state: T.synthesis.hash === hash ? 'ALREADY_SYNTHESISED' : 'SYNTHESIS_CONFLICT' } };
    const L2 = clone(L); L2.txns[txnId].synthesis = { hash, promptHash, partial: !rd.fanInComplete, gaps: rd.outstanding, conflict: !!syn.conflict, effectsAuthorised: syn.effectsAuthorised === true };
    return { L2, result: { state: 'SYNTHESISED', hash, promptHash, partial: !rd.fanInComplete } };
  });
}
// recordDelivery: the originator's acknowledgement. Must name the SAME lane and conversation as the origin record and the exact prompt hash; first wins; same ack idempotent. A filed return alone is not delivery.
// v4 N3: a LIVE acknowledgement must (a) be bound to this transaction, Context and state revision and (b) be accepted by trusted verify(ack, ctx) supplied by the release owner. The ledger cannot authenticate an originator itself: without a verifier LIVE is refused (UNAUTHENTICATED_LIVE). MOCK needs none and can only reach COMPLETE_SIMULATED.
async function recordDelivery(store, txnId, ack, cfg, verify) {
  if (!ack || !HEX64.test(ack.ackHash || '') || !['MOCK', 'LIVE'].includes(ack.mode)) return { state: 'INVALID_ACK' };
  let ctx = null;
  if (ack.mode === 'LIVE') {
    const pre = await snapshot(store, cfg); const T0 = pre.txns[txnId];
    if (T0 && T0.synthesis) {
      if (ack.txnId !== txnId || ack.contextId !== T0.origin.contextId || ack.stateRev !== T0.origin.stateRev) return { state: 'LIVE_BINDING_MISMATCH' };
      ctx = { txnId, lane: T0.origin.lane, conversationRef: T0.origin.conversationRef, contextId: T0.origin.contextId, stateRev: T0.origin.stateRev, promptHash: T0.synthesis.promptHash, mode: 'LIVE' };
      if (typeof verify !== 'function' || (await verify(ack, ctx)) !== true) return { state: 'UNAUTHENTICATED_LIVE' };
    }
  }
  return txn(store, cfg, L => {
    const T = L.txns[txnId]; if (!T) return { result: { state: 'NO_TXN' } };
    if (!T.synthesis) return { result: { state: 'NO_SYNTHESIS' } };
    if (ack.mode === 'LIVE' && !ctx) return { result: { state: 'UNAUTHENTICATED_LIVE' } };
    if (ack.lane !== T.origin.lane || ack.conversationRef !== T.origin.conversationRef) return { result: { state: 'WRONG_ORIGIN' } };
    if (ack.promptHash !== T.synthesis.promptHash) return { result: { state: 'WRONG_CONTENT' } };
    if (T.delivery) return { result: { state: T.delivery.ackHash === ack.ackHash ? 'ALREADY_DELIVERED' : 'ACK_CONFLICT' } };
    const L2 = clone(L); L2.txns[txnId].delivery = { ackHash: ack.ackHash, mode: ack.mode }; return { L2, result: { state: 'DELIVERED' } };
  });
}
// recordAcceptance: acceptance is a human/Steward act supplied through trusted verify(); the ledger cannot decide it. Requires delivery. Never advances state outside this transaction record.
async function recordAcceptance(store, txnId, acc, cfg, verify) {
  if (!acc || !str(acc.by) || !HEX64.test(acc.hash || '')) return { state: 'INVALID_ACCEPTANCE' };
  const kind = acc.kind === undefined ? 'UNSPECIFIED' : acc.kind; // v5: 'STEWARD_TAP' = the Steward's tap on a delivered result is the acceptance record; it is NOT a lane acknowledgement and never makes a MOCK delivery LIVE
  if (!['UNSPECIFIED', 'STEWARD_TAP'].includes(kind) || (kind === 'STEWARD_TAP' && !str(acc.tapRef))) return { state: 'INVALID_ACCEPTANCE' };
  if (typeof verify !== 'function' || (await verify(acc, { txnId })) !== true) return { state: 'UNVERIFIED_ACCEPTANCE' };
  return txn(store, cfg, L => {
    const T = L.txns[txnId]; if (!T) return { result: { state: 'NO_TXN' } };
    if (!T.delivery) return { result: { state: 'NOT_DELIVERED' } };
    if (T.acceptance) return { result: { state: T.acceptance.hash === acc.hash ? 'ALREADY_ACCEPTED' : 'ACCEPTANCE_CONFLICT' } };
    const L2 = clone(L); L2.txns[txnId].acceptance = { by: acc.by, hash: acc.hash, kind, tapRef: kind === 'STEWARD_TAP' ? acc.tapRef : null }; return { L2, result: { state: 'ACCEPTED' } };
  });
}
// COMPLETE only after: all required seats verified, non-partial synthesis, delivery acknowledgement from the origin, and acceptance. A MOCK acknowledgement can only reach COMPLETE_SIMULATED.
function txnStatus(L, txnId) {
  const T = L.txns[txnId]; if (!T) return 'NO_TXN';
  const rd = reconcileDoc(L, txnId);
  if (!T.synthesis) return rd.fanInComplete ? 'READY_TO_SYNTHESISE' : 'OPEN';
  if (T.synthesis.partial) return 'PARTIAL_SYNTHESIS';
  if (!T.delivery) return 'DELIVERY_PENDING';
  if (!T.acceptance) return 'DELIVERED_AWAITING_ACCEPTANCE';
  return T.delivery.mode === 'LIVE' ? 'COMPLETE' : 'COMPLETE_SIMULATED';
}
// basis: what the completion rests on. liveLaneAcknowledgement is true ONLY for a LIVE delivery recorded through the trusted verifier; a Steward tap is reported separately.
async function basis(store, txnId, cfg) { const { L } = await load(store, cfg); const T = L.txns[txnId]; if (!T) return null; return { status: txnStatus(L, txnId), deliveryMode: T.delivery ? T.delivery.mode : null, liveLaneAcknowledgement: !!(T.delivery && T.delivery.mode === 'LIVE'), acceptanceKind: T.acceptance ? (T.acceptance.kind || 'UNSPECIFIED') : null, acceptedByStewardTap: !!(T.acceptance && T.acceptance.kind === 'STEWARD_TAP') }; }
async function status(store, txnId, cfg) { const { L } = await load(store, cfg); return txnStatus(L, txnId); }
async function snapshot(store, cfg) { const { L } = await load(store, cfg); return { held: held(L), cap: L.cap, closed: !!L.closed, blocked: L.blocked, jobs: L.jobs, returns: L.returns || {}, next: L.next || {}, txns: L.txns || {}, audit: L.audit || [] }; }
module.exports = { admit, start, settle, recover, snapshot, jobKey, commitReturn, consumeReturn, inspectAcceptance, acceptAndConsume, admitNext, reconcile, closeTerminalFailure, rollover, openTxn, admitSeat, admitSeats, markSeatUnavailable, reconcileTxn, commitSynthesis, recordDelivery, recordAcceptance, status, basis, sha256 };
