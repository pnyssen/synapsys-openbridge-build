'use strict';
// Offline mechanics test of acceptance-v6c.cjs against a fake n8n + fake webhook that returns canned runner results. Proves the harness drives, reads executions, counts provider runs and fails closed. NOT a native test.
const http = require('http'), cp = require('child_process'), path = require('path'), fs = require('fs'), os = require('os');
const H = path.join(__dirname, '..', 'tools', 'acceptance-v6c.cjs'); let execs = [], id = 100, prov = 0;
const canned = b => b.mode === 'probe' ? { status: 'PROBE_OK', providerCalls: 0 } : b.mode === 'job' ? { status: 'REFUSED' } : b.op === 'put' ? { result: 'ok' } : b.op === 'stale' ? { result: 'conflict' } : b.op === 'ledger' ? { steps: { admitB_whileAInFlight: 'REFUSED' } } : { result: 'STORE_CORRUPT' };
const srv = http.createServer((q, s) => { let b = ''; q.on('data', d => b += d); q.on('end', () => { s.setHeader('content-type', 'application/json');
  if (q.url.startsWith('/hook')) { if (q.headers['x-h'] !== 'S') { s.statusCode = 401; return s.end('{}'); } const body = JSON.parse(b); execs.unshift({ id: String(++id), finished: true, status: 'success', body }); return s.end('{}'); }
  if (q.headers['x-n8n-api-key'] !== 'K') { s.statusCode = 401; return s.end('{}'); }
  if (q.url.includes('includeData')) { const e = execs.find(x => q.url.includes('/executions/' + x.id)); const rd = { 'SC09 Step': [{ data: { main: [[{ json: { out: 'done', result: canned(e.body) } }]] } }], 'SC09 Provider': Array(prov).fill({}) }; return s.end(JSON.stringify({ id: e.id, data: { resultData: { runData: rd } } })); }
  return s.end(JSON.stringify({ data: execs.map(e => ({ id: e.id, finished: true, status: 'success' })) })); }); });
srv.listen(0, async () => { const p = srv.address().port; const env = { ...process.env, N8N_URL: 'http://127.0.0.1:' + p + '/api/v1', N8N_API_KEY: 'K', SC09_WEBHOOK_URL: 'http://127.0.0.1:' + p + '/hook', SC09_WEBHOOK_HEADER: 'x-h', SC09_WEBHOOK_SECRET: 'S', SC09_TOKEN: 'T', SC09_F02_ID: 'SYNF02abcdef' }; const out = path.join(os.tmpdir(), 'acc-' + process.pid + '.json');
  const run = () => new Promise(r => cp.execFile('node', [H, out], { env }, (e, so) => r({ code: e ? e.code : 0, so })));
  let fail = 0; const chk = (n, c) => { if (!c) fail++; console.log((c ? 'PASS ' : 'FAIL ') + n); };
  let r = await run(); chk('H01 harness passes against canned correct behaviour (8 cases, zero provider runs)', r.code === 0 && /ALL_PASS 8/.test(r.so));
  prov = 1; execs = []; r = await run(); chk('H02 any Provider node run fails the acceptance closed', r.code === 2 && JSON.parse(fs.readFileSync(out)).allPass === false);
  console.log(fail ? 'FAILED' : 'ALL_PASS 2/2'); srv.close(); process.exit(fail ? 1 : 0); });