'use strict';
// R189 V6C authority regressions: the four original failed semantic cases (foreign resolved job/input/return, same-revision changed state hash, foreign live task target register,
// foreign executor / unheld lock) plus the issuability negatives, all against the ACTUAL ports source with GENUINE SSHSIG-signed release records, the real ledger, store and reconciler.
const X = require('./v6c-fixtures.cjs'); const { setup, ioFor, sha, crypto, L, ST, EXEC, WF, WORKER, LOCK } = X;
let fail = 0, n = 0; const chk = (name, c, x) => { n++; if (!c) fail++; console.log((c ? 'PASS ' : 'FAIL ') + name + (x !== undefined ? ' ' + x : '')); };
const call = async (s, args) => { try { return await s.ports.authoriseGoal({ runtime: s.RT, ...args }); } catch (e) { return 'THROW:' + e.message; } };
const clone = o => JSON.parse(JSON.stringify(o));
const refused = async (label, over, mut, args = { mode: 'job', resolved: true, which: ['A'] }, rt) => { const s = setup(over); const C2 = clone(s.C); const mr = mut ? mut(C2, s) : undefined; const C = mr || C2; const r = await call(s, { C, ...args, ...(rt ? { runtime: rt(s.RT) } : {}) }); chk(label, r !== true, String(r)); return s; };
// build a started job with a claim owned by this execution (what the runner does before provider egress)
async function started(s, slot = 'A', execOverride) { const cfg = { epoch: 'EP1', unitNano: 1e7, slotCount: 50, jobCapNano: 25e7, indexScope: 'IDX', requireIndependentAcceptance: true }; const store = ST.createLogStore(ioFor(s.w, 'e_build'), 'LEDGER');
  const cj = s.C.jobs[slot]; const job = { wave_id: cj.waveId, work_object_id: 'WO-X-001', consumed_state_revision: 149, expected_return: cj.expectedReturn }; const res = await L.admit(store, job, 25e7, cfg); await L.start(store, res, cfg);
  const claimKey = 'claim_' + cj.tokenSha256; s.w.put('CLAIMS/' + claimKey + '.json', JSON.stringify({ k: claimKey, at: 'claim', exec: execOverride || EXEC, scope: LOCK }));
  return { store, cfg, res, rt: { ...s.RT, effect: 'session_create', claimKey, jobName: res.jobName, gen: res.gen } }; }
(async () => {
  // ---- positives and the original semantic fixtures
  let s = setup(); chk('V01 valid pre-resolve admission (signed V2 release + decision + live pointer/state/anchor + live Odoo)', await call(s, { C: s.C, mode: 'admit' }) === true);
  chk('V02 resolved job A admission with exact job/input/payload/provider/return/assignment/register binding', await call(s, { C: s.C, mode: 'admit', resolved: true, which: ['A'] }) === true);
  chk('V03 resolved job B admission (A and B are bound separately)', await call(s, { C: s.C, mode: 'admit', resolved: true, which: ['B'] }) === true);
  chk('V04 only credential references are used (read-only sp_read and odoo_read); no provider credential', [...s.w.stats.creds].sort().join() === 'odoo_read,sp_read' && s.w.stats.providerCalls === 0);
  await refused('V05 wrong Context refused (release context differs from the activation context)', { rel: { context: { id: 1, code: 'CTX-OTHER' } } }, null, { mode: 'admit' });
  // ORIGINAL FAILED CASE 1: foreign resolved job / input / return
  await refused('O1a foreign resolved job id refused', {}, C => { C.jobs.A.jobId = 'JOB_FOREIGN'; C.provenance.A.jobId = 'JOB_FOREIGN'; });
  await refused('O1b foreign resolved wave refused', {}, C => { C.jobs.A.waveId = 'WAVE_FOREIGN'; });
  await refused('O1c foreign expected return refused', {}, C => { C.jobs.A.expectedReturn = 'RET_FOREIGN.md'; });
  await refused('O1d foreign input text refused (input hash and payload hash both differ)', {}, C => { C.jobs.A.inputText = '### other\nforeign'; C.jobs.A.inputSha256 = sha(Buffer.from(C.jobs.A.inputText)); });
  await refused('O1e changed instruction (payload hash) refused', {}, C => { C.jobs.A.instruction += ' extra'; });
  await refused('O1f changed input pin in provenance (manifest/input set) refused', {}, C => { C.provenance.A.inputs[0].sha256 = '9'.repeat(64); });
  await refused('O1g extra input in provenance refused', {}, C => { C.provenance.A.inputs.push({ name: 'extra', sha256: '8'.repeat(64) }); });
  await refused('O1h changed agent refused', {}, C => { C.jobs.A.provider.agentId = 'agent_OTHER'; });
  await refused('O1i changed environment refused', {}, C => { C.jobs.A.provider.envId = 'env_OTHER'; });
  await refused('O1j changed role workspace refused', {}, C => { C.roleBindings.operate.workspace = 'ws_other'; });
  await refused('O1k changed agent version refused', {}, C => { C.jobs.A.provider.agentVersion = 2; });
  await refused('O1l released manifest bytes differ from the pin refused', {}, (C, s) => { s.w.files.set('WO/manifest_A.json', '{"tampered":1}'); });
  await refused('O1m missing slot: release carries no job B but B requested', { relMut: r => { delete r.jobs.B; } }, null, { mode: 'admit', resolved: true, which: ['B'] });
  await refused('O1n unbound role (no roleBindings in config) refused: no fallback to unbound Haiku', {}, C => { delete C.roleBindings; });
  await refused('O1o controller expected return reused as a job return refused (schema)', { relMut: r => { r.jobs.A.expected_return = 'RETURN_CONTROLLER_V1'; } });
  { const t = setup({ relMut: r => { r.jobs.A.effects = ['egress']; } }); chk('O1q job whose released effects exclude admit refused', await call(t, { C: t.C, mode: 'admit', resolved: true, which: ['A'] }) !== true); }
  // ORIGINAL FAILED CASE 2: same-revision changed state hash / pointer moved
  await refused('O2a same revision, different state bytes refused', { stateOverride: JSON.stringify({ state_revision: 149, work_object_id: 'WO-X-001', changed: true }) });
  { const s2 = setup({ pointerText: 'work_object_id: WO-X-001\ngoal_anchor_path: CANON/GOAL_ANCHOR_v1.2.md\ncanonical_state_path: CANON/STATE_v150.json\ncanonical_state_sha256: ' + '7'.repeat(64) + '\ncanonical_state_revision: 150\n' }); const r = await call(s2, { C: s2.C, mode: 'admit' }); chk('O2b pointer moved to a newer revision -> local HOLD (throws STATE_POINTER_MOVED), controller untouched', r === 'THROW:STATE_POINTER_MOVED', String(r)); chk('O2b2 no write to the controller state or any file during the refusal', s2.w.stats.posts === 0); }
  await refused('O2c goal anchor bytes differ from the released hash refused', {}, (C, s) => { s.w.files.set('WO/GOAL_ANCHOR_v1.2.md', '# changed anchor'); });
  await refused('O2d state revision inside the state file differs from the pointer revision refused', { stateOverride: JSON.stringify({ state_revision: 148, work_object_id: 'WO-X-001' }) });
  await refused('O2e pointer with duplicate keys refused', { pointerText: 'work_object_id: WO-X-001\nwork_object_id: WO-X-001\n' });
  // ORIGINAL FAILED CASE 3: foreign live task target register / assignment
  await refused('O3a live assignment with a foreign target register refused', { taskMut: t => { t.find(x => x.id === 271).x_target_register = 'review_queue'; } });
  await refused('O3b live assignment key differs refused', { taskMut: t => { t.find(x => x.id === 271).x_task_id = 'PKT-266'; } });
  await refused('O3c live assignment already returned refused', { taskMut: t => { t.find(x => x.id === 271).x_return_ref = 'RET'; } });
  await refused('O3d live assignment in another context refused', { taskMut: t => { t.find(x => x.id === 271).x_context_id = 'CTX-OTHER'; } });
  await refused('O3e live assignment not routed refused', { taskMut: t => { t.find(x => x.id === 271).x_dispatch_status = 'done'; } });
  { const s2 = setup({ taskMut: t => { t.splice(0, t.length); } }); const r = await call(s2, { C: s2.C, mode: 'admit', resolved: true, which: ['A'] }); chk('O3f absent assignment record fails closed', r !== true, String(r)); }
  await refused('O3g engineering task ids are not productive assignments: release binding to task 266 with review_queue refused', { relMut: r => { r.jobs.A.assignment = { id: 266, key: 'PKT-20261206-NAV-D007-CHG138-ACTIVATION-INGRESS-001', target_register: 'job_register_A' }; }, taskMut: t => t.push({ id: 266, x_task_id: 'PKT-20261206-NAV-D007-CHG138-ACTIVATION-INGRESS-001', x_context_id: 'CTX-SS', x_dispatch_status: 'routed', x_return_ref: false, x_target_register: 'review_queue' }) });
  await refused('O3h live activation deactivated refused', { act: { x_active: false } }, null, { mode: 'admit' });
  await refused('O3i activation authority reference differs refused', { act: { x_authority_reference: 'OTHER' } }, null, { mode: 'admit' });
  await refused('O3j Odoo credential identity differs from the released login refused', { user: { login: 'someone@else' } }, null, { mode: 'admit' });
  { const s2 = setup(); const bad = s2.mk({ http: async r => r.cred === 'odoo_read' ? { status: 503, text: '' } : s2.w.http(r) }); let r; try { r = await bad.authoriseGoal({ C: s2.C, mode: 'admit', runtime: s2.RT }); } catch (e) { r = 'THROW:' + e.message; } chk('O3k Odoo unavailable fails closed', r !== true, String(r)); }
  { const s2 = setup(); const calls = []; const spy = s2.mk({ http: async r => { if (r.cred === 'odoo_read') calls.push(JSON.parse(r.body)); return s2.w.http(r); } }); await spy.authoriseGoal({ C: s2.C, mode: 'admit', resolved: true, which: ['A'], runtime: s2.RT });
    chk('O3l only whitelisted models, exact field lists and id-equality domains are requested', calls.length === 3 && calls.every(q => q.domain.length === 1 && q.domain[0][1] === '=' && q.limit === 2) && calls.map(q => q.model).sort().join() === 'res.users,x_ss_context_service_activation,x_ss_dispatch_task' && calls.find(q => q.model === 'res.users').fields.join() === 'id,login'); }
  // ORIGINAL FAILED CASE 4: foreign executor / unheld lock
  await refused('O4a foreign workflow executor refused', {}, null, { mode: 'admit' }, rt => ({ ...rt, workflowId: 'WF_FOREIGN' }));
  await refused('O4b consumer not permitted by the release refused', {}, null, { mode: 'admit' }, rt => ({ ...rt, consumer: 'intruder' }));
  await refused('O4c release executor identity is not the platform workflow identity refused', { relMut: r => { r.executor.identity = 'n8n-workflow:OTHER'; } }, null, { mode: 'admit' });
  await refused('O4d release lock scope differs from the installed lock scope refused', { relMut: r => { r.lock.scope = 'OTHER_LOCK'; } }, null, { mode: 'admit' });
  await refused('O4e runtime identity absent fails closed', {}, null, { mode: 'admit' }, () => ({}));
  { const e = setup({ egress: true, providerAllowed: true }); const ctx = await started(e, 'A'); const ok = await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctx.rt }); chk('O4f held lock (ledger START + claim created by this execution) permits egress when the release grants it', ok === true, String(ok));
    const ev = { ...ctx.rt, effect: 'initial_events' }; chk('O4g the same observed lock is re-validated before the initial-events POST', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ev }) === true); }
  { const e = setup({ egress: true, providerAllowed: true }); const cfg = { epoch: 'EP1', unitNano: 1e7, slotCount: 50, jobCapNano: 25e7, indexScope: 'IDX', requireIndependentAcceptance: true }; const store = ST.createLogStore(ioFor(e.w, 'e_b'), 'LEDGER'); const cj = e.C.jobs.A; const res = await L.admit(store, { wave_id: cj.waveId, work_object_id: 'WO-X-001', consumed_state_revision: 149, expected_return: cj.expectedReturn }, 25e7, cfg);
    const rt = { ...e.RT, effect: 'session_create', claimKey: 'claim_' + cj.tokenSha256, jobName: res.jobName, gen: res.gen }; chk('O4h unheld lock: reserved but not STARTED, no claim -> egress refused', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: rt }) !== true); }
  { const e = setup({ egress: true, providerAllowed: true }); const ctx = await started(e, 'A', 'EXEC_OTHER'); chk('O4i claim owned by another execution (cross-execution replay) refused', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctx.rt }) !== true); }
  { const e = setup({ egress: true, providerAllowed: true }); const ctx = await started(e, 'A'); chk('O4j stale generation refused', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: { ...ctx.rt, gen: ctx.rt.gen + 1 } }) !== true); chk('O4k wrong job name refused', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: { ...ctx.rt, jobName: 'EP1_other' } }) !== true);
    chk('O4l body-supplied lock flags are not accepted (extra runtime keys ignored, absent claim key refused)', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: { ...e.RT, lockHeld: true, lock: 'X', jobName: ctx.rt.jobName, gen: ctx.rt.gen } }) !== true);
    chk('O4m egress without resolved job binding refused', await call(e, { C: e.C, mode: 'egress', runtime: ctx.rt }) !== true);
    const e2 = setup({ egress: true, providerAllowed: true }); const ctxB = await started(e2, 'B'); chk('O4n the lock of job B cannot authorise egress for job A', await call(e2, { C: e2.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctxB.rt }) !== true); }
  { const e = setup({ egress: false, providerAllowed: true }); const ctx = await started(e, 'A'); chk('O4o release without provider_egress refuses egress even with a held lock', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctx.rt }) !== true); }
  { const e = setup({ egress: true, providerAllowed: false }); const ctx = await started(e, 'A'); chk('O4p installed provider gate closed refuses egress even with release and lock', await call(e, { C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctx.rt }) !== true); }
  // expiry between session creation and the initial-events POST: a clock that passes the release expiry between the two gates
  { let nowMs = Date.now(); const e = setup({ egress: true, providerAllowed: true }); const ports = e.mk({ now: () => nowMs, fresh: () => nowMs }); const ctx = await started(e, 'A'); const a1 = await ports.authoriseGoal({ C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctx.rt });
    nowMs = Date.parse(e.rel.expires_utc) + 1; const a2 = await ports.authoriseGoal({ C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: { ...ctx.rt, effect: 'initial_events' } }); chk('O5a release expiring between session create and initial-events POST: first gate true, second refused', a1 === true && a2 === false, a1 + ' ' + a2); }
  { let nowMs = Date.now(); const e = setup({ egress: true, providerAllowed: true }); const ports = e.mk({ now: () => nowMs, fresh: () => nowMs }); const ctx = await started(e, 'A'); nowMs = Date.parse(e.rel.expires_utc) + 1;
    chk('O5b expired release refuses admission and egress (no new protected effect)', await ports.authoriseGoal({ C: e.C, mode: 'admit', runtime: e.RT }) === false && await ports.authoriseGoal({ C: e.C, mode: 'egress', resolved: true, which: ['A'], runtime: ctx.rt }) === false);
    chk('O5c expired egress permission still permits read-only terminal closure within the closure window (recovery without a new paid call)', await ports.authoriseGoal({ C: e.C, mode: 'close_failure', resolved: true, which: ['A'], runtime: e.RT }) === true && await ports.authoriseGoal({ C: e.C, mode: 'close', resolved: true, which: ['A', 'B'], runtime: e.RT }) === true);
    nowMs = Date.parse(e.rel.closure_expires_utc) + 1; chk('O5d beyond the closure window even closure is refused', await ports.authoriseGoal({ C: e.C, mode: 'close_failure', resolved: true, which: ['A'], runtime: e.RT }) === false); }
  { const e = setup({ relMut: r => { r.effects.terminal_closure = false; } }); chk('O5e closure effect not released refuses closure', await call(e, { C: e.C, mode: 'close_failure', resolved: true, which: ['A'], runtime: e.RT }) !== true); }
  { const e = setup({ relMut: r => { r.closure_expires_utc = r.expires_utc.replace(/.$/, 'Z').slice(0, -1) + '0Z'; r.closure_expires_utc = new Date(Date.parse(r.expires_utc) - 1000).toISOString(); } }); chk('O5f closure window shorter than the effect window refused', await call(e, { C: e.C, mode: 'admit' }) !== true); }
  // ---- release integrity, signatures and schema
  await refused('R01 signed by a foreign key (untrusted)', { key: X.foreign.k }, null, { mode: 'admit' });
  await refused('R02 wrong signature namespace', { ns: 'other-namespace' }, null, { mode: 'admit' });
  await refused('R03 release tampered after signing (hash pin differs)', { relTextOverride: '{"record_type":"x"}' }, null, { mode: 'admit' });
  await refused('R04 release id differs', { rel: { release_id: 'OTHER' } }, null, { mode: 'admit' });
  await refused('R05 work object differs', { rel: { work_object_id: 'WO-OTHER' } }, null, { mode: 'admit' });
  await refused('R06 state revision differs', { rel: { state_revision: 150 } }, null, { mode: 'admit' });
  await refused('R07 method differs', { rel: { method_id: 12 } }, null, { mode: 'admit' });
  await refused('R08 release not yet issued', { rel: { issued_utc: new Date(Date.now() + 36e5).toISOString() } }, null, { mode: 'admit' });
  await refused('R09 decision not approved', { dec: { decision: 'HELD' } }, null, { mode: 'admit' });
  await refused('R10 decision bound to a different release hash', { dec: { release_sha256: '0'.repeat(64) } }, null, { mode: 'admit' });
  await refused('R11 decision id differs from the released decision', { dec: { decision_id: 9002 } }, null, { mode: 'admit' });
  await refused('R12 decision scope differs', { dec: { scope: 'OTHER_SCOPE' } }, null, { mode: 'admit' });
  await refused('R13 unknown extra security field in the release refused (strict schema)', { rel: { surprise: true } }, null, { mode: 'admit' });
  await refused('R14 absent security field refused', { relMut: r => { delete r.consumers; } }, null, { mode: 'admit' });
  await refused('R15 mistyped field refused (state revision as string)', { relMut: r => { r.state.revision = '149'; } }, null, { mode: 'admit' });
  await refused('R16 duplicate key in the release text refused', {}, (C, s) => { const dup = s.relText.replace('"lock":{"scope":"' + LOCK + '"}', '"lock":{"scope":"' + LOCK + '"},"lock":{"scope":"X"}'); s.w.put('CAND/rel.json', dup); C.authority.release.sha256 = sha(dup); s.C.authority.release.sha256 = sha(dup); }, { mode: 'admit' });
  await refused('R17 source/config projection digest differs from the installed projection', { relMut: r => { r.runner.source_projection_sha256 = 'f'.repeat(64); } }, null, { mode: 'admit' });
  { const s2 = setup(); const other = s2.mk({ srcSha: { './m1.cjs': 'a'.repeat(64), './m2.cjs': 'e'.repeat(64) } }); chk('R18 a changed installed module hash changes the projection and refuses', await other.authoriseGoal({ C: s2.C, mode: 'admit', runtime: s2.RT }) === false); }
  await refused('R19 installed config differs from the config bound by the projection (provider gate edited)', {}, C => { C.gates.authReadAllowed = true; }, { mode: 'admit' });
  await refused('R20 cap policy differs from the release cap policy refused', { relMut: r => { r.caps.job_cap_cents = 5; } }, null, { mode: 'admit' });
  await refused('R21 effects not released: ledger_write false refuses admission', { relMut: r => { r.effects.ledger_write = false; } }, null, { mode: 'admit' });
  await refused('R22 no authority config fails closed', {}, C => { delete C.authority; }, { mode: 'admit' });
  { const s2 = setup(); const r = await s2.ports.authoriseGoal({ C: s2.C, mode: 'probe', runtime: s2.RT }).catch(e => 'THROW:' + e.message); chk('R23 unknown mode refused', r === 'THROW:GOAL_MODE_UNKNOWN', String(r)); chk('R23b legacy worker continue mode is not an authorisable effect', await s2.ports.authoriseGoal({ C: s2.C, mode: 'continue', runtime: s2.RT }).catch(e => 'THROW:' + e.message) === 'THROW:GOAL_MODE_UNKNOWN'); }
  { const s2 = setup(); s2.w.files.set('WO/POINTER.md', 'bad' + String.fromCharCode(0xfffd)); const r = await call(s2, { C: s2.C, mode: 'admit' }); chk('R24 lossy (non UTF-8 round-trip) text read refused', r !== true, String(r)); }
  { const s2 = setup(); const r1 = await call(s2, { C: s2.C, mode: 'admit' }); s2.w.odoo.x_ss_context_service_activation[0].x_active = false; const r2 = await call(s2, { C: s2.C, mode: 'admit' }); chk('R25 nothing cached: revocation after the first admission is seen on the next call', r1 === true && r2 === false); }
  // ---- no-provider f02 isolation
  const f02 = async (label, over, args, expect = false) => { const s2 = setup(over); const r = await call(s2, { C: s2.C, mode: 'f02', ...args }); chk(label, (r === true) === expect, String(r)); };
  await f02('N01 released isolated fixture op and id prefix admitted', {}, { op: 'put', id: 'SYNF02abcdef' }, true);
  await f02('N02 operation not in the released list refused', {}, { op: 'author', id: 'SYNF02abcdef' });
  await f02('N03 production-looking id (not the released fixture prefix) refused', {}, { op: 'put', id: 'V6P0071212' });
  await f02('N04 fixture effect not released refuses f02', { relMut: r => { r.effects.no_provider_test = false; } }, { op: 'put', id: 'SYNF02abcdef' });
  await f02('N05 namespace differs from the installed isolated namespace refused', { relMut: r => { r.no_provider.namespace = 'PROD_NS'; } }, { op: 'put', id: 'SYNF02abcdef' });
  await f02('N06 no_provider section requesting provider egress refused (schema)', { relMut: r => { r.no_provider.provider_egress = true; } }, { op: 'put', id: 'SYNF02abcdef' });
  await f02('N07 no_provider section enabling auth_read refused (schema)', { relMut: r => { r.no_provider.auth_read = true; } }, { op: 'put', id: 'SYNF02abcdef' });
  await f02('N08 absent id or op refused', {}, {});
  { const s2 = setup(); chk('N09 f02 admission performs no write and no provider call', (await call(s2, { C: s2.C, mode: 'f02', op: 'put', id: 'SYNF02abcdef' })) === true && s2.w.stats.posts === 0 && s2.w.stats.providerCalls === 0); }
  // NP: the bounded NO-PROVIDER installation release (jobs empty, provider_egress false) admits probe/f02 only; no job admission, no egress, no provider request is possible
  { const s3 = setup({ noJobs: true }); const C3 = s3.C; C3.jobs = {}; C3.provenance = {};
    chk('NP01 no-provider release (empty jobs) admits f02', (await call(s3, { C: C3, mode: 'f02', op: 'put', id: 'SYNF02abcdef' })) === true);
    chk('NP02 resolved job admission refused (no job bound in the release)', (await call(s3, { C: C3, mode: 'admit', resolved: true, which: ['A'] })) !== true);
    chk('NP03 provider egress refused (effect not released, no job)', (await call(s3, { C: C3, mode: 'egress', resolved: true, which: ['A'] })) !== true);
    chk('NP04 closure of a job refused (nothing released to close)', (await call(s3, { C: C3, mode: 'close', resolved: true, which: ['A', 'B'] })) !== true);
    chk('NP05 zero provider requests and zero POSTs during NP01-NP04', s3.w.stats.providerCalls === 0 && s3.w.stats.posts === 0); }
  require('fs').rmSync(X.tmp, { recursive: true, force: true });
  console.log((fail ? 'FAILED ' : 'ALL_PASS ') + (n - fail) + '/' + n); process.exit(fail ? 1 : 0);
})().catch(e => { console.log('HARNESS_ERROR', e.stack); process.exit(2); });