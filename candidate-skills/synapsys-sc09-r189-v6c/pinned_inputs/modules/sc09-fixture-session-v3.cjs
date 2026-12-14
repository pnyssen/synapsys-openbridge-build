'use strict';
// SC-09 one-shot fixture session adapter v3 (OFFLINE candidate; transport, claims and ledger are injected; no network, credential or timer lives here).
// Closes D009 F03 and F04 (incl. the settlement-provenance successor defect) at adapter level and binds the ledger by hash (F01). v3: cost is settled ONLY from a trusted receipt (authenticated by the transport, same session id, agent/version/env/job/gen all match); anything else settles null so the reservation is retained. It does NOT prove native store atomicity (F02) or the n8n workflow bytes (F05).
const crypto = require('node:crypto'), fs = require('node:fs');
const NANO_PER_CENT = 1e7;
const FIXTURE = Object.freeze({ agentKey: 'haiku', budgetCents: 25, capNano: 1e9 });
const LEDGER_V5_SHA256 = '4ed92f3156a6868313d4d5ce2187258fea5f1a410ad658150efb3dd9ebbc5eb5';
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const own = (o, k) => o !== null && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k);
const centsToNano = c => { if (typeof c !== 'string' || !/^(0|[1-9][0-9]*)$/.test(c)) return null; const n = Number(c) * NANO_PER_CENT; return Number.isSafeInteger(n) ? n : null; };
const tEq = (a, b) => { const x = Buffer.from(String(a)), y = Buffer.from(String(b)); return x.length === y.length && crypto.timingSafeEqual(x, y); };
// F01: load the ledger only if its bytes equal the pinned hash; the caller never passes a module by name.
function loadLedgerV5(dir) { const p = dir + '/sc09-ledger_v5.cjs'; const b = fs.readFileSync(p); if (sha(b) !== LEDGER_V5_SHA256) throw new Error('LEDGER_HASH_MISMATCH'); return require(p); }
function validConfig(c) {
  if (!c || typeof c !== 'object') return false;
  const a=c.allow,key=c.releaseRole?.key||FIXTURE.agentKey; if(c.releaseRole&&(!['optimise','build','operate'].includes(key)||typeof c.releaseRole.model!=='string'||typeof c.releaseRole.workspace!=='string'||!c.releaseRole.workspace))return false; if(!own(a,key))return false; const h=a[key];
  return typeof h.agent_id === 'string' && /^agent_[A-Za-z0-9]+$/.test(h.agent_id) && Number.isSafeInteger(h.version) && h.version >= 1 && typeof h.env_id === 'string' && /^env_[A-Za-z0-9]+$/.test(h.env_id)
    && typeof c.tokenSha256 === 'string' && /^[0-9a-f]{64}$/.test(c.tokenSha256) && Number.isSafeInteger(c.expiresAtMs) && Object.keys(a).length === 1;
}
async function runFixtureSession(job, deps) {
  const { ledger: L, store, cfg, config, transport, claims, now } = deps;
  const R = (status, refusal, extra) => ({ status, refusal, ...extra });
  if (!validConfig(config)) return R('REFUSED', 'CONFIG_MALFORMED');
  const key=config.releaseRole?.key||FIXTURE.agentKey;
  if (!job || typeof job !== 'object' || job.agent_key!==key || !own(config.allow,key)) return R('REFUSED','AGENT_KEY_NOT_ALLOWED');
  if(config.releaseRole&&(cfg.requireIndependentAcceptance!==true||job.role!==key||job.model!==config.releaseRole.model||job.workspace!==config.releaseRole.workspace))return R('REFUSED','ROLE_BINDING_MISMATCH');
  const a=config.allow[key];
  if (job.budget_cents !== FIXTURE.budgetCents) return R('REFUSED', 'BUDGET_NOT_FIXTURE_ENVELOPE');
  if (typeof job.instructions !== 'string' || !job.instructions.length) return R('REFUSED', 'NO_INSTRUCTIONS');
  if (!job.ledger || typeof job.ledger.wave_id !== 'string') return R('REFUSED', 'LEDGER_BINDING_MISSING');
  if (typeof now !== 'function' || !(now() < config.expiresAtMs)) return R('REFUSED', 'EXPIRED');
  if (typeof job.token !== 'string' || !tEq(sha(job.token), config.tokenSha256)) return R('REFUSED', 'TOKEN_INVALID');
  const bound = FIXTURE.budgetCents * NANO_PER_CENT; let res;
  // Only the runner's signed successor path enables this. The existing ledger's exact predecessor CAS binds the next reservation before claim consumption; the START fence is still mandatory.
  const signedContinuation = deps.signedContinuation === true && cfg.requireIndependentAcceptance === true;
  if (signedContinuation) { try { res = await L.admit(store, job.ledger, bound, cfg); } catch (e) { return R('HELD', e.message); } }
  let c; try { c = await claims.create('claim_' + config.tokenSha256); } catch { return R('HELD', 'CLAIM_STORE_UNKNOWN'); }
  if (c !== 'ok' && !(signedContinuation && c === 'exists')) return R('REFUSED', 'TOKEN_REPLAYED');
  // A prior claim can resume only the same signed, CAS-bound reservation. Concurrent START or already-started generation fails closed; never retry an ambiguous provider create.
  if (!signedContinuation) { try { res = await L.admit(store, job.ledger, bound, cfg); } catch (e) { return R('HELD', e.message); } }
  try { await L.start(store, res, cfg); } catch (e) { return R('HELD', e.message, { retained: { jobName: res.jobName, gen: res.gen } }); } // START before any provider call
  let created;
  try { created = await transport.createAndRun({ agent: { type: 'agent', id: a.agent_id, version: a.version }, environment_id: a.env_id, title: job.ledger.wave_id, metadata: { sc09_job: res.jobName, gen: String(res.gen) }, budget: { type: 'limit', max_list_cost: { amount: String(FIXTURE.budgetCents), currency: 'USD' } }, initial_events: [{ type: 'user.message', content: [{ type: 'text', text: job.instructions }] }] }); }
  catch { await L.settle(store, res, null, cfg).catch(() => {}); return R('AMBIGUOUS', 'CREATE_OR_POLL_FAILED', { retained: { jobName: res.jobName, gen: res.gen } }); } // never retried
  const sid = created && typeof created.id === 'string' && /^sesn_[A-Za-z0-9]+$/.test(created.id) ? created.id : null;
  // independent authenticated readback of the SAME session id; cost and identity come from it, not from the create response.
  let rb = null; if (sid) { try { rb = await transport.readback(sid); } catch { rb = null; } }
  // F04 successor: provenance BEFORE budget release. Numeric settlement (including zero) is valid only for an authenticated, correlated receipt.
  // rb.authenticated must be set by the trusted transport (HTTP 200 with the credential, id echoed), never by a caller or by payload content.
  const m = (rb && rb.metadata) || {};
  const idOk = !!rb && rb.agent_id === a.agent_id && rb.agent_version === a.version && rb.environment_id === a.env_id && m.sc09_job === res.jobName && m.gen === String(res.gen);
  const trusted = !!sid && !!rb && rb.id === sid && rb.authenticated === true && idOk;
  const cp=config.releaseRole&&trusted?rb.costProof:null;
  const costBound=!config.releaseRole||!!cp&&cp.evidence?.sessionId===sid&&cp.evidence?.agentId===a.agent_id&&cp.evidence?.agentVersion===a.version&&cp.evidence?.environmentId===a.env_id&&cp.evidence?.jobName===res.jobName&&cp.evidence?.gen===String(res.gen)&&cp.evidence?.payloadSha===sha(job.instructions)&&cp.amount===rb.usage?.list_cost_cents&&cp.evidenceHash===sha(JSON.stringify(cp.evidence));
  const actual=trusted&&costBound&&rb.usage?centsToNano(rb.usage.list_cost_cents):null;
  const terminal=!!(config.releaseRole&&cp&&actual!==null&&(rb.stop_reason!=='end_turn'||!rb.final_message));
  const failure=terminal?{jobName:res.jobName,gen:res.gen,sessionId:sid,actualNano:actual,evidenceHash:cp.evidenceHash,evidence:cp.evidence,reason:rb.failureReason||'NO_OUTPUT',releaseId:config.releaseId}:undefined;
  if(terminal&&!config.releaseId){await L.settle(store,res,null,cfg);return R('HELD','FAILURE_RELEASE_BINDING_MISSING',{sessionId:sid});}
  const st=await L.settle(store,res,actual,cfg,actual!==null&&cp?cp.evidenceHash:undefined,failure?JSON.stringify(failure):undefined); // liability preserved whatever follows; untrusted receipts retain the reservation (null)
  const base = { sessionId:sid,settle:st&&st.state,flagD007:!!(st&&st.flagD007),...(config.releaseRole?{role:key,agentId:a.agent_id,agentVersion:a.version,model:job.model,workspace:job.workspace}: {}) };
  if (!sid) return R('HELD', 'SESSION_ID_MISSING', base);
  if (!rb || rb.id !== sid || rb.authenticated !== true) return R('HELD', 'READBACK_UNAUTHENTICATED_OR_MISMATCH', base);
  if (!idOk) return R('HELD', 'RECEIPT_IDENTITY_MISMATCH', base);
  if (actual === null) return R('HELD', 'COST_UNKNOWN', base);
  if(st.state==='SETTLEMENT_EVIDENCE_CONFLICT')return R('HELD',st.state,base);
  if(actual>bound)return R('HELD','COST_OVER_FIXTURE_ENVELOPE',base);
  if(terminal&&['SETTLED','ALREADY_SETTLED'].includes(st.state))return R('TERMINAL_FAILURE_SETTLED',failure.reason,{...base,failure});
  if (rb.stop_reason !== 'end_turn') return R('HELD', 'STOP_' + String(rb.stop_reason).toUpperCase(), base);
  const text = rb.final_message; if (typeof text !== 'string' || !text.length) return R('HELD', 'NO_OUTPUT_IN_FINAL_MESSAGE', base);
  const verifier = async ctx => ctx.bind.w === job.ledger.work_object_id && ctx.bind.r === job.ledger.expected_return && ctx.bind.s === job.ledger.consumed_state_revision ? { ok: true, producer: a.agent_id } : false;
  const ret = await L.commitReturn(store, res, { jobName: res.jobName, gen: res.gen, bytes: text }, cfg, verifier);
  return R(ret && ret.verified ? 'RETURNED_VERIFIED' : 'RETURNED_UNVERIFIED', undefined, { ...base, hash: ret && ret.hash });
}
module.exports = { runFixtureSession, validConfig, centsToNano, loadLedgerV5, FIXTURE, LEDGER_V5_SHA256 };
