'use strict';
// Shared fixtures for the R189 V6C tests: an in-memory SharePoint-REST + Odoo-read world, genuine OpenSSH signatures (ssh-keygen), genuine Ed25519 acceptance keys,
// and a builder for SC09_RUNTIME_EFFECT_RELEASE_V2 records with the full job/state/executor/lock projection. Only the network is simulated.
const crypto = require('crypto'), cp = require('child_process'), fs = require('fs'), os = require('os'), path = require('path');
const L = require('./sc09-ledger_v5.cjs'), ST = require('./sc09-store-logcas.cjs'), REC = require('./sc09-reconcile.cjs'), SSH = require('./sc09-sshsig.cjs'), P = require('./sc09-trusted-ports.cjs');
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const SITE = 'https://t.sharepoint.example/sites/S', ROOT = '/sites/S/WM/';
const F = { LEDGER: ROOT + 'L', CLAIMS: ROOT + 'CL', RETURNS: ROOT + 'R', WO: ROOT + 'W', CAND: ROOT + 'C', STATE: ROOT + 'ST' };
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sc09v6c-'));
const sign = (bytes, ns, key) => { const f = path.join(tmp, 'm' + Math.random().toString(16).slice(2)); fs.writeFileSync(f, bytes); cp.execFileSync('ssh-keygen', ['-q', '-Y', 'sign', '-f', key, '-n', ns, f]); return fs.readFileSync(f + '.sig', 'utf8'); };
const genKey = nm => { const k = path.join(tmp, nm); cp.execFileSync('ssh-keygen', ['-q', '-t', 'ed25519', '-N', '', '-f', k]); return { k, fp: cp.execFileSync('ssh-keygen', ['-lf', k + '.pub']).toString().split(' ')[1] }; };
function world() {
  const files = new Map(), created = new Map(), odoo = {}; let t = 1e12; const stats = { posts: 0, odoo: 0, creds: new Set(), providerCalls: 0 };
  const keyOf = (dir, f) => dir + '/' + f; const dirOf = folder => Object.keys(F).find(k => F[k] === folder);
  const unq = s => decodeURIComponent(s).replace(/''/g, "'");
  const http = async r => { stats.creds.add(r.cred);
    if (r.cred === 'anthropic') { stats.providerCalls++; return { status: 500, text: '' }; }
    if (r.cred === 'odoo_read') { stats.odoo++; const q = JSON.parse(r.body); const row = (odoo[q.model] || []).find(x => x.id === q.domain[0][2]); return { status: 200, text: JSON.stringify({ result: row ? [row] : [] }) }; }
    let m;
    if ((m = /Files\/add\(url='([^']+)',overwrite=false\)/.exec(r.url)) && r.method === 'POST') { stats.posts++; const folder = unq(/GetFolderByServerRelativeUrl\('([^']+)'\)/.exec(r.url)[1]); const k = keyOf(dirOf(folder), unq(m[1])); if (files.has(k)) return { status: 409, text: '' }; files.set(k, r.body); created.set(k, t += 1000); return { status: 200, text: '' }; }
    if ((m = /GetFileByServerRelativeUrl\('([^']+)'\)(\/\$value|\?\$select=TimeCreated)$/.exec(r.url))) { const full = unq(m[1]); const i = full.lastIndexOf('/'); const k = keyOf(dirOf(full.slice(0, i)), full.slice(i + 1)); if (!files.has(k)) return { status: 404, text: '' };
      return m[2] === '/$value' ? { status: 200, text: files.get(k) } : { status: 200, text: JSON.stringify({ TimeCreated: new Date(created.get(k)).toISOString() }) }; }
    if ((m = /GetFolderByServerRelativeUrl\('([^']+)'\)\/Files/.exec(r.url))) { const d = dirOf(unq(m[1])); return { status: 200, text: JSON.stringify({ value: [...files.keys()].filter(k => k.startsWith(d + '/')).map(k => ({ Name: k.slice(d.length + 1) })) }) }; }
    return { status: 400, text: '' }; };
  const put = (p, text) => { files.set(p, text); created.set(p, t += 1000); };
  return { files, created, odoo, http, stats, put, bump: () => (t += 1000) };
}
const ioFor = (w, exec) => { const rec = REC.createReconciler({ post: async (p, wire) => { const i = p.lastIndexOf('/'); return w.http({ cred: 'sp_write', method: 'POST', url: SITE + `/_api/web/GetFolderByServerRelativeUrl('${encodeURIComponent(F[p.slice(0, i)])}')/Files/add(url='${encodeURIComponent(p.slice(i + 1))}',overwrite=false)`, body: wire }); }, read: async p => { const i = p.lastIndexOf('/'); return w.http({ cred: 'sp_read', method: 'GET', url: SITE + `/_api/web/GetFileByServerRelativeUrl('${encodeURIComponent(F[p.slice(0, i)] + '/' + p.slice(i + 1))}')/$value` }); }, sleep: async () => {}, executionId: exec });
  return { async list(d) { return [...w.files.keys()].filter(k => k.startsWith(d + '/')).map(k => k.slice(d.length + 1)); }, async read(p) { return w.files.get(p); }, createOnly: rec }; };
const steward = genKey('steward'), foreign = genKey('foreign');
const NS = 'd007-release189-effect-v1', REL_ID = 'RELEASE_TEST_R189V6C', REF = 'REF_AUTH_115', WF = 'WF_TEST', EXEC = 'EXEC_1', WORKER = 'worker-1', LOCK = 'SC09_TEST_LOCK', F02NS = 'SC09_F02_TEST_NS';
const SRC = { './m1.cjs': 'a'.repeat(64), './m2.cjs': 'b'.repeat(64) };
const jobText = w => ({ instruction: 'GOAL ANCHOR X sha256:' + 'c'.repeat(8) + '\nWork object: WO-X-001 job: JOB_' + w + '\n\ndo ' + w, inputText: '### in_' + w + '\ncontent for ' + w });
// setup(over): over.rel (shallow merge of top-level release fields), over.relDeep(rel) mutator, over.* seeds. Returns the world, config C, ports and handles.
function setup(over = {}) {
  const w = world(); const now = Date.now();
  const stateText = JSON.stringify({ state_revision: 149, work_object_id: 'WO-X-001' }), anchorText = '# goal anchor v1.2';
  const jobs = {}, cjobs = {}, prov = {};
  for (const slot of ['A', 'B']) { const jt = jobText(slot); const ish = sha(Buffer.from(jt.inputText)); const manifest = JSON.stringify({ slot, inputs: ['in_' + slot] }); w.put('WO/manifest_' + slot + '.json', manifest);
    jobs[slot] = { assignment: { id: slot === 'A' ? 271 : 272, key: 'ASG-' + slot, target_register: 'job_register_' + slot }, role: 'operate', agent_id: 'agent_OP1', agent_version: 1, environment_id: 'env_E1', workspace: 'ws_1', wave_id: 'WAVE_' + slot, job_id: 'JOB_' + slot, input_manifest: { path: 'WO/manifest_' + slot + '.json', sha256: sha(manifest) }, inputs: { ['in_' + slot]: ish }, input_sha256: ish, payload_sha256: sha(Buffer.from(jt.instruction + '\n\n' + jt.inputText)), expected_return: 'RET_' + slot + '.md', effects: ['admit', 'egress'] };
    cjobs[slot] = { waveId: 'WAVE_' + slot, expectedReturn: 'RET_' + slot + '.md', jobId: 'JOB_' + slot, ...jt, inputSha256: ish, provider: { agentId: 'agent_OP1', agentVersion: 1, envId: 'env_E1' }, tokenSha256: sha('tok_' + slot) };
    prov[slot] = { jobId: 'JOB_' + slot, inputs: [{ name: 'in_' + slot, sha256: ish }] };
    w.odoo.x_ss_dispatch_task = (w.odoo.x_ss_dispatch_task || []).concat([{ id: jobs[slot].assignment.id, x_task_id: 'ASG-' + slot, x_context_id: 'CTX-SS', x_dispatch_status: 'routed', x_return_ref: false, x_target_register: 'job_register_' + slot }]); }
  w.put('WO/POINTER.md', over.pointerText || ['CURRENT CONTROL POINTER', '', 'work_object_id: WO-X-001', 'goal_anchor_path: CANON/GOAL_ANCHOR_v1.2.md', 'canonical_state_path: CANON/STATE_v149.json', 'canonical_state_sha256: ' + sha(stateText), 'canonical_state_revision: 149', ''].join('\n'));
  w.put('STATE/STATE_v149.json', over.stateOverride || stateText); w.put('WO/GOAL_ANCHOR_v1.2.md', anchorText);
  const key = crypto.generateKeyPairSync('ed25519'); const pub = key.publicKey.export({ format: 'der', type: 'spki' }).subarray(12).toString('hex'); const kid = sha(Buffer.from(pub, 'hex')).slice(0, 16);
  w.put('WO/registry.json', JSON.stringify({ keys: { [kid]: { pub, role: 'D009_ACCEPTOR', revoked: false, acceptor_id: 'D009' } } })); w.put('WO/critA.md', 'criteria A'); w.put('WO/critB.md', 'criteria B');
  const C = { releaseId: REL_ID, latestStartUtc: '2099-01-01T00:00:00Z', probeTokenSha256: sha('probe'), gates: { providerAllowed: over.providerAllowed === true, authReadAllowed: false }, requireIndependentAcceptance: true, sp: { siteUrl: SITE, folders: F },
    ledger: { epoch: 'EP1', indexScope: 'IDX', slotCount: 50, workObjectId: 'WO-X-001', stateRevision: 149 }, caps: { unitNano: 1e7, jobCapCents: 25, aggregateCapCents: 50 }, lockScope: LOCK, f02Namespace: F02NS,
    jobs: cjobs, provenance: prov, roleBindings: { operate: { agentId: 'agent_OP1', model: 'claude-haiku-5-5', agentVersion: 1, environmentId: 'env_E1', workspace: 'ws_1' } }, trust: { workerConsumerId: WORKER }, continuation: { mode: 'self_wait', maxChecks: 3, intervalMs: 1 }, poll: { maxAttempts: 2, waitMs: 1 },
    authority: { odoo: { url: 'https://odoo.example/jsonrpc' }, context: { id: 1, code: 'CTX-SS' }, activation: { id: 115, serviceId: 55, methodId: 11, reference: REF }, release: { path: 'CAND/rel.json', sha256: '0'.repeat(64), sigPath: 'CAND/rel.json.sig', sigSha256: '0'.repeat(64), namespace: NS, stewardFingerprint: steward.fp }, decision: { path: 'CAND/dec.json', sha256: '0'.repeat(64) },
      acceptance: { scope: 'bounded_routine', registry: { path: 'WO/registry.json', sha256: sha(w.files.get('WO/registry.json')) }, criteria: { A: { path: 'WO/critA.md', sha256: sha('criteria A') }, B: { path: 'WO/critB.md', sha256: sha('criteria B') } } } } };
  const proj = P.projectionOf(C, SRC, crypto);
  let rel = { record_type: 'SC09_RUNTIME_EFFECT_RELEASE_V2', release_id: REL_ID, work_object_id: 'WO-X-001', state_revision: 149,
    state: { pointer_read_path: 'WO/POINTER.md', path: 'CANON/STATE_v149.json', read_path: 'STATE/STATE_v149.json', revision: 149, sha256: sha(stateText), goal_anchor_path: 'CANON/GOAL_ANCHOR_v1.2.md', goal_anchor_read_path: 'WO/GOAL_ANCHOR_v1.2.md', goal_anchor_sha256: sha(anchorText) },
    context: { id: 1, code: 'CTX-SS' }, service_id: 55, method_id: 11, activation_id: 115, authority_reference: REF, decision: { id: 9001, scope: 'R189_V6C_TEST' }, runner: { workflow_id: WF, source_projection_sha256: proj },
    consumers: [WORKER], executor: { identity: 'n8n-workflow:' + WF }, lock: { scope: LOCK }, builder_ids: ['claude_code', 'd007'], controller_expected_return: 'RETURN_CONTROLLER_V1',
    effects: { ledger_write: true, provider_egress: over.egress === true, terminal_closure: true, no_provider_test: true, auth_read: false }, caps: { unit_nano: 1e7, job_cap_cents: 25, aggregate_cap_cents: 50 }, odoo: { uid: 5, login: 'svc@test' },
    issued_utc: new Date(now - 6e4).toISOString(), expires_utc: new Date(now + 36e5).toISOString(), closure_expires_utc: new Date(now + 72e5).toISOString(), jobs,
    no_provider: { namespace: F02NS, fixture_prefix: 'SYNF02', ops: ['put', 'stale', 'admit', 'claim', 'ledger', 'corrupt', 'ambiguous', 'verify'], provider_egress: false, auth_read: false }, ...over.rel };
  if (over.relMut) over.relMut(rel); if (over.noJobs) rel.jobs = {};
  const relText = over.relTextRaw || JSON.stringify(rel); const sig = sign(Buffer.from(relText), over.ns || NS, over.key || steward.k);
  const dec = JSON.stringify({ record_type: 'SC09_APPROVED_DECISION_V1', decision: 'APPROVED', decision_id: 9001, release_id: REL_ID, release_sha256: sha(relText), scope: 'R189_V6C_TEST', approver: 'D001', ...over.dec });
  w.put('CAND/rel.json', over.relTextOverride || relText); w.put('CAND/rel.json.sig', sig); w.put('CAND/dec.json', dec);
  C.authority.release.sha256 = sha(relText); C.authority.release.sigSha256 = sha(w.files.get('CAND/rel.json.sig')); C.authority.decision.sha256 = sha(dec);
  w.odoo.x_ss_context_service_activation = [{ id: 115, x_context_id: [1, 'CTX-SS'], x_service_catalogue_id: [55, 'SC-09'], x_method_id: [11, 'M'], x_activation_status: 'active', x_authority_reference: REF, x_active: true, ...over.act }];
  w.odoo['res.users'] = [{ id: 5, login: 'svc@test', ...over.user }];
  if (over.taskMut) over.taskMut(w.odoo.x_ss_dispatch_task);
  const mk = (extra = {}) => P.createPorts({ http: w.http, crypto, ledger: L, createLogStore: ST.createLogStore, store: ST, sshsig: SSH, now: () => Date.now(), fresh: () => Date.now(), config: C, srcSha: SRC, ...extra });
  const RT = { executionId: EXEC, workflowId: WF, consumer: WORKER };
  return { w, C, rel, relText, ports: mk(), mk, key, kid, pub, RT, proj };
}
module.exports = { setup, world, ioFor, sign, genKey, steward, foreign, sha, F, SITE, NS, REL_ID, REF, WF, EXEC, WORKER, LOCK, F02NS, SRC, L, ST, REC, SSH, P, crypto, fs, tmp, jobText };