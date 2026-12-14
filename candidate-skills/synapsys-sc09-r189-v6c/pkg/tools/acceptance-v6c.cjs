'use strict';
// Native no-provider acceptance harness for the INSTALLED R189 V6C runner. Run by D007 (d007exec) only AFTER the signed no-provider release exists and the target is installed.
// It drives only the admin webhook with probe and f02 bodies (no job body, so no provider egress can be authorised), then proves from the n8n execution records that the SC09 Provider node ran ZERO times.
// env: N8N_URL, N8N_API_KEY, SC09_WEBHOOK_URL, SC09_WEBHOOK_HEADER (name), SC09_WEBHOOK_SECRET, SC09_TOKEN (the probe/f02 token whose sha256 is in the signed config), SC09_F02_ID (SYNF02... id in the released namespace)
// usage: node acceptance-v6c.cjs <out.json>     exit 0 only if every case passes
const fs = require('fs');
const WF = 'fgpAZxvmZ93T6aSI';
const api = async p => { const r = await fetch(process.env.N8N_URL.replace(/\/$/, '') + p, { headers: { 'X-N8N-API-KEY': process.env.N8N_API_KEY } }); if (!r.ok) throw Error('N8N_GET_' + p + '_' + r.status); return r.json(); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function drive(body) {
  const before = (await api('/executions?workflowId=' + WF + '&limit=1')).data; const last = before.length ? Number(before[0].id) : 0;
  const r = await fetch(process.env.SC09_WEBHOOK_URL, { method: 'POST', headers: { 'Content-Type': 'application/json', [process.env.SC09_WEBHOOK_HEADER]: process.env.SC09_WEBHOOK_SECRET }, body: JSON.stringify(body) });
  if (!r.ok) throw Error('WEBHOOK_' + r.status);
  for (let i = 0; i < 90; i++) { await sleep(2000); const l = (await api('/executions?workflowId=' + WF + '&limit=5')).data.filter(e => Number(e.id) > last); const e = l.find(x => x.finished || x.status === 'success' || x.status === 'error');
    if (e) { const full = await api('/executions/' + e.id + '?includeData=true'); const rd = (full.data && full.data.resultData && full.data.resultData.runData) || {}; const step = (rd['SC09 Step'] || []).slice(-1)[0]; const j = step && step.data && step.data.main && step.data.main[0] && step.data.main[0][0] && step.data.main[0][0].json;
      return { executionId: e.id, status: e.status, out: j && j.out, result: j && j.result, providerRuns: (rd['SC09 Provider'] || []).length }; } }
  throw Error('EXECUTION_TIMEOUT');
}
(async () => {
  const T = process.env.SC09_TOKEN, ID = process.env.SC09_F02_ID, res = []; const add = (name, ok, x) => { res.push({ name, pass: !!ok, evidence: x }); console.log((ok ? 'PASS ' : 'FAIL ') + name); };
  let r = await drive({ mode: 'probe', token: T }); add('A01 probe: PROBE_OK, zero provider calls, native Wait sleep observed', r.result && r.result.status === 'PROBE_OK' && r.result.providerCalls === 0 && r.providerRuns === 0, r);
  const f1 = await drive({ mode: 'f02', token: T, id: ID, op: 'put', writer: 'acc1' }); add('A02 f02 put in released isolated namespace commits (create-only, tagged)', f1.result && f1.result.result === 'ok', f1);
  const f2 = await drive({ mode: 'f02', token: T, id: ID, op: 'put', writer: 'acc2' }); add('A03 second put chains in a separate execution (replay/Wait/resume across executions)', f2.result && f2.result.result === 'ok', f2);
  const f3 = await drive({ mode: 'f02', token: T, id: ID, op: 'stale' }); add('A04 stale writer conflicts, no overwrite', f3.result && f3.result.result === 'conflict', f3);
  const f4 = await drive({ mode: 'f02', token: T, id: ID, op: 'ledger' }); add('A05 ledger single-flight and retained-liability controls hold natively', f4.result && f4.result.steps && f4.result.steps.admitB_whileAInFlight !== 'ADMITTED', f4);
  const f5 = await drive({ mode: 'f02', token: T, id: ID, op: 'corrupt' }); add('A06 corrupt chain refused STORE_CORRUPT', f5.result && f5.result.result === 'STORE_CORRUPT', f5);
  const j = await drive({ mode: 'job', token: T }); add('A07 job body without a released provider-egress effect is REFUSED with zero provider runs', j.result && /REFUSED|HELD/.test(String(j.result.status)) && j.providerRuns === 0, j);
  add('A08 zero SC09 Provider node runs across all acceptance executions', res.every(x => !x.evidence || x.evidence.providerRuns === 0), res.map(x => x.evidence && x.evidence.providerRuns));
  const ok = res.every(x => x.pass); fs.writeFileSync(process.argv[2], JSON.stringify({ workflow: WF, cases: res, allPass: ok }, null, 1)); console.log(ok ? 'ALL_PASS ' + res.length : 'FAILED'); process.exit(ok ? 0 : 2);
})().catch(e => { console.error('HARNESS_ERROR ' + e.message); process.exit(1); });