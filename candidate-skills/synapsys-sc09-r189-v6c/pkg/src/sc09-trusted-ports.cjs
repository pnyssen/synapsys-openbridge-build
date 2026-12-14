'use strict';
// SC-09 trusted runtime ports (R189 V6C successor). Factory injected with the replay-driver http (credential REFERENCES only: 'sp_read' and read-only 'odoo_read'),
// a trusted clock and the existing ledger/store modules. Nothing here reads a webhook field, a caller assertion, a lock string or a secret.
// Every port re-reads its evidence on every call; nothing is cached across calls.
//  authoriseGoal : Steward-signed (SSHSIG) release SC09_RUNTIME_EFFECT_RELEASE_V2 (strict schema) + approved-decision record + source/config projection digest
//                  + LIVE canonical pointer/state/goal-anchor bytes + LIVE Odoo activation, per-job assignment and credential identity
//                  + (resolved) exact job/input/payload/provider/return binding + (egress) observed ledger START and claim ownership for this execution.
//  observeAcceptance / observeFailureDisposition / verifyFailureDisposition : unchanged evidence model (signed D009 markers, independent re-retrieval).
const HEX64 = /^[0-9a-f]{64}$/;
const EFFECT = { admit: 'ledger_write', job: 'ledger_write', close: 'terminal_closure', close_failure: 'terminal_closure', egress: 'provider_egress', f02: 'no_provider_test' };
const JOB_EFFECT = { admit: 'admit', job: 'admit', egress: 'egress' };
const ODOO_MODELS = {
  x_ss_context_service_activation: ['id', 'x_name', 'x_context_id', 'x_service_catalogue_id', 'x_method_id', 'x_activation_status', 'x_authority_reference', 'x_active'],
  x_ss_dispatch_task: ['id', 'x_task_id', 'x_context_id', 'x_dispatch_status', 'x_return_ref', 'x_target_register'],
  'res.users': ['id', 'login'] };
const K = {
  rel: ['record_type', 'release_id', 'work_object_id', 'state_revision', 'state', 'context', 'service_id', 'method_id', 'activation_id', 'authority_reference', 'decision', 'runner', 'consumers', 'executor', 'lock', 'builder_ids', 'controller_expected_return', 'effects', 'caps', 'odoo', 'issued_utc', 'expires_utc', 'closure_expires_utc', 'jobs', 'no_provider'],
  state: ['pointer_read_path', 'path', 'read_path', 'revision', 'sha256', 'goal_anchor_path', 'goal_anchor_read_path', 'goal_anchor_sha256'],
  context: ['id', 'code'], decision: ['id', 'scope'], runner: ['workflow_id', 'source_projection_sha256'], executor: ['identity'], lock: ['scope'],
  effects: ['ledger_write', 'provider_egress', 'terminal_closure', 'no_provider_test', 'auth_read'],
  caps: ['unit_nano', 'job_cap_cents', 'aggregate_cap_cents'], odoo: ['uid', 'login'],
  nop: ['namespace', 'fixture_prefix', 'ops', 'provider_egress', 'auth_read'],
  job: ['assignment', 'role', 'agent_id', 'agent_version', 'environment_id', 'workspace', 'wave_id', 'job_id', 'input_manifest', 'inputs', 'input_sha256', 'payload_sha256', 'expected_return', 'effects'],
  asg: ['id', 'key', 'target_register'], man: ['path', 'sha256'] };
const SOURCE_PROJECTION_VERSION = 'SC09_SOURCE_CONFIG_PROJECTION_V1';
function canonJson(v) { if (Array.isArray(v)) return '[' + v.map(canonJson).join(',') + ']'; if (v && typeof v === 'object') return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canonJson(v[k])).join(',') + '}'; return JSON.stringify(v); }
// Projection of the installed source+config: every module hash and the whole config, excluding ONLY the release's own digest/signature locators and the decision locator (both depend on the release hash) and the run-time materialised jobs/provenance.
function projectionOf(config, srcSha, crypto) { const c = JSON.parse(JSON.stringify(config)); delete c.jobs; delete c.provenance;
  if (c.authority) { for (const k of ['path', 'sha256', 'sigPath', 'sigSha256']) if (c.authority.release) delete c.authority.release[k]; for (const k of ['path', 'sha256']) if (c.authority.decision) delete c.authority.decision[k]; }
  return crypto.createHash('sha256').update(canonJson({ v: SOURCE_PROJECTION_VERSION, config: c, modules: srcSha || {} })).digest('hex'); }
function createPorts(deps) {
  const { http, crypto, ledger: L, createLogStore, store: S, sshsig, now, fresh, config: baseConfig, srcSha } = deps;
  for (const [k, v] of Object.entries({ http, crypto, L, createLogStore, S, sshsig, now })) if (!v) throw Error('PORTS_DEPENDENCY_MISSING ' + k);
  const sha = b => crypto.createHash('sha256').update(b).digest('hex');
  const enc = s => encodeURIComponent(s).replace(/'/g, "''");
  const fail = c => { throw Error(c); };
  const isObj = o => !!o && typeof o === 'object' && !Array.isArray(o);
  const str = s => typeof s === 'string' && s.length > 0;
  const int = n => Number.isSafeInteger(n);
  const exact = (o, keys) => isObj(o) && Object.keys(o).sort().join('|') === keys.slice().sort().join('|');
  const strictJson = text => { S.noDuplicateKeys(text); let o; try { o = JSON.parse(text); } catch { fail('RECORD_INVALID'); } if (!isObj(o)) fail('RECORD_INVALID'); return o; };
  const clock = egress => { let n = now(); if (!int(n) || n < 0) fail('TRUSTED_CLOCK_INVALID'); if (egress && typeof fresh === 'function') { const f = fresh(); if (f !== null && f !== undefined) { if (!int(f) || f < 0) fail('TRUSTED_CLOCK_INVALID'); n = Math.max(n, f); } } return n; }; // now() is the recorded clock; fresh() is additive and null while replaying history
  function A(C) { const a = C && C.authority; if (!isObj(a) || !isObj(a.release) || !isObj(a.decision) || !isObj(a.activation) || !isObj(a.odoo) || !isObj(a.context)) fail('AUTHORITY_CONFIG_ABSENT');
    for (const k of ['path', 'sha256', 'sigPath', 'sigSha256']) if (!str(a.release[k])) fail('AUTHORITY_CONFIG_INVALID');
    if (!HEX64.test(a.release.sha256) || !HEX64.test(a.release.sigSha256) || !HEX64.test(a.decision.sha256 || '') || !str(a.decision.path) || !str(a.release.namespace) || !/^SHA256:/.test(a.release.stewardFingerprint || '')) fail('AUTHORITY_CONFIG_INVALID');
    if (![a.activation.id, a.activation.serviceId, a.activation.methodId, a.context.id].every(int) || !str(a.activation.reference) || !str(a.context.code) || !/^https:\/\//.test(a.odoo.url || '')) fail('AUTHORITY_CONFIG_INVALID');
    return a; }
  // The config the caller hands in must be the installed config (only jobs/provenance may be materialised at run time).
  function boundConfig(C) { if (!baseConfig) return; const strip = o => { const c = JSON.parse(JSON.stringify(o)); delete c.jobs; delete c.provenance; return canonJson(c); }; if (strip(C) !== strip(baseConfig)) fail('CONFIG_NOT_INSTALLED_CONFIG'); }
  const spBase = C => { if (!C.sp || !str(C.sp.siteUrl) || !isObj(C.sp.folders)) fail('SP_CONFIG_INVALID'); return C.sp.siteUrl + '/_api/web/'; };
  const split = p => { const i = p.lastIndexOf('/'); if (i < 1 || p.includes('..')) fail('SP_PATH_INVALID'); return [p.slice(0, i), p.slice(i + 1)]; };
  const fileUrl = (C, p) => { const [d, f] = split(p); const folder = C.sp.folders[d]; if (!str(folder)) fail('SP_UNKNOWN_DIR'); return spBase(C) + `GetFileByServerRelativeUrl('${enc(folder + '/' + f)}')`; };
  async function spText(C, p, allowAbsent) { const r = await http({ cred: 'sp_read', method: 'GET', url: fileUrl(C, p) + '/$value', headers: {} }); if (r.status === 404 && allowAbsent) return null; if (r.status !== 200 || typeof r.text !== 'string') fail('SP_READ_' + r.status); if (r.text.indexOf(String.fromCharCode(0xfffd)) >= 0) fail('SP_READ_NOT_UTF8_ROUNDTRIP'); return r.text; }
  async function spCreated(C, p) { const r = await http({ cred: 'sp_read', method: 'GET', url: fileUrl(C, p) + '?$select=TimeCreated', headers: { Accept: 'application/json;odata=nometadata' } }); if (r.status !== 200) fail('SP_META_' + r.status); const t = Date.parse(JSON.parse(r.text).TimeCreated); if (!Number.isFinite(t)) fail('SP_META_INVALID'); return t; }
  async function pinned(C, p, pin) { const t = await spText(C, p); if (sha(Buffer.from(t, 'utf8')) !== pin) fail('PIN_MISMATCH'); return t; }
  async function odoo(a, model, id, fields) { if (!ODOO_MODELS[model]) fail('ODOO_MODEL_FORBIDDEN');
    const r = await http({ cred: 'odoo_read', method: 'POST', url: a.odoo.url, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model, domain: [['id', '=', id]], fields: ODOO_MODELS[model], limit: 2 }) });
    if (r.status !== 200) fail('ODOO_READ_' + r.status); let j; try { j = JSON.parse(r.text); } catch { fail('ODOO_INVALID'); }
    if (!j || j.error || !Array.isArray(j.result) || j.result.length !== 1 || j.result[0].id !== id) fail('ODOO_RECORD_ABSENT_OR_AMBIGUOUS'); return j.result[0]; }
  // ---- release schema: strict, exact keys at every level; unknown/absent/mistyped security fields refuse.
  function schemaOk(r) {
    if (!exact(r, K.rel) || r.record_type !== 'SC09_RUNTIME_EFFECT_RELEASE_V2') return false;
    if (!str(r.release_id) || !str(r.work_object_id) || !int(r.state_revision) || !int(r.service_id) || !int(r.method_id) || !int(r.activation_id) || !str(r.authority_reference) || !str(r.controller_expected_return) || !str(r.lock && r.lock.scope)) return false;
    const s = r.state; if (!exact(s, K.state) || !str(s.pointer_read_path) || !str(s.path) || !str(s.read_path) || !int(s.revision) || !HEX64.test(s.sha256) || !str(s.goal_anchor_path) || !str(s.goal_anchor_read_path) || !HEX64.test(s.goal_anchor_sha256)) return false;
    if (!exact(r.context, K.context) || !int(r.context.id) || !str(r.context.code) || !exact(r.decision, K.decision) || !int(r.decision.id) || !str(r.decision.scope)) return false;
    if (!exact(r.runner, K.runner) || !str(r.runner.workflow_id) || !HEX64.test(r.runner.source_projection_sha256) || !exact(r.executor, K.executor) || !str(r.executor.identity) || !exact(r.lock, K.lock)) return false;
    if (!Array.isArray(r.consumers) || !r.consumers.length || !r.consumers.every(str) || !Array.isArray(r.builder_ids) || !r.builder_ids.length || !r.builder_ids.every(str)) return false;
    if (!exact(r.effects, K.effects) || !Object.values(r.effects).every(v => typeof v === 'boolean')) return false;
    if (!exact(r.caps, K.caps) || !int(r.caps.unit_nano) || r.caps.unit_nano < 1 || !int(r.caps.job_cap_cents) || r.caps.job_cap_cents < 1 || !int(r.caps.aggregate_cap_cents) || r.caps.aggregate_cap_cents < r.caps.job_cap_cents) return false;
    if (!exact(r.odoo, K.odoo) || !int(r.odoo.uid) || !str(r.odoo.login) || !str(r.issued_utc) || !str(r.expires_utc) || !str(r.closure_expires_utc)) return false;
    if (!isObj(r.jobs) || !Object.keys(r.jobs).every(k => k === 'A' || k === 'B')) return false;
    for (const j of Object.values(r.jobs)) { if (!exact(j, K.job) || !exact(j.assignment, K.asg) || !int(j.assignment.id) || !str(j.assignment.key) || !str(j.assignment.target_register)) return false;
      if (!str(j.role) || !str(j.agent_id) || !int(j.agent_version) || !str(j.environment_id) || !str(j.workspace) || !str(j.wave_id) || !str(j.job_id) || !str(j.expected_return) || !HEX64.test(j.input_sha256) || !HEX64.test(j.payload_sha256)) return false;
      if (!exact(j.input_manifest, K.man) || !str(j.input_manifest.path) || !HEX64.test(j.input_manifest.sha256) || !isObj(j.inputs) || !Object.keys(j.inputs).length || !Object.values(j.inputs).every(h => HEX64.test(h))) return false;
      if (!Array.isArray(j.effects) || !j.effects.length || !j.effects.every(e => e === 'admit' || e === 'egress') || new Set(j.effects).size !== j.effects.length) return false; }
    const n = r.no_provider; if (!exact(n, K.nop) || !str(n.namespace) || !/^SYNF02[A-Za-z0-9]{0,20}$/.test(n.fixture_prefix) || !Array.isArray(n.ops) || !n.ops.every(str) || n.provider_egress !== false || n.auth_read !== false) return false;
    if (r.effects.no_provider_test && (!n.ops.length || n.provider_egress !== false)) return false;
    if (r.jobs.A && r.jobs.B && r.jobs.A.expected_return === r.jobs.B.expected_return) return false;
    if (Object.values(r.jobs).some(j => j.expected_return === r.controller_expected_return)) return false; // controller and assignment expected returns are separate
    return true; }
  // ---- canonical pointer / state / goal anchor, re-read on every call.
  function pointerMap(text) { const m = {}; for (const line of text.split('\n')) { const i = line.indexOf(': '); if (i < 1) continue; const k = line.slice(0, i), v = line.slice(i + 2).trim(); if (/^[a-z0-9_]+$/.test(k)) { if (Object.hasOwn(m, k)) fail('POINTER_DUPLICATE_KEY'); m[k] = v; } } return m; }
  async function liveState(C, rel) { const s = rel.state; const ptr = pointerMap(await spText(C, s.pointer_read_path));
    if (ptr.work_object_id !== rel.work_object_id) return false;
    if (ptr.canonical_state_path !== s.path || ptr.canonical_state_revision !== String(s.revision) || ptr.canonical_state_sha256 !== s.sha256 || ptr.goal_anchor_path !== s.goal_anchor_path) fail('STATE_POINTER_MOVED'); // pointer moved: local HOLD / re-resolve, never mutate the controller
    const sb = Buffer.from(await spText(C, s.read_path), 'utf8'); if (sha(sb) !== s.sha256) return false; // same revision, different bytes
    let st; try { st = JSON.parse(sb.toString('utf8')); } catch { return false; } if (!isObj(st) || st.state_revision !== s.revision || st.work_object_id !== rel.work_object_id) return false;
    if (sha(Buffer.from(await spText(C, s.goal_anchor_read_path), 'utf8')) !== s.goal_anchor_sha256) return false;
    if (C.ledger && C.ledger.stateRevision !== s.revision) return false; return true; }
  const payloadSha = cj => sha(Buffer.from(String(cj.instruction) + '\n\n' + String(cj.inputText), 'utf8'));
  async function jobBinding(C, a, rel, which, effect) { const J = rel.jobs[which]; if (!J) return false; if (!J.effects.includes(effect)) return false;
    const cj = C.jobs && C.jobs[which]; if (!isObj(cj) || typeof cj.instruction !== 'string' || typeof cj.inputText !== 'string') return false;
    if (cj.waveId !== J.wave_id || cj.jobId !== J.job_id || cj.expectedReturn !== J.expected_return || cj.inputSha256 !== J.input_sha256 || sha(Buffer.from(cj.inputText, 'utf8')) !== J.input_sha256 || payloadSha(cj) !== J.payload_sha256) return false;
    const P = cj.provider || C.provider; /* the same provider the runner will use */ if (!isObj(P) || P.agentId !== J.agent_id || P.agentVersion !== J.agent_version || P.envId !== J.environment_id) return false;
    const rb = C.roleBindings && Object.hasOwn(C.roleBindings, J.role) ? C.roleBindings[J.role] : null; if (!isObj(rb) || rb.agentId !== J.agent_id || rb.agentVersion !== J.agent_version || rb.environmentId !== J.environment_id || rb.workspace !== J.workspace) return false;
    const pv = C.provenance && C.provenance[which]; if (!isObj(pv) || pv.jobId !== J.job_id || !Array.isArray(pv.inputs)) return false;
    const got = {}; for (const i of pv.inputs) { if (!isObj(i) || !str(i.name) || Object.hasOwn(got, i.name)) return false; got[i.name] = i.sha256; } if (canonJson(got) !== canonJson(J.inputs)) return false;
    await pinned(C, J.input_manifest.path, J.input_manifest.sha256);
    const task = await odoo(a, 'x_ss_dispatch_task', J.assignment.id);
    if (task.x_task_id !== J.assignment.key || task.x_context_id !== a.context.code || !['routed', 'in_progress'].includes(task.x_dispatch_status) || task.x_return_ref || task.x_target_register !== J.assignment.target_register) return false;
    return true; }
  // The observed run-level lock: ledger START for this exact job/generation/binding AND a claim file created by THIS platform execution. Never a body flag or a lock string.
  async function lockObserved(C, rel, jobSlot, rt) { if (!str(rt.claimKey) || !str(rt.jobName) || !int(rt.gen) || !str(rt.executionId)) return false; const J = rel.jobs[jobSlot]; if (!J) return false;
    const io = roio(C); const store = createLogStore(io, 'LEDGER'); const snap = await L.snapshot(store, cfgOf(C, rel)); const j = snap.jobs[rt.jobName];
    if (!j || j.gen !== rt.gen || j.st !== 'STARTED' || !j.bind || j.bind.w !== rel.work_object_id || j.bind.r !== J.expected_return || j.bind.s !== rel.state_revision) return false;
    const ct = await spText(C, 'CLAIMS/' + rt.claimKey + '.json', true); if (ct === null) return false; let cl; try { cl = JSON.parse(ct); } catch { return false; }
    return isObj(cl) && cl.k === rt.claimKey && cl.exec === rt.executionId && cl.scope === rel.lock.scope; }
  // ---- authoriseGoal
  async function authoriseGoal({ C, mode, resolved, which, runtime, op, id }) {
    const eff = EFFECT[mode]; if (!eff) fail('GOAL_MODE_UNKNOWN'); const a = A(C); boundConfig(C);
    const rt = runtime; if (!isObj(rt) || !str(rt.executionId) || !str(rt.workflowId) || !str(rt.consumer)) fail('RUNTIME_IDENTITY_ABSENT');
    const relText = await pinned(C, a.release.path, a.release.sha256); const sigText = await pinned(C, a.release.sigPath, a.release.sigSha256);
    const sv = sshsig.verify({ message: Buffer.from(relText, 'utf8'), armored: sigText, namespace: a.release.namespace, fingerprint: a.release.stewardFingerprint }); if (!sv.ok) return false;
    const rel = strictJson(relText); if (!schemaOk(rel)) return false;
    const t = clock(eff === 'provider_egress');
    if (rel.release_id !== C.releaseId || rel.work_object_id !== C.ledger.workObjectId || rel.state_revision !== C.ledger.stateRevision) return false;
    if (rel.context.id !== a.context.id || rel.context.code !== a.context.code || rel.service_id !== a.activation.serviceId || rel.method_id !== a.activation.methodId || rel.activation_id !== a.activation.id || rel.authority_reference !== a.activation.reference) return false;
    if (baseConfig || deps.srcSha) { if (rel.runner.source_projection_sha256 !== projectionOf(baseConfig || C, srcSha, crypto)) return false; }
    if (rel.runner.workflow_id !== rt.workflowId || rel.executor.identity !== 'n8n-workflow:' + rt.workflowId || !rel.consumers.includes(rt.consumer)) return false; // executor identity is the platform workflow, never a caller string
    const iss = Date.parse(rel.issued_utc), exp = Date.parse(eff === 'terminal_closure' ? rel.closure_expires_utc : rel.expires_utc), mainExp = Date.parse(rel.expires_utc);
    if (!Number.isFinite(iss) || !Number.isFinite(exp) || !Number.isFinite(mainExp) || Date.parse(rel.closure_expires_utc) < mainExp || t < iss || t >= exp) return false;
    if (rel.effects[eff] !== true || rel.lock.scope !== C.lockScope) return false;
    if (canonJson(rel.caps) !== canonJson({ unit_nano: (C.caps || {}).unitNano, job_cap_cents: (C.caps || {}).jobCapCents, aggregate_cap_cents: (C.caps || {}).aggregateCapCents })) return false;
    if (eff === 'provider_egress' && (C.gates?.providerAllowed !== true || !(t < Date.parse(C.latestStartUtc)))) return false;
    if (eff === 'no_provider_test') { const n = rel.no_provider; if (!str(id) || !str(op) || !id.startsWith(n.fixture_prefix) || !n.ops.includes(op) || n.namespace !== C.f02Namespace) return false; }
    if (!(await liveState(C, rel))) return false;
    const decText = await pinned(C, a.decision.path, a.decision.sha256); const dec = strictJson(decText);
    if (!exact(dec, ['record_type', 'decision', 'decision_id', 'release_id', 'release_sha256', 'scope', 'approver']) || dec.record_type !== 'SC09_APPROVED_DECISION_V1' || dec.decision !== 'APPROVED' || dec.decision_id !== rel.decision.id || dec.scope !== rel.decision.scope || dec.release_id !== C.releaseId || dec.release_sha256 !== a.release.sha256 || !str(dec.approver)) return false;
    // live operational records, re-read every call
    const act = await odoo(a, 'x_ss_context_service_activation', a.activation.id);
    if (act.x_active !== true || act.x_activation_status !== 'active' || act.x_context_id?.[0] !== a.context.id || act.x_context_id?.[1] !== a.context.code || act.x_service_catalogue_id?.[0] !== a.activation.serviceId || act.x_method_id?.[0] !== a.activation.methodId || act.x_authority_reference !== a.activation.reference) return false;
    const who = await odoo(a, 'res.users', rel.odoo.uid); if (who.login !== rel.odoo.login) return false;
    if (resolved) { const slots = Array.isArray(which) ? which : which ? [which] : []; const je = JOB_EFFECT[mode];
      if (eff === 'ledger_write' || eff === 'provider_egress') { if (!slots.length) return false; for (const w of slots) if (!(await jobBinding(C, a, rel, w, je))) return false; }
      if (eff === 'terminal_closure') for (const w of slots) { const J = rel.jobs[w]; if (!J) return false; const cj = C.jobs && C.jobs[w]; if (!isObj(cj) || cj.jobId !== J.job_id || cj.expectedReturn !== J.expected_return || cj.waveId !== J.wave_id || cj.inputSha256 !== J.input_sha256) return false; }
      if (eff === 'provider_egress') { if (slots.length !== 1 || !(await lockObserved(C, rel, slots[0], rt))) return false; } }
    else if (eff === 'provider_egress') return false;
    return true;
  }
  // ---- shared evidence readers
  function cfgOf(C, rel) { return { epoch: C.ledger.epoch, unitNano: rel ? rel.caps.unit_nano : (C.caps || {}).unitNano, slotCount: C.ledger.slotCount, jobCapNano: rel ? rel.caps.job_cap_cents * rel.caps.unit_nano : (C.caps || {}).jobCapCents * (C.caps || {}).unitNano, indexScope: C.ledger.indexScope, requireIndependentAcceptance: C.requireIndependentAcceptance === true }; }
  const roio = C => ({ async list(d) { const folder = C.sp.folders[d]; if (!str(folder)) fail('IO_UNKNOWN_DIR'); const names = []; let url = spBase(C) + `GetFolderByServerRelativeUrl('${enc(folder)}')/Files?$select=Name&$top=5000`, pages = 0; const seen = new Set();
      while (url) { if (++pages > 20 || seen.has(url)) fail('IO_LIST_LIMIT'); seen.add(url); const r = await http({ cred: 'sp_read', method: 'GET', url, headers: { Accept: 'application/json;odata=nometadata' } }); if (r.status !== 200) fail('IO_LIST_' + r.status); const pg = JSON.parse(r.text); if (!Array.isArray(pg.value)) fail('IO_LIST_INVALID'); for (const f of pg.value) names.push(f.Name); const nx = pg['@odata.nextLink']; if (nx === undefined) url = null; else { const u = new URL(nx, url); if (u.origin !== new URL(C.sp.siteUrl).origin) fail('IO_LIST_ORIGIN'); url = u.href; } } return names; },
    async read(p) { const t = await spText(C, p); return t; } });
  async function registry(C, a) { const ac = a.acceptance; if (!isObj(ac) || !isObj(ac.registry) || !HEX64.test(ac.registry.sha256 || '') || !str(ac.registry.path)) fail('ACCEPTANCE_CONFIG_ABSENT'); const o = strictJson(await pinned(C, ac.registry.path, ac.registry.sha256)); if (!isObj(o.keys)) fail('REGISTRY_INVALID'); return o.keys; }
  async function relRecord(C, a) { const rel = strictJson(await pinned(C, a.release.path, a.release.sha256)); if (!schemaOk(rel)) fail('RELEASE_SCHEMA_INVALID'); return rel; }
  const SPKI = Buffer.from('302a300506032b6570032100', 'hex');
  const canon = (fields, b) => { if (!isObj(b) || Object.keys(b).sort().join('|') !== fields.join('|') || !fields.every(k => typeof b[k] === 'string' ? b[k].length > 0 : int(b[k]))) fail('MARKER_SCHEMA'); const esc = v => JSON.stringify(v).replace(/[^\x20-\x7e]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0')); return '{' + fields.map(k => esc(k) + ':' + esc(b[k])).join(',') + '}'; };
  const sigOk = (pub, text, sig) => { try { return HEX64.test(pub) && /^[0-9a-f]{128}$/.test(sig) && crypto.verify(null, Buffer.from(text), crypto.createPublicKey({ key: Buffer.concat([SPKI, Buffer.from(pub, 'hex')]), format: 'der', type: 'spki' }), Buffer.from(sig, 'hex')); } catch { return false; } };
  const keyId = pub => sha(Buffer.from(pub, 'hex')).slice(0, 16);
  // ---- observeAcceptance
  async function observeAcceptance({ C, which, jobName, gen, receiptName, receipt, returnName, returnHash, consumer }) {
    const a = A(C); boundConfig(C); if (!['A', 'B'].includes(which) || !HEX64.test(returnHash || '') || !str(consumer)) fail('OBSERVE_INPUT_INVALID');
    const ac = a.acceptance; if (!isObj(ac) || !isObj(ac.criteria) || !isObj(ac.criteria[which]) || !HEX64.test(ac.criteria[which].sha256 || '') || !str(ac.criteria[which].path) || ac.scope !== 'bounded_routine') fail('ACCEPTANCE_CONFIG_ABSENT');
    const io = roio(C); const markerName = 'RETURNS/ACCEPT_SC09_' + which + '_' + returnHash + '.json';
    const mtext = await spText(C, markerName, true); if (mtext === null) return null;
    const marker = strictJson(mtext); if (Object.keys(marker).sort().join(',') !== 'body,key_id,sig') fail('MARKER_SCHEMA');
    const trust = await registry(C, a); const rel = await relRecord(C, a);
    const retText = await spText(C, 'RETURNS/' + returnName); const retBytes = Buffer.from(retText, 'utf8'); if (sha(retBytes) !== returnHash) fail('RETURN_BYTES_CHANGED');
    const store = createLogStore(io, 'LEDGER'); const rr = await store.get(receiptName); if (!rr) fail('RECEIPT_ABSENT'); const receiptBytes = Buffer.from(rr.body, 'utf8');
    const crit = await pinned(C, ac.criteria[which].path, ac.criteria[which].sha256); const criteriaBytes = Buffer.from(crit, 'utf8');
    const critAt = await spCreated(C, ac.criteria[which].path); const effectAt = await spCreated(C, 'LEDGER/' + C.ledger.epoch + '__LEDGER__v0001.json');
    const snap = await L.snapshot(store, cfgOf(C, rel)); const j = snap.jobs[jobName], r = snap.returns[jobName]; if (!j || !r || j.gen !== gen) fail('LEDGER_JOB_ABSENT');
    return { consumer, marker, trust, receiptBytes,
      job: { job_id: jobName, actor_id: r.producer, claimed_by: consumer, builder_ids: rel.builder_ids, acceptance_scope: ac.scope, receipt_sha: sha(receiptBytes), return_bytes: retBytes, criteria_bytes: criteriaBytes, criteria_registered_at: critAt, effect_started_at: effectAt },
      binding: { workObject: C.ledger.workObjectId, expectedReturn: C.jobs[which].expectedReturn, stateRevision: C.ledger.stateRevision, gen, releaseId: rel.release_id } };
  }
  // ---- failure disposition (terminal failure: no acceptance, no new job, no provider call)
  const FIELDS = ['acceptor_id', 'actual_nano', 'evidence_sha256', 'job_id', 'reason', 'receipt_sha256', 'release_id', 'scope', 'session_id', 'verdict'];
  async function readDisposition(C, which, receiptHash) {
    const a = A(C); boundConfig(C); const text = await spText(C, 'RETURNS/DISPOSITION_SC09_' + which + '_' + receiptHash + '.json', true); if (text === null) return null;
    const m = strictJson(text); if (Object.keys(m).sort().join(',') !== 'body,key_id,sig') fail('MARKER_SCHEMA');
    const trust = await registry(C, a); const t = Object.hasOwn(trust, m.key_id) ? trust[m.key_id] : null; const rel = await relRecord(C, a);
    if (!t || t.role !== 'D009_ACCEPTOR' || t.revoked !== false || !HEX64.test(t.pub || '') || keyId(t.pub) !== m.key_id || !sigOk(t.pub, canon(FIELDS, m.body), m.sig) || t.acceptor_id !== m.body.acceptor_id) return { bad: 'DISPOSITION_SIGNATURE_OR_KEY' };
    if (m.body.verdict !== 'FAILURE_CONFIRMED' || m.body.scope !== 'terminal_failure_no_outcome' || rel.builder_ids.includes(m.body.acceptor_id)) return { bad: 'DISPOSITION_VERDICT_OR_INDEPENDENCE' };
    return { body: m.body, dispositionHash: sha(canon(FIELDS, m.body)), rel };
  }
  async function observeFailureDisposition({ C, which, receipt, receiptHash, consumer }) {
    if (!isObj(receipt) || !HEX64.test(receiptHash || '') || !str(consumer)) fail('OBSERVE_INPUT_INVALID');
    const d = await readDisposition(C, which, receiptHash); if (d === null || d.bad) return null; const b = d.body;
    const store = createLogStore(roio(C), 'LEDGER'); const snap = await L.snapshot(store, cfgOf(C, d.rel)); const j = snap.jobs[receipt.jobName];
    if (!j || j.st !== 'SETTLED' || snap.returns[receipt.jobName] || j.terminalFailureReceipt === undefined || sha(j.terminalFailureReceipt) !== receiptHash) return null; // actual terminal settlement with the exact failure receipt
    if (b.job_id !== receipt.jobName || b.receipt_sha256 !== receiptHash || b.evidence_sha256 !== receipt.evidenceHash || b.session_id !== receipt.sessionId || b.reason !== receipt.reason || b.actual_nano !== receipt.actualNano || b.release_id !== C.releaseId) return null;
    return { consumer, releaseId: C.releaseId, receiptHash, dispositionHash: d.dispositionHash, reviewer: b.acceptor_id };
  }
  async function verifyFailureDisposition({ C, which, receipt, receiptHash, observation, evidence, binding }) {
    if (!isObj(observation) || !isObj(evidence) || !isObj(binding)) return false;
    const d = await readDisposition(C, which, receiptHash); if (!d || d.bad) return false; const b = d.body; // second, independent retrieval
    if (observation.dispositionHash !== d.dispositionHash || observation.reviewer !== b.acceptor_id || observation.receiptHash !== receiptHash) return false;
    if (evidence.dispositionHash !== d.dispositionHash || evidence.reviewer !== b.acceptor_id || evidence.sessionId !== b.session_id || evidence.reason !== b.reason || evidence.evidenceHash !== b.evidence_sha256 || evidence.actualNano !== b.actual_nano || evidence.releaseId !== C.releaseId) return false;
    if (binding.bind?.w !== C.ledger.workObjectId || binding.bind?.r !== C.jobs[which].expectedReturn || binding.bind?.s !== C.ledger.stateRevision || binding.jobName !== b.job_id) return false;
    return d.rel.builder_ids.includes(evidence.consumer) === false;
  }
  return { authoriseGoal, observeAcceptance, observeFailureDisposition, verifyFailureDisposition };
}
module.exports = { createPorts, EFFECT, ODOO_MODELS, projectionOf, canonJson, SOURCE_PROJECTION_VERSION };