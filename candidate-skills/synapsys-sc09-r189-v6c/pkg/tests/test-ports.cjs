'use strict';
// Trusted-port tests (acceptance observation and failure disposition) against the REAL ledger, store, reconciler and acceptance modules, real Ed25519 keys and the V6C V2 release fixtures.
// The A-series authoriseGoal tests of the V6 file are superseded by test-authority-v6c.cjs (mapping in the return); the C and F series are retained unchanged apart from fixture literals.
const X = require('./v6c-fixtures.cjs'); const { setup, ioFor, sha, crypto, L, ST, REL_ID, fs } = X;
let fail = 0, n = 0; const chk = (name, c, x) => { n++; if (!c) fail++; console.log((c ? 'PASS ' : 'FAIL ') + name + (x ? ' ' + x : '')); };
const tmp = X.tmp;
(async () => {
  // ---------- acceptance through the real ledger
  const sess = async (which) => { const s2 = setup(); const C = s2.C; const io = ioFor(s2.w, 'e_build'); const store = ST.createLogStore(io, 'LEDGER'); const cfg = { epoch: 'EP1', unitNano: 1e7, slotCount: 50, jobCapNano: 25e7, indexScope: 'IDX', requireIndependentAcceptance: true };
    const job = { wave_id: C.jobs[which].waveId, work_object_id: 'WO-X-001', consumed_state_revision: 149, expected_return: C.jobs[which].expectedReturn }; const res = await L.admit(store, job, 25e7, cfg); await L.start(store, res, cfg); await L.settle(store, res, 5e6, cfg);
    const retText = '# return ' + which + ' content'; const rhash = sha(Buffer.from(retText)); const jobName = res.jobName; const retName = 'RETURN_' + which + '__sesn_ABC.md';
    s2.w.put('RETURNS/' + retName, retText);
    const cr = await L.commitReturn(store, res, { bytes: retText, jobName, gen: res.gen }, cfg, async () => ({ ok: true, producer: 'claude_code' }));
    const rc = JSON.stringify({ session_id: 'sesn_ABC', job_name: jobName, gen: res.gen, return_hash: rhash, return_file: retName, return_file_sha256: rhash, release_id: REL_ID }); await store.put('EP1_RECEIPT_' + which, rc, null);
    const mark = (over = {}) => { const body = { acceptor_id: 'D009', criteria_sha256: sha('criteria ' + which), job_id: jobName, receipt_sha256: sha(rc), return_raw_sha256: rhash, scope: 'bounded_routine', verdict: 'ACCEPT', ...over.body }; const esc = v => JSON.stringify(v); const canon = '{' + Object.keys(body).sort().map(k => esc(k) + ':' + esc(body[k])).join(',') + '}';
      const sg = crypto.sign(null, Buffer.from(canon), over.priv || s2.key.privateKey).toString('hex'); s2.w.put('RETURNS/ACCEPT_SC09_' + which + '_' + rhash + '.json', JSON.stringify({ key_id: over.kid || s2.kid, body, sig: sg })); };
    return { s: s2, C, store, cfg, res, jobName, rhash, retName, rc, mark, cr, ob: () => s2.ports.observeAcceptance({ C, which, jobName, gen: res.gen, receiptName: 'EP1_RECEIPT_' + which, receipt: JSON.parse(rc), returnName: retName, returnHash: rhash, consumer: 'worker-1' }) }; };
  let q = await sess('A'); chk('C00 real ledger flow reached verified return', q.cr.state === 'COMMITTED' && q.cr.verified === true);
  chk('C01 no marker -> observation null (marker absent), no consumption', await q.ob() === null);
  q.mark(); let obs = await q.ob(); chk('C02 observation built from independently retrieved bytes', obs && Buffer.isBuffer(obs.receiptBytes) && Buffer.isBuffer(obs.job.return_bytes) && obs.binding.releaseId === REL_ID && obs.job.actor_id === 'claude_code');
  let snap = await L.snapshot(q.store, q.cfg); chk('C03 real ledger inspectAcceptance -> OK', L.inspectAcceptance(snap, { jobName: q.jobName, gen: q.res.gen }, obs, 'worker-1') === 'OK');
  chk('C04 acceptAndConsume -> CONSUMED once', (await L.acceptAndConsume(q.store, { jobName: q.jobName, gen: q.res.gen }, obs, 'worker-1', q.cfg)).state === 'CONSUMED');
  chk('C05 second consume -> ALREADY_CONSUMED (exactly once)', (await L.acceptAndConsume(q.store, { jobName: q.jobName, gen: q.res.gen }, await q.ob(), 'worker-1', q.cfg)).state === 'ALREADY_CONSUMED');
  const bad = async (label, over, pre) => { const z = await sess('A'); if (pre) await pre(z); z.mark(over); let o; try { o = await z.ob(); } catch (e) { o = 'THROW:' + e.message; } let v = o && typeof o === 'object' ? L.inspectAcceptance(await L.snapshot(z.store, z.cfg), { jobName: z.jobName, gen: z.res.gen }, o, 'worker-1') : String(o); chk(label, v !== 'OK', v); };
  await bad('C06 self-assurance (acceptor is a builder) refused', { body: { acceptor_id: 'claude_code' } });
  await bad('C06b self-assurance where the registry itself maps the key to a builder identity is refused (independence)', { body: { acceptor_id: 'claude_code' } }, async z => { const reg = JSON.parse(z.s.w.files.get('WO/registry.json')); reg.keys[z.s.kid].acceptor_id = 'claude_code'; const tx = JSON.stringify(reg); z.s.w.files.set('WO/registry.json', tx); z.C.authority.acceptance.registry.sha256 = sha(tx); });
  await bad('C07 foreign (unregistered) key refused', { kid: '0123456789abcdef' });
  const other = crypto.generateKeyPairSync('ed25519'); await bad('C08 fabricated signature (registered id, other private key) refused', { priv: other.privateKey });
  await bad('C09 verdict not ACCEPT refused', { body: { verdict: 'REJECT' } });
  await bad('C10 marker over a different return hash refused', { body: { return_raw_sha256: '1'.repeat(64) } });
  await bad('C11 marker bound to different receipt refused', { body: { receipt_sha256: '2'.repeat(64) } });
  await bad('C12 wrong scope refused', { body: { scope: 'other' } });
  await bad('C13 criteria that differ from the pre-registered criteria refused', { body: { criteria_sha256: '3'.repeat(64) } });
  await bad('C14 marker for another job refused', { body: { job_id: 'EP1_job_other' } });
  await bad('C15 criteria registered AFTER the effect started refused', {}, async z => { z.s.w.created.set('WO/critA.md', Date.now() + 1e9); });
  await bad('C16 return file changed after commit refused', {}, async z => { z.s.w.files.set('RETURNS/' + z.retName, 'tampered'); });
  await bad('C17 revoked key refused', {}, async z => { const reg = JSON.parse(z.s.w.files.get('WO/registry.json')); reg.keys[z.s.kid].revoked = true; const t = JSON.stringify(reg); z.s.w.files.set('WO/registry.json', t); z.C.authority.acceptance.registry.sha256 = sha(t); });
  await bad('C18 registry bytes differ from the released pin refused', {}, async z => { z.s.w.files.set('WO/registry.json', '{"keys":{}}'); });
  { const z = await sess('A'); z.mark(); const o = await z.ob(); chk('C20 a different consumer cannot consume the observation', L.inspectAcceptance(await L.snapshot(z.store, z.cfg), { jobName: z.jobName, gen: z.res.gen }, o, 'worker-2') !== 'OK'); }
  // ---------- failure disposition
  const fsess = async () => { const s2 = setup(); const C = s2.C; const store = ST.createLogStore(ioFor(s2.w, 'e_f'), 'LEDGER'); const cfg = { epoch: 'EP1', unitNano: 1e7, slotCount: 50, jobCapNano: 25e7, indexScope: 'IDX', requireIndependentAcceptance: true };
    const job = { wave_id: 'WAVE_A', work_object_id: 'WO-X-001', consumed_state_revision: 149, expected_return: 'RET_A.md' }; const res = await L.admit(store, job, 25e7, cfg); await L.start(store, res, cfg);
    const evidence = { note: 'terminal failed', usage: 5 }; const eh = sha(JSON.stringify(evidence)); const f = { jobName: res.jobName, gen: res.gen, sessionId: 'sesn_F', reason: 'session_failed', releaseId: REL_ID, actualNano: 5e6, evidenceHash: eh, evidence }; const fw = JSON.stringify(f);
    await L.settle(store, res, 5e6, cfg, eh, fw); const rh = sha(fw);
    const body = { acceptor_id: 'D009', actual_nano: 5e6, evidence_sha256: eh, job_id: res.jobName, reason: 'session_failed', receipt_sha256: rh, release_id: REL_ID, scope: 'terminal_failure_no_outcome', session_id: 'sesn_F', verdict: 'FAILURE_CONFIRMED', ...(arguments[0] || {}) };
    return { s: s2, C, store, cfg, res, f, fw, rh, body, put: (b, k) => { const esc = v => JSON.stringify(v); const canon = '{' + Object.keys(b).sort().map(x => esc(x) + ':' + esc(b[x])).join(',') + '}'; s2.w.put('RETURNS/DISPOSITION_SC09_A_' + rh + '.json', JSON.stringify({ key_id: s2.kid, body: b, sig: crypto.sign(null, Buffer.from(canon), (k || s2.key.privateKey)).toString('hex') })); } }; };
  { const z = await fsess(); chk('F01 no disposition -> observation null (HELD pending)', await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, consumer: 'worker-1' }) === null);
    z.put(z.body); const o = await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, consumer: 'worker-1' }); chk('F02 signed disposition observed against actual terminal settlement', o && o.reviewer === 'D009' && o.receiptHash === z.rh && HEX(o.dispositionHash));
    const ev = { sessionId: 'sesn_F', reason: 'session_failed', evidenceHash: z.f.evidenceHash, dispositionHash: o.dispositionHash, actualNano: 5e6, releaseId: REL_ID, reviewer: 'D009', consumer: 'worker-1' };
    const out = await L.closeTerminalFailure(z.store, { jobName: z.res.jobName, gen: z.res.gen }, ev, z.cfg, async (e, bind) => await z.s.ports.verifyFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, observation: o, evidence: e, binding: bind }) === true);
    chk('F03 real ledger closeTerminalFailure -> FAILURE_CLOSED_NO_ACCEPTANCE through trusted verification', out.state === 'FAILURE_CLOSED_NO_ACCEPTANCE', out.state);
    const out2 = await L.closeTerminalFailure(z.store, { jobName: z.res.jobName, gen: z.res.gen }, ev, z.cfg, async (e, bind) => await z.s.ports.verifyFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, observation: o, evidence: e, binding: bind }) === true); chk('F04 repeat close is idempotent (ALREADY_FAILURE_CLOSED)', out2.state === 'ALREADY_FAILURE_CLOSED', out2.state);
    chk('F05 no outcome acceptance, no returns recorded', !(await L.snapshot(z.store, z.cfg)).returns[z.res.jobName]);
    const evBad = { ...ev, reviewer: 'someone' }; const z2 = await fsess(); z2.put(z2.body); const o2 = await z2.s.ports.observeFailureDisposition({ C: z2.C, which: 'A', receipt: z2.f, receiptHash: z2.rh, consumer: 'worker-1' });
    chk('F06 verify refuses evidence whose reviewer differs from the signed disposition', await z2.s.ports.verifyFailureDisposition({ C: z2.C, which: 'A', receipt: z2.f, receiptHash: z2.rh, observation: o2, evidence: { ...evBad, dispositionHash: o2.dispositionHash, evidenceHash: z2.f.evidenceHash }, binding: { jobName: z2.res.jobName, gen: z2.res.gen, bind: { w: 'WO-X-001', r: 'RET_A.md', s: 149 } } }) === false); }
  { const z = await fsess(); z.put({ ...z.body, acceptor_id: 'claude_code' }); chk('F07 builder as disposition reviewer refused (self-assurance)', await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, consumer: 'worker-1' }) === null); }
  { const z = await fsess(); z.put(z.body, crypto.generateKeyPairSync('ed25519').privateKey); chk('F08 fabricated disposition signature refused', await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, consumer: 'worker-1' }) === null); }
  { const z = await fsess(); z.put({ ...z.body, actual_nano: 9e6 }); chk('F09 disposition for different cost refused', await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, consumer: 'worker-1' }) === null); }
  { const z = await fsess(); z.put({ ...z.body, verdict: 'ACCEPT' }); chk('F10 acceptance-type verdict cannot close a failure', await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: z.f, receiptHash: z.rh, consumer: 'worker-1' }) === null); }
  { const z = await fsess(); z.put(z.body); const f2 = { ...z.f, jobName: 'EP1_job_nonexistent' }; chk('F11 failure receipt for a job that is not terminally settled refused', await z.s.ports.observeFailureDisposition({ C: z.C, which: 'A', receipt: f2, receiptHash: z.rh, consumer: 'worker-1' }) === null); }
  function HEX(x) { return /^[0-9a-f]{64}$/.test(x); }
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log((fail ? 'FAILED ' : 'ALL_PASS ') + (n - fail) + '/' + n); process.exit(fail ? 1 : 0);
})().catch(e => { console.log('HARNESS_ERROR', e.stack); process.exit(2); });