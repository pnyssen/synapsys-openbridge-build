'use strict';
// v7 delta 2: bounded pagination (inlined from sc09-sp-list-paged.cjs, byte-identical function body)
async function listAllPages(getPage, opts) {
  const o = opts || {}; const maxPages = Number.isInteger(o.maxPages) ? o.maxPages : 20, maxNames = Number.isInteger(o.maxNames) ? o.maxNames : 20000;
  if (typeof o.firstUrl !== 'string' || !o.firstUrl) throw new Error('IO_LIST_NO_URL');
  const origin = new URL(o.firstUrl).origin; const names = []; const seen = new Set(); const visited = new Set(); let url = o.firstUrl, pages = 0;
  while (url) {
    if (visited.has(url)) throw new Error('IO_LIST_LOOP'); visited.add(url);
    if (++pages > maxPages) throw new Error('IO_LIST_PAGE_LIMIT');
    const r = await getPage(url); if (!r || r.status !== 200) throw new Error('IO_LIST_' + (r && r.status));
    let page; try { page = JSON.parse(r.text); } catch { throw new Error('IO_LIST_INVALID'); }
    const arr = page && Array.isArray(page.value) ? page.value : page && page.d && Array.isArray(page.d.results) ? page.d.results : null;
    if (!arr) throw new Error('IO_LIST_INVALID');
    for (const f of arr) { const n = f && f.Name; if (typeof n !== 'string' || !n || seen.has(n)) throw new Error('IO_LIST_INVALID'); seen.add(n); names.push(n); if (names.length > maxNames) throw new Error('IO_LIST_TOO_LARGE'); }
    const nx = page['@odata.nextLink'] !== undefined ? page['@odata.nextLink'] : page['odata.nextLink'] !== undefined ? page['odata.nextLink'] : page.d && page.d.__next !== undefined ? page.d.__next : null;
    if (nx === null) { url = null; } else {
      if (typeof nx !== 'string' || !nx) throw new Error('IO_LIST_INVALID');
      let u; try { u = new URL(nx, url); } catch { throw new Error('IO_LIST_INVALID'); }
      if (u.origin !== origin) throw new Error('IO_LIST_NEXT_ORIGIN'); url = u.href;
    }
  }
  return names;
}

// SC-09 native runner core (OFFLINE candidate). One function main(ctx) used by the n8n Code node. All effects go through ctx.http / ctx.sleep / ctx.now (injected), so it is testable without n8n.
// v5: createOnly routed through sc09-reconcile (ambiguous-create reconciliation; needs ctx.executionId). v3 (Hub preflight corrections). Modes: probe, f02 (no-provider native store/ledger proofs on a synthetic identity; incl. caps and author), auth_read (free provider READ, gate), job (Job A, entry=admin; then, if continuation.mode is self_wait, bounded native in-execution wait for D009 acceptance and Job B), continue (Job B, entry=worker only, when continuation.mode is worker_webhook).
// Continuation binding (checked BEFORE any consumption, claim or provider call): A returned+verified in ledger; durable A receipt (session id, job, gen, return hash, return-file hash) in the store; the immutable return file re-read and hashed; D009 acceptance marker restating the same session id, hashes and release id, authored by a configured D009 principal; fixed worker consumer id. Foreign session, missing/changed return, wrong author or unbound consumer all refuse with zero effects.
module.exports = function makeRunner(M) {
  const { adapter: A, ledger: L, normaliser: N, createLogStore, crypto } = M;
  const sha = b => crypto.createHash('sha256').update(b).digest('hex');
  const tEq = (a, b) => { const x = Buffer.from(String(a)), y = Buffer.from(String(b)); return x.length === y.length && crypto.timingSafeEqual(x, y); };
  const enc = s => encodeURIComponent(s).replace(/'/g, "''");
  function mkIo(C, http, rt) { // SharePoint REST primitives. Create-only = Files/add(overwrite=false). UNVERIFIED on this tenant until the native probe passes.
    const base = C.sp.siteUrl + '/_api/web/';
    const hdr = { Accept: 'application/json;odata=nometadata' };
    const folderOf = d => C.sp.folders[d] || (() => { throw new Error('IO_UNKNOWN_DIR'); })();
    const rawPost = async (p, wire) => { const i = p.lastIndexOf('/'); try { const r = await http({ cred: 'sp_write', method: 'POST', url: base + `GetFolderByServerRelativeUrl('${enc(folderOf(p.slice(0, i)))}')/Files/add(url='${enc(p.slice(i + 1))}',overwrite=false)`, headers: { ...hdr, 'Content-Type': 'text/plain' }, body: wire }); return { status: Number(r.status), text: r.text }; } catch (e) { if (/REPLAY_DIVERGED/.test(String(e && e.message))) throw e; return { status: 0, text: '' }; } };
    const rawRead = async p => { const i = p.lastIndexOf('/'); try { const r = await http({ cred: 'sp_read', method: 'GET', url: base + `GetFileByServerRelativeUrl('${enc(folderOf(p.slice(0, i)) + '/' + p.slice(i + 1))}')/$value`, headers: {} }); return { status: Number(r.status), text: r.text }; } catch (e) { if (/REPLAY_DIVERGED/.test(String(e && e.message))) throw e; return { status: 0, text: '' }; } };
    // v5: create-once with ambiguous-outcome reconciliation (read-only; never a second POST). Native execution id comes from the server runtime, never the webhook body.
    const reconcile = M.createReconciler({ post: rawPost, read: rawRead, sleep: rt.sleep, executionId: rt.executionId });
    return {
      async list(d) { return listAllPages(q => http({ cred: 'sp_read', method: 'GET', url: q, headers: hdr }), { firstUrl: base + `GetFolderByServerRelativeUrl('${enc(folderOf(d))}')/Files?$select=Name&$top=5000` }); },
      async read(p) { const i = p.lastIndexOf('/'); const r = await http({ cred: 'sp_read', method: 'GET', url: base + `GetFileByServerRelativeUrl('${enc(folderOf(p.slice(0, i)) + '/' + p.slice(i + 1))}')/$value`, headers: {} }); if (r.status !== 200) throw new Error('IO_READ_' + r.status); return r.text; },
      async author(p) { const i = p.lastIndexOf('/'); const r = await http({ cred: 'sp_read', method: 'GET', url: base + `GetFileByServerRelativeUrl('${enc(folderOf(p.slice(0, i)) + '/' + p.slice(i + 1))}')?$select=Author/LoginName&$expand=Author`, headers: hdr }); if (r.status !== 200) throw new Error('IO_AUTHOR_' + r.status); const a = JSON.parse(r.text).Author; return a && typeof a.LoginName === 'string' ? a.LoginName : null; },
      async createOnly(p, content) { return reconcile(p, content); } };
  }
  const claimsOf = (io, C) => ({ async create(key) { if (!/^[A-Za-z0-9_]+$/.test(key)) throw new Error('CLAIM_NAME'); return io.createOnly('CLAIMS/' + key + '.json', JSON.stringify({ k: key, at: 'claim' })); } });
  const LCFG = C => ({ epoch: C.ledger.epoch, unitNano: 1e7, slotCount: C.ledger.slotCount, jobCapNano: 25e7, indexScope: C.ledger.indexScope, requireIndependentAcceptance: C.requireIndependentAcceptance === true });
  // ---- provider transport (job mode only). Cost is trusted only after a TERMINAL readback; a non-terminal poll returns null (untrusted -> reservation retained).
  function mkTransport(C, http, sleep, fresh) {
    const H = { 'anthropic-beta': 'managed-agents-2026-04-01', 'anthropic-version': '2023-06-01', 'content-type': 'application/json' };
    const call = async (method, path, body) => http({ cred: 'anthropic', method, url: 'https://api.anthropic.com' + path, headers: H, body: body === undefined ? undefined : JSON.stringify(body) });
    return {
      async createAndRun(req) { const t = fresh(); if (t !== null && !(t < Date.parse(C.latestStartUtc))) throw new Error('EXPIRED_AT_EGRESS'); /* fresh clock at the instant of the first live provider request; null while replaying a recorded phase */ const { initial_events, ...create } = req; const r = await call('POST', '/v1/sessions', create); if (r.status !== 200 && r.status !== 201) throw new Error('CREATE_' + r.status); const s = JSON.parse(r.text);
        const e = await call('POST', '/v1/sessions/' + encodeURIComponent(s.id) + '/events', { events: initial_events }); if (e.status < 200 || e.status >= 300) throw new Error('EVENTS_POST_' + e.status); return { id: s.id }; },
      async readback(sid,expectedPayloadSha) { // v4: poll the EVENTS; final only when the last event is the idle event carrying a stop reason (an early idle before the run starts is not final). Then ONE session read (usage is final once idle is recorded).
        for (let i = 0; i < C.poll.maxAttempts; i++) { const ev = await call('GET', '/v1/sessions/' + encodeURIComponent(sid) + '/events?order=asc&limit=100'); if (ev.status !== 200) return null; const evj = JSON.parse(ev.text); const d = evj && Array.isArray(evj.data) ? evj.data : []; const last = d[d.length - 1];
          if (last && last.type === 'session.status_idle' && last.stop_reason) { const r = await call('GET', '/v1/sessions/' + encodeURIComponent(sid)); if (r.status !== 200) return null; const s = JSON.parse(r.text); if (s.id !== sid) return null; if (s.status === 'idle') return N.normaliseReadback(s,evj,true,expectedPayloadSha); }
          await sleep(C.poll.waitMs); }
        return null; } }; // authenticated = HTTP 200 with the n8n credential AND echoed session id, decided here, never from payload
  }
  function roleBinding(C,which) {
    if (!C.roleBindings) return null;
    const P=(C.jobs[which]&&C.jobs[which].provider)||C.provider;
    const ids={optimise:['agent_01T1pkW1VFQiJQrK81geaJeF','claude-opus-5-5'],build:['agent_01LtccmRUPPNTWDYGysntFY2','claude-sonnet-5-5'],operate:['agent_01ADgNBFAMsgYSp1GAcE8STz','claude-haiku-5-5']};
    const rows=Object.entries(C.roleBindings).filter(([key,r])=>ids[key]&&r&&r.agentId===ids[key][0]&&r.model===ids[key][1]&&r.agentId===P.agentId&&r.agentVersion===P.agentVersion&&r.agentVersion===1&&r.environmentId===P.envId&&r.environmentId==='env_01Qizy8V9omwfdAafpKA6DTH'&&typeof r.workspace==='string'&&r.workspace.length>0);
    if(C.requireIndependentAcceptance!==true||rows.length!==1)throw Error('RELEASE_ROLE_BINDING_MISMATCH');
    return {...rows[0][1],key:rows[0][0]};
  }
  function jobSpec(C, which, extra) { const j = C.jobs[which]; if (sha(j.inputText) !== j.inputSha256) throw new Error('INPUT_HASH_MISMATCH');
    const r=roleBinding(C,which); return { agent_key:r?r.key:'haiku', ...(r?{role:r.key,model:r.model,workspace:r.workspace}:{}), budget_cents:25, instructions: j.instruction + '\n\n' + j.inputText, ledger: { wave_id: j.waveId, work_object_id: C.ledger.workObjectId, expected_return: j.expectedReturn, consumed_state_revision: C.ledger.stateRevision }, ...extra }; }
  function adapterCfg(C, tokenSha, which) { const P = (C.jobs[which] && C.jobs[which].provider) || C.provider; const r=roleBinding(C,which),key=r?r.key:'haiku'; return {allow:{[key]:{agent_id:P.agentId,version:P.agentVersion,env_id:P.envId}},...(r?{releaseRole:{key,model:r.model,workspace:r.workspace}}:{}),tokenSha256:tokenSha,expiresAtMs:Date.parse(C.latestStartUtc),releaseId:C.releaseId}; }
  // v5 item 5: with returnNaming 'job' the return file is named by the registered job id (traceable to the Work Object job); default stays the Stage 1-3 fixture pattern.
  const retName = (C, which, sid) => (C.returnNaming === 'job' && C.jobs && C.jobs[which] && /^[A-Za-z0-9_.-]{1,80}$/.test(String(C.jobs[which].jobId || ''))) ? `RETURN_D007_SC09_${C.jobs[which].jobId}__${sid}.md` : `RETURN_D007_SC09_FIXTURE_${which}_${sid}.md`;
  async function fileReturn(io, C, which, r, text) { const name = 'RETURNS/' + retName(C, which, r.sessionId); const c = await io.createOnly(name, text); const rb = await io.read(name); return { name, create: c, sha256: sha(rb), matchesLedgerHash: sha(rb) === r.hash }; } // file bytes ARE the provider final message, so the file hash equals the ledger return hash
  // v5: Work Object job register + capability/intelligence resolver. Documents are read by exact path from the Work Object (folder key WO) and hash-checked against release pins before any claim, ledger write or provider call.
  // Frozen acceptance set: only a file whose hash is pinned in the release register config may define it. Never body, webhook or producer input.
  async function expectedFor(io, R, slot) {
    const path = R.paths.expectedBindings, pin = R.pins.expectedBindings;
    if (typeof path !== 'string' || !path || !/^[0-9a-f]{64}$/.test(pin || '')) throw Error('EXPECTED_BINDINGS_UNPINNED');
    const text = await io.read(path);
    if (M.crypto.createHash('sha256').update(text, 'utf8').digest('hex') !== pin) throw Error('EXPECTED_BINDINGS_HASH_MISMATCH');
    let all; try { all = JSON.parse(text); } catch { throw Error('EXPECTED_BINDINGS_INVALID'); }
    if (!all || !Object.hasOwn(all, slot) || !Array.isArray(all[slot])) throw Error('EXPECTED_BINDINGS_SLOT_MISSING');
    return all[slot];
  }
  async function materialise(C, io) { const R = C.register; if (!R || !R.paths || !R.pins || !R.inputPaths || !Array.isArray(R.allowAgents)) throw new Error('REGISTER_CONFIG_INVALID');
    const docs = { register: await io.read(R.paths.register), manifest: await io.read(R.paths.manifest), anchor: await io.read(R.paths.anchor) };
    const texts = {}; for (const n of Object.keys(R.inputPaths).slice(0, 10)) texts[n] = await io.read(R.inputPaths[n]);
    const specs = M.resolve.discoverSpecs(docs.register, R.pins.register); const signedKeys = C.requireIndependentAcceptance === true && C.trust && C.trust.d009Keys && typeof C.trust.d009Keys === 'object' && Object.keys(C.trust.d009Keys).length && M.discoverSigned ? C.trust.d009Keys : null; if (C.requireIndependentAcceptance === true && Object.keys(specs).length && !signedKeys) throw Error('SIGNED_DISCOVERY_REQUIRED'); const discovered = {}; for (const [n, sp] of Object.entries(specs)) discovered[n] = signedKeys ? await M.discoverSigned.discoverAcceptedSigned(io, sp, { trust: signedKeys, producerIds: (C.trust && C.trust.producerIds) || [], expectedAccepted: await expectedFor(io, R, n) }) : await M.discover.discoverAccepted(io, sp, { trusted: (C.trust && C.trust.d009Principals) || [], releaseIds: R.discoverReleaseIds });
    const out = M.resolve.resolveSlots(docs, R.pins, texts, { workObjectId: C.ledger.workObjectId, allowAgents: R.allowAgents, anchorId: R.anchorId, discovered });
    const jobs = { ...C.jobs }; for (const k of ['A', 'B']) { if (!out[k]) continue; const o = out[k]; jobs[k] = { ...C.jobs[k], waveId: o.waveId, expectedReturn: o.expectedReturn, instruction: o.instruction, inputText: o.inputText, inputSha256: o.inputSha256, provider: o.provider, jobId: o.jobId, capability: o.capability }; }
    return { ...C, jobs, provenance: { ...out.provenance, A: out.A && { jobId: out.A.jobId, capability: out.A.capability, provider: out.A.provider, inputs: out.A.inputs }, B: out.B && { jobId: out.B.jobId, capability: out.B.capability, provider: out.B.provider, inputs: out.B.inputs } } }; }
  async function main(ctx) {
    const {body,http,sleep,now}=ctx; let C=ctx.C; const mode=body&&body.mode;
    const fresh=()=>{if(typeof ctx.fresh!=='function')throw Error('TRUSTED_FRESH_CLOCK_REQUIRED');const t=ctx.fresh();if(t===null&&ctx.replayVerified===true)return null;if(!Number.isSafeInteger(t)||t<0)throw Error('TRUSTED_FRESH_CLOCK_INVALID');return t;};
    if(['job','continue'].includes(mode)){try{const n=typeof now==='function'?now():null;if(!Number.isSafeInteger(n)||n<0)throw Error('TRUSTED_CLOCK_INVALID');const t=fresh();if(t!==null&&(!Number.isFinite(Date.parse(C.latestStartUtc))||t>=Date.parse(C.latestStartUtc)))return {status:'REFUSED',refusal:'EXPIRED_BEFORE_CLAIM',providerCalls:0};}catch(e){return {status:'REFUSED',refusal:e.message,providerCalls:0};}} const io = mkIo(C, http, { sleep, executionId: ctx.executionId }); const store = createLogStore(io, 'LEDGER'); const cfg = LCFG(C);
    if (C.requireIndependentAcceptance === true && ['job','continue','close','close_failure'].includes(mode)) {
      if (typeof M.observeAcceptance !== 'function' || typeof M.authoriseGoal !== 'function') return { status:'HELD', refusal:'TRUSTED_GOAL_BINDINGS_UNAVAILABLE', providerCalls:0 };
      try { if (await M.authoriseGoal({ C, mode }) !== true) return { status:'REFUSED', refusal:'GOAL_RELEASE_NOT_VERIFIED', providerCalls:0 }; } catch { return { status:'HELD', refusal:'GOAL_RELEASE_UNAVAILABLE', providerCalls:0 }; }
    }
    if (mode !== 'continue' && ctx.entry !== 'admin') return { status: 'REFUSED', refusal: 'ENTRY_NOT_ADMIN' };
    if (typeof body.token !== 'string' && mode !== 'continue') return { status: 'REFUSED', refusal: 'TOKEN_MISSING' };
    if (C.register && (mode === 'job' || mode === 'continue' || mode === 'resolve' || (['close','close_failure'].includes(mode) && cfg.requireIndependentAcceptance))) { try { C = await materialise(C, io); } catch (e) { return { status: 'REFUSED', refusal: 'RESOLVE_' + String(e && e.message).replace(/^RESOLVE_/, '').slice(0, 80) }; } }
    if (cfg.requireIndependentAcceptance && ['job','continue','close','close_failure'].includes(mode)) {
      try { if (await M.authoriseGoal({ C, mode, resolved:true }) !== true) return {status:'REFUSED',refusal:'RESOLVED_GOAL_RELEASE_NOT_VERIFIED',providerCalls:0}; } catch { return {status:'HELD',refusal:'GOAL_RELEASE_UNAVAILABLE',providerCalls:0}; }
    }
    if (mode === 'resolve') { if (!C.register) return { status: 'REFUSED', refusal: 'NO_REGISTER_CONFIGURED' }; if (!tEq(sha(body.token), C.probeTokenSha256)) return { status: 'REFUSED', refusal: 'TOKEN_INVALID' };
      return { status: 'RESOLVE_OK', providerCalls: 0, ledgerWrites: 0, provenance: C.provenance, slots: { A: C.jobs.A && { jobId: C.jobs.A.jobId, provider: C.jobs.A.provider, inputSha256: C.jobs.A.inputSha256 }, B: C.jobs.B && { jobId: C.jobs.B.jobId, provider: C.jobs.B.provider, inputSha256: C.jobs.B.inputSha256 } } }; }
    if (mode === 'probe') { if (!tEq(sha(body.token), C.probeTokenSha256)) return { status: 'REFUSED', refusal: 'TOKEN_INVALID' };
      const t0 = now(); await sleep(50); return { status: 'PROBE_OK', providerCalls: 0, sha256_abc: sha('abc'), sleepMs: now() - t0, ledgerHash: sha(M.ledgerBytes || ''), ledgerPinned: M.ledgerBytes ? sha(M.ledgerBytes) === C.pins.ledger : null, list: (await io.list('LEDGER')).length, claimsList: (await io.list('CLAIMS')).length }; }
    if (mode === 'f02') { if (!tEq(sha(body.token), C.probeTokenSha256)) return { status: 'REFUSED', refusal: 'TOKEN_INVALID' };
      const id = String(body.id || ''); if (!/^SYNF02[A-Za-z0-9]{6,40}$/.test(id)) return { status: 'REFUSED', refusal: 'F02_ID_FORMAT' }; // synthetic identities only, never the production epoch
      const sc = { ...cfg, epoch: id, indexScope: id }; const out = { status: 'F02_STEP', id, op: body.op, providerCalls: 0 };
      const synJob = n => ({ wave_id: id + ':' + n, work_object_id: 'WO-SYN', consumed_state_revision: 1, expected_return: 'R-' + n });
      if (body.op === 'admit') { try { const r = await L.admit(store, synJob(body.n || 'a'), 25e7, sc); out.result = { admitted: true, jobName: r.jobName, gen: r.gen }; } catch (e) { out.result = { admitted: false, err: e.message }; } return out; }
      if (body.op === 'put') { const g = await store.get(id + '_RAW'); out.result = await store.put(id + '_RAW', 'w:' + String(body.writer), g ? g.ver : null); out.sawVer = g && g.ver; return out; }
      if (body.op === 'stale') { out.result = await store.put(id + '_RAW', 'stale', 'v0001'); return out; }
      if (body.op === 'claim') { out.result = await claimsOf(io, C).create(id + '_c_' + String(body.key)); return out; }
      if (body.op === 'ledger') { const J = async n => L.admit(store, synJob(n), 25e7, sc); const snap = async () => L.snapshot(store, sc);
        const r = out.steps = {}; const a1 = await J('a'); r.admitA = !!a1.jobName; try { await J('b'); r.admitB_whileAInFlight = 'ADMITTED'; } catch (e) { r.admitB_whileAInFlight = e.message; }
        await L.start(store, a1, sc); r.settleNullRetains = (await L.settle(store, a1, null, sc)).state; try { await J('c'); r.admitC_priorLiability = 'ADMITTED'; } catch (e) { r.admitC_priorLiability = e.message; }
        const s = await snap(); r.heldAfterRetain = s.held; out.cap = s.cap; return out; }
      if (body.op === 'corrupt') { await io.createOnly('LEDGER/' + id + '_CC__v0001.json', JSON.stringify({ v: 1, prev_sha256: null, body: 'x' })); await io.createOnly('LEDGER/' + id + '_CC__v0003.json', '{}'); try { await store.get(id + '_CC'); out.result = 'READ_ACCEPTED'; } catch (e) { out.result = e.message; } return out; }
      if (body.op === 'ambiguous') { const real = io.createOnly; const wrapped = { ...io, async createOnly(p, c) { await real(p, c); throw new Error('net_after_write'); } }; const s2 = createLogStore(wrapped, 'LEDGER'); let thrown = null; try { await s2.put(id + '_AMB', 'x', null); } catch (e) { thrown = e.message; } const g = await store.get(id + '_AMB'); out.result = { thrown, applied: !!g }; return out; }
      if (body.op === 'caps') { const sc2 = { ...sc, slotCount: 50, jobCapNano: 25e7 }; const r = out.steps = {}; const J = async (n, c) => L.admit(store, synJob(n), c * 1e7, sc2); try { await J('over', 26); r.over26 = 'ADMITTED'; } catch (e) { r.over26 = e.message; }
        const a1 = await J('a', 25); await L.start(store, a1, sc2); r.settleA = (await L.settle(store, a1, 25e7, sc2)).state; const b1 = await J('b', 25); await L.start(store, b1, sc2); r.settleB = (await L.settle(store, b1, 25e7, sc2)).state; try { await J('c', 25); r.third = 'ADMITTED'; } catch (e) { r.third = e.message; } r.held = (await L.snapshot(store, sc2)).held; return out; }
      if (body.op === 'author') { const pth = String(body.path || ''); if (!/^(RETURNS|LEDGER|CLAIMS)\/[A-Za-z0-9_.-]{3,200}$/.test(pth)) return { status: 'REFUSED', refusal: 'F02_PATH' }; out.result = { author: await io.author(pth) }; return out; }
      if (body.op === 'verify') { const g = await store.get(id + '_RAW'); const names = (await io.list('LEDGER')).filter(n => n.startsWith(id + '_RAW__v')); out.result = { ver: g && g.ver, files: names.sort() }; return out; }
      return { status: 'REFUSED', refusal: 'F02_OP' }; }
    if (mode === 'auth_read') {
      if (typeof body.token !== 'string' || !tEq(sha(body.token), C.probeTokenSha256) || C.gates.authReadAllowed !== true) return { status: 'REFUSED', refusal: 'AUTH_READ_GATE', providerCalls: 0 };
      // Agent and environment are independently versioned resources. No caller-selected destinations.
      const roles = [
        ['optimise','opus','agent_01T1pkW1VFQiJQrK81geaJeF'],
        ['build','sonnet','agent_01LtccmRUPPNTWDYGysntFY2'],
        ['operate','haiku','agent_01ADgNBFAMsgYSp1GAcE8STz']
      ];
      const bindings=[]; let providerCalls=0;
      const fail=(reason,role,httpStatus)=>({status:'HELD',reason,role,...(Number.isInteger(httpStatus)?{httpStatus}:{}),bindings,providerCalls,fundingVerified:false,paidAdmission:false});
      const headers={'anthropic-beta':'managed-agents-2026-04-01','anthropic-version':'2023-06-01'};
      async function read(path) {
        providerCalls++;
        let r;try {r=await http({cred:'anthropic',method:'GET',url:'https://api.anthropic.com'+path,headers});}catch{return {error:'TRANSPORT_UNCONFIRMED'};}
        if(!r||r.status!==200)return {error:'READ_NOT_CONFIRMED',httpStatus:r&&r.status};
        try{return {value:JSON.parse(r.text),httpStatus:r.status};}catch{return {error:'RESPONSE_INVALID',httpStatus:r.status};}
      }
      for(const [role,family,id] of roles){
        const a=await read('/v1/agents/'+encodeURIComponent(id));if(a.error)return fail(a.error,role,a.httpStatus);
        const x=a.value,model=x?.model?.id;
        if(!x||x.type!=='agent'||x.id!==id||x.archived_at!==null||!Number.isSafeInteger(x.version)||x.version<1||typeof model!=='string'||!new RegExp('^claude-'+family+'-[A-Za-z0-9.-]+$').test(model))return fail('AGENT_BINDING_MISMATCH',role,a.httpStatus);
        bindings.push({role,agentId:id,version:x.version,model,environmentId:null,environmentObserved:false,bindingComplete:false});
      }
      // Separate existing-environment identities must come from the release-bound config, not agent response or request body.
      // This branch observes resources only; even successful reads are not a release, a funding check or a paid entitlement.
      for(const row of bindings){
        const env=C.readbackEnvironmentPins?.[row.role];
        if(typeof env!=='string'||!/^env_[A-Za-z0-9_-]{1,128}$/.test(env))continue;
        const e=await read('/v1/environments/'+encodeURIComponent(env));if(e.error)return fail(e.error,row.role,e.httpStatus);
        const v=e.value;
        if(!v||v.type!=='environment'||v.id!==env||v.archived_at!==null||!['cloud','self_hosted'].includes(v.config?.type))return fail('ENVIRONMENT_BINDING_MISMATCH',row.role,e.httpStatus);
        row.environmentId=env;row.environmentObserved=true;row.environmentType=v.config.type;row.bindingComplete=true;
      }
      return {status:bindings.every(x=>x.bindingComplete)?'AUTH_READ_BINDINGS_OBSERVED':'HELD',reason:bindings.every(x=>x.bindingComplete)?'NONE':'RELEASE_ENVIRONMENT_PINS_REQUIRED',bindings,providerCalls,fundingVerified:false,paidAdmission:false};
    }

    const T = C.trust || {}; const CONT = C.continuation || { mode: 'none' };
    const jobKeyOf = which => L.jobKey({ wave_id: C.jobs[which].waveId, work_object_id: C.ledger.workObjectId, consumed_state_revision: C.ledger.stateRevision, expected_return: C.jobs[which].expectedReturn });
    const receiptName = which => cfg.epoch + '_RECEIPT_' + which;
    // Everything below is read-only and runs BEFORE any consumption, claim or provider call.
    async function verifyReturn(which) {
      const snap = await L.snapshot(store, cfg); const aName = cfg.epoch + '_' + jobKeyOf(which); const ret = snap.returns[aName];
      if (!snap.jobs[aName] || !ret || ret.verified !== true) return { refusal: which + '_NOT_VERIFIED' };
      const rcR = await store.get(receiptName(which)); if (!rcR) return { refusal: which + '_RECEIPT_ABSENT' }; let rc; try { rc = JSON.parse(rcR.body); } catch { return { refusal: which + '_RECEIPT_CORRUPT' }; }
      if (rc.release_id !== C.releaseId || rc.job_name !== aName || rc.gen !== ret.gen || rc.return_hash !== ret.hash || !/^sesn_[A-Za-z0-9]+$/.test(rc.session_id || '') || rc.return_file !== retName(C, which, rc.session_id)) return { refusal: which + '_RECEIPT_MISMATCH' };
      if (cfg.requireIndependentAcceptance) {
        // The runner must observe the same actual return independently of the observer.
        // Native REST currently supplies text; this is a UTF-8 byte comparison, not a binary transport proof.
        let rfBytes; try { const names = await io.list('RETURNS'); if (!names.includes(rc.return_file)) return { refusal: which + '_RETURN_FILE_MISSING' }; const raw = await io.read('RETURNS/' + rc.return_file); if (typeof raw !== 'string') return { refusal: which + '_RETURN_FILE_UNREADABLE' }; rfBytes = Buffer.from(raw, 'utf8'); } catch { return { refusal: which + '_RETURN_FILE_UNREADABLE' }; }
        if (sha(rfBytes) !== ret.hash || sha(rfBytes) !== rc.return_file_sha256) return { refusal: which + '_RETURN_FILE_CHANGED' };
        // The injected observer must resolve the released trust registry, preregistered criteria and raw immutable bytes. Never use webhook fields as observations.
        let obs; try { obs = await M.observeAcceptance({ C, which, jobName:aName, gen:ret.gen, receiptName:receiptName(which), receipt:rc, returnName:rc.return_file, returnHash:ret.hash, consumer:T.workerConsumerId }); } catch { return { refusal:which+'_TRUSTED_OBSERVATION_UNAVAILABLE' }; }
        if (obs === null) return { refusal:which+'_ACCEPTANCE_MARKER_ABSENT' };
        if (!obs || !Buffer.isBuffer(obs.receiptBytes) || sha(obs.receiptBytes) !== sha(rcR.body) || obs.binding?.releaseId !== C.releaseId) return { refusal:which+'_OBSERVATION_RECEIPT_MISMATCH' };
        if (!Buffer.isBuffer(obs.job?.return_bytes) || !obs.job.return_bytes.equals(rfBytes)) return { refusal:which+'_OBSERVATION_RETURN_MISMATCH' };
        const verdict = L.inspectAcceptance(snap, {jobName:aName,gen:ret.gen}, obs, T.workerConsumerId);
        if (verdict !== 'OK') return { refusal:which+'_'+verdict };
        return {ok:true,aName,ret,rc,obs};
      }
      let rfBytes; try { const names = await io.list('RETURNS'); if (!names.includes(rc.return_file)) return { refusal: which + '_RETURN_FILE_MISSING' }; rfBytes = await io.read('RETURNS/' + rc.return_file); } catch { return { refusal: which + '_RETURN_FILE_UNREADABLE' }; }
      if (sha(rfBytes) !== ret.hash || sha(rfBytes) !== rc.return_file_sha256) return { refusal: which + '_RETURN_FILE_CHANGED' };
      const mk = 'ACCEPT_SC09_' + which + '_' + ret.hash + '.json'; const names2 = await io.list('RETURNS'); if (!names2.includes(mk)) return { refusal: which + '_ACCEPTANCE_MARKER_ABSENT' };
      if (!Array.isArray(T.d009Principals) || !T.d009Principals.length) return { refusal: 'D009_PRINCIPAL_NOT_CONFIGURED' };
      const author = await io.author('RETURNS/' + mk); if (!author || !T.d009Principals.includes(author)) return { refusal: which + '_ACCEPTANCE_AUTHOR_UNTRUSTED' };
      let m; try { m = JSON.parse(await io.read('RETURNS/' + mk)); } catch { return { refusal: which + '_ACCEPTANCE_MARKER_CORRUPT' }; }
      if (m.verdict !== 'ACCEPTED' || m.session_id !== rc.session_id || m.return_hash !== ret.hash || m.return_file_sha256 !== rc.return_file_sha256 || m.job_name !== aName || m.gen !== ret.gen || m.release_id !== C.releaseId) return { refusal: which + '_ACCEPTANCE_MARKER_MISMATCH' };
      return { ok: true, aName, ret, rc };
    }
    async function verifyA() { return verifyReturn('A'); }
    async function runB(consumer) {
      if (typeof consumer !== 'string' || consumer !== T.workerConsumerId || !/^[A-Za-z0-9_.:-]{3,64}$/.test(consumer)) return { status: 'REFUSED', refusal: 'CONSUMER_NOT_BOUND' };
      const v = await verifyA(); if (!v.ok) return { status: 'REFUSED', refusal: v.refusal };
      const { aName, ret, rc } = v;
      if (!cfg.requireIndependentAcceptance && ret.consumed === null) { const cs = await L.consumeReturn(store, { jobName: aName, gen: ret.gen }, consumer, cfg); if (cs.state !== 'CONSUMED') return { status: 'REFUSED', refusal: 'A_CONSUME_' + cs.state }; } // durable consumed marker: only after the binding above, only under the bound worker consumer id
      else if (ret.consumed !== null && ret.consumed !== consumer) return { status: 'REFUSED', refusal: 'A_CONSUMED_BY_OTHER' };
      const token = 'CONT:' + rc.session_id + ':' + ret.hash; const pred = { jobName: aName, gen: ret.gen };
      return runJob('B', token, sha(token), { ...L, admit: (s, j, b, c) => L.admitNext(s, pred, j, b, c, cfg.requireIndependentAcceptance ? {obs:v.obs,consumer} : undefined) });
    }
    // Terminal B is a separate accepted return, not just a completed provider call.
    // Same immutable return/receipt/independent acceptance checks as A. No third job.
    async function closeB(consumer) {
      if (typeof consumer !== 'string' || consumer !== T.workerConsumerId || !/^[A-Za-z0-9_.:-]{3,64}$/.test(consumer)) return { status: 'REFUSED', refusal: 'CONSUMER_NOT_BOUND' };
      const a = await verifyA(); if (!a.ok || a.ret.consumed !== consumer) return { status: 'REFUSED', refusal: 'A_NOT_ACCEPTED_AND_CONSUMED' };
      const b = await verifyReturn('B'); if (!b.ok) return { status: 'REFUSED', refusal: b.refusal };
      const c = cfg.requireIndependentAcceptance ? await L.acceptAndConsume(store,{jobName:b.aName,gen:b.ret.gen},b.obs,consumer,cfg) : await L.consumeReturn(store, { jobName: b.aName, gen: b.ret.gen }, consumer, cfg);
      if (!['CONSUMED', 'ALREADY_CONSUMED'].includes(c.state)) return { status: 'REFUSED', refusal: 'B_CONSUME_' + c.state };
      const snap = await L.snapshot(store, cfg); const ar = snap.returns[a.aName], br = snap.returns[b.aName];
      if (!ar || !br || ar.consumed !== consumer || br.consumed !== consumer || ar.hash !== a.ret.hash || br.hash !== b.ret.hash || ar.gen !== a.ret.gen || br.gen !== b.ret.gen) return { status: 'HELD', refusal: 'FINAL_CONSUMPTION_READBACK_MISMATCH' };
      if (cfg.requireIndependentAcceptance && (!ar.independentAcceptance || !br.independentAcceptance)) return {status:'HELD',refusal:'INDEPENDENT_PROOF_READBACK_MISSING'};
      return { status: 'ACCEPTED_AND_CONSUMED', cycles: 2, A: a.rc.session_id, B: b.rc.session_id, consumer, consumeState: c.state };
    }
    async function waitForB(b) {
      if (b.status !== 'RETURNED_VERIFIED' || b.receipt !== 'ok') return { status: 'HELD', refusal: 'B_RETURN_NOT_DURABLY_FILED' };
      for (let i = 0; i < CONT.maxChecks; i++) {
        await sleep(CONT.intervalMs); const c = await closeB(T.workerConsumerId);
        if (c.refusal !== 'B_ACCEPTANCE_MARKER_ABSENT') return c;
      }
      return { status: 'TIMED_OUT_WAITING_FOR_B_ACCEPTANCE', checks: CONT.maxChecks };
    }
    const failureName=which=>cfg.epoch+'_FAILURE_'+which;
    async function closeFailure(which){
      if(!['A','B'].includes(which)||!cfg.requireIndependentAcceptance||typeof M.observeFailureDisposition!=='function'||typeof M.verifyFailureDisposition!=='function')return {status:'HELD',refusal:'TRUSTED_FAILURE_DISPOSITION_UNAVAILABLE',providerCalls:0};
      const jobName=cfg.epoch+'_'+jobKeyOf(which),snap=await L.snapshot(store,cfg),j=snap.jobs[jobName];if(!j)return {status:'HELD',refusal:'FAILURE_JOB_NOT_FOUND',providerCalls:0};
      let raw;try{raw=await store.get(failureName(which));}catch{return {status:'HELD',refusal:'FAILURE_RECEIPT_READ_UNAVAILABLE',providerCalls:0}}
      const custody=j.terminalFailureReceipt;
      if(!raw&&custody&&j.st==='SETTLED'){
        try{await store.put(failureName(which),custody,null);}catch{}
        try{raw=await store.get(failureName(which));}catch{return {status:'HELD',refusal:'FAILURE_RECEIPT_READ_UNAVAILABLE',providerCalls:0}}
        if(!raw)return {status:'HELD',refusal:'FAILURE_RECEIPT_NOT_DURABLE',providerCalls:0};
      }
      if(!raw)return {status:'HELD',refusal:'FAILURE_RECEIPT_ABSENT',providerCalls:0};
      if(custody&&raw.body!==custody)return {status:'HELD',refusal:'FAILURE_RECEIPT_CUSTODY_CONFLICT',providerCalls:0};
      let f;try{f=JSON.parse(raw.body)}catch{return {status:'HELD',refusal:'FAILURE_RECEIPT_INVALID',providerCalls:0}}
      if(f.jobName!==jobName||f.gen!==j.gen||f.releaseId!==C.releaseId||f.actualNano!==j.actualNano||f.evidenceHash!==j.costEvidenceHash||sha(JSON.stringify(f.evidence))!==f.evidenceHash)return {status:'HELD',refusal:'FAILURE_RECEIPT_BINDING',providerCalls:0};
      let obs;try{obs=await M.observeFailureDisposition({C,which,receipt:f,receiptHash:sha(raw.body),consumer:T.workerConsumerId});}catch{return {status:'HELD',refusal:'FAILURE_OBSERVATION_UNAVAILABLE',providerCalls:0}}
      if(!obs||obs.consumer!==T.workerConsumerId||obs.releaseId!==C.releaseId||obs.receiptHash!==sha(raw.body))return {status:'HELD',refusal:'INDEPENDENT_FAILURE_DISPOSITION_PENDING',providerCalls:0};
      const ev={sessionId:f.sessionId,reason:f.reason,evidenceHash:f.evidenceHash,dispositionHash:obs.dispositionHash,actualNano:f.actualNano,releaseId:C.releaseId,reviewer:obs.reviewer,consumer:T.workerConsumerId};
      const outcome=await L.closeTerminalFailure(store,{jobName,gen:j.gen},ev,cfg,async(e,bind)=>await M.verifyFailureDisposition({C,which,receipt:f,receiptHash:sha(raw.body),observation:obs,evidence:e,binding:bind})===true);
      return {status:outcome.state,providerCalls:0,acceptedCycles:0};
    }
    async function runJob(which, token, tokenSha, ledger) {
      if (cfg.requireIndependentAcceptance) { try { if (await M.authoriseGoal({C,mode:'admit',which,resolved:true}) !== true) return {status:'REFUSED',refusal:'JOB_RELEASE_NOT_VERIFIED',providerCalls:0}; } catch { return {status:'HELD',refusal:'GOAL_RELEASE_UNAVAILABLE',providerCalls:0}; } }
      let role;try{role=roleBinding(C,which)}catch(e){return {status:'REFUSED',refusal:e.message,providerCalls:0};} const job=jobSpec(C,which,{token}); let lastText = null; const tr = mkTransport(C, http, sleep, fresh); const transport = { async createAndRun(req) { if (cfg.requireIndependentAcceptance && await M.authoriseGoal({C,mode:'egress',which,resolved:true}) !== true) throw Error('EGRESS_RELEASE_NOT_VERIFIED'); return tr.createAndRun(req); }, async readback(sid) { const rb = await tr.readback(sid,role?sha(job.instructions):undefined); lastText = rb && typeof rb.final_message === 'string' ? rb.final_message : null; return rb; } };
      const r = await A.runFixtureSession(job, { store, cfg, config: adapterCfg(C, tokenSha, which), transport, claims: claimsOf(io, C), now, ledger, signedContinuation: cfg.requireIndependentAcceptance && which === 'B' });
      if(r.status==='TERMINAL_FAILURE_SETTLED'){
        const f={...r.failure,releaseId:C.releaseId};const wire=JSON.stringify(f);

        const closed=await closeFailure(which);
        if(['FAILURE_RECEIPT_NOT_DURABLE','FAILURE_RECEIPT_READ_UNAVAILABLE','FAILURE_RECEIPT_CUSTODY_CONFLICT','FAILURE_RECEIPT_ABSENT'].includes(closed.refusal))return {...closed,which,sessionId:r.sessionId,providerCallsMax:1};
        return {...r,which,failureReceiptHash:sha(wire),failureClosure:closed,providerCallsMax:1};
      }
      if (r.status === 'RETURNED_VERIFIED') { try { r.filed = await fileReturn(io, C, which, r, lastText);
        if (r.filed.matchesLedgerHash) { const jn = cfg.epoch + '_' + jobKeyOf(which); const snap = await L.snapshot(store, cfg); const gen = snap.jobs[jn] && snap.jobs[jn].gen; r.receipt = await store.put(receiptName(which), JSON.stringify({ session_id: r.sessionId, job_name: jn, gen, return_hash: r.hash, return_file: r.filed.name.slice('RETURNS/'.length), return_file_sha256: r.filed.sha256, release_id: C.releaseId, ...(role?{role:role.key,agent_id:role.agentId,agent_version:role.agentVersion,model:role.model,workspace:role.workspace,payload_sha256:sha(job.instructions)}:{}), prov: C.provenance || null }), null); } } catch (e) { r.filed = { error: e.message }; } }
      return { ...r, which, providerCallsMax: 1 };
    }
    if (mode === 'continue') { if (ctx.entry !== 'worker' || CONT.mode !== 'worker_webhook') return { status: 'REFUSED', refusal: 'ENTRY_NOT_WORKER' }; // entry is set by the workflow structure (authenticated worker webhook), never by the caller body
      if (!C.gates.providerAllowed) return { status: 'REFUSED', refusal: 'PROVIDER_GATE_CLOSED' }; return runB(body.consumer); }
    if(mode==='close_failure'){if(!tEq(sha(body.token),C.probeTokenSha256)||ctx.entry!=='admin')return {status:'REFUSED',refusal:'FAILURE_CLOSE_GATE',providerCalls:0};return closeFailure(body.which);}
    if (mode === 'close') { if (CONT.mode !== 'self_wait' || !tEq(sha(body.token), C.probeTokenSha256) || C.gates.providerAllowed !== true) return { status: 'REFUSED', refusal: 'CLOSE_GATE' }; return closeB(T.workerConsumerId); }
    if (mode === 'job') { if (ctx.entry !== 'admin') return { status: 'REFUSED', refusal: 'ENTRY_NOT_ADMIN' };
      if (!C.gates.providerAllowed) return { status: 'REFUSED', refusal: 'PROVIDER_GATE_CLOSED' }; // closed until the signed release stage opens it (rebuilt CONFIG, not a runtime flag a caller controls)
      if (!tEq(sha(body.token), C.jobs.A.tokenSha256)) return { status: 'REFUSED', refusal: 'TOKEN_INVALID' };
      const r = await runJob('A', body.token, C.jobs.A.tokenSha256, L);
      if (r.status === 'RETURNED_VERIFIED' && r.receipt === 'ok' && CONT.mode === 'self_wait') { // native continuation: this execution waits (n8n Wait node, persisted) and re-checks; bounded; no schedule, no caller
        for (let i = 0; i < CONT.maxChecks; i++) { await sleep(CONT.intervalMs); const b = await runB(T.workerConsumerId); if (b.refusal !== 'A_ACCEPTANCE_MARKER_ABSENT') { r.continuation = b; if (b.status === 'RETURNED_VERIFIED') r.closure = await waitForB(b); return r; } }
        r.continuation = { status: 'TIMED_OUT_WAITING_FOR_D009_ACCEPTANCE', checks: CONT.maxChecks }; }
      return r; }
    return { status: 'REFUSED', refusal: 'MODE' };
  }
  return { main, mkIo };
};
