'use strict';
// Offline test of deploy-v6c.cjs against a fake n8n public API: install -> readback -> rollback -> readback; abort cases. No network, no real n8n.
const http = require('http'), cp = require('child_process'), fs = require('fs'), path = require('path'), os = require('os');
const D = path.join(__dirname, '..', 'tools', 'deploy-v6c.cjs'); const pre = JSON.parse(fs.readFileSync(process.argv[2])), tgt = JSON.parse(fs.readFileSync(process.argv[3]));
let n = 0, fail = 0; const chk = (a, c, x) => { n++; if (!c) fail++; console.log((c ? 'PASS ' : 'FAIL ') + a + (x ? ' ' + x : '')); };
let state = { ...pre, id: 'fgpAZxvmZ93T6aSI', versionId: '683a5ff0-7784-40f9-a93e-02c2b302c166', active: false, updatedAt: 't0' }; let puts = 0, activates = 0;
const srv = http.createServer((q, s) => { let b = ''; q.on('data', d => b += d); q.on('end', () => { if (q.headers['x-n8n-api-key'] !== 'K') { s.statusCode = 401; return s.end('{}'); }
  if (q.url.includes('activate')) activates++;
  if (q.method === 'PUT') { puts++; const w = JSON.parse(b); state = { ...state, name: w.name, nodes: w.nodes, connections: w.connections, settings: w.settings, versionId: 'v' + puts, updatedAt: 't' + puts }; }
  s.setHeader('content-type', 'application/json'); s.end(JSON.stringify(state)); }); });
srv.listen(0, () => { const port = srv.address().port; const env = { ...process.env, N8N_URL: 'http://127.0.0.1:' + port + '/api/v1', N8N_API_KEY: 'K' }; const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'dep-')); const bk = path.join(tmp, 'pre.json');
  const run = a => new Promise(r => cp.execFile('node', [D, ...a], { env }, (e, so, se) => { let j = null; try { j = JSON.parse(so || se); } catch {} r({ code: e ? e.code : 0, j }); }));
  (async () => {
    let r = await run(['check', '--backup', bk]); chk('C01 check: prestate verified and backed up', r.j.state === 'PRESTATE_OK' && fs.existsSync(bk));
    r = await run(['install', process.argv[3], bk]); chk('C02 install without --execute is a dry run with zero writes', r.j.state === 'DRY_RUN_NO_WRITE' && puts === 0);
    r = await run(['install', process.argv[3], bk, '--execute']); chk('C03 install executes and readback controlled hash equals target', r.j.state === 'INSTALLED_READBACK_MATCH' && puts === 1 && state.active === false, r.j.readback && r.j.readback.controlledSha256.slice(0, 12));
    r = await run(['install', process.argv[3], bk, '--execute']); chk('C04 second install refused (version changed): no write', r.code === 1 && puts === 1);
    r = await run(['rollback', bk, process.argv[3], '--execute']); chk('C05 rollback executes and readback equals prestate controlled hash', r.j.state === 'ROLLED_BACK_READBACK_MATCH' && puts === 2);
    state = { ...state, active: true }; r = await run(['install', process.argv[3], bk, '--execute']); chk('C06 active workflow aborts before any write', r.code === 1 && puts === 2); state.active = false;
    state = { ...state, nodes: state.nodes.map((x, i) => i ? x : { ...x, parameters: { ...x.parameters, path: 'drift' } }), versionId: 'drift' }; r = await run(['rollback', bk, process.argv[3], '--execute']); chk('C07 drifted live state (neither prestate nor target) aborts rollback', r.code === 1 && puts === 2);
    chk('C08 workflow never activated by the tool', activates === 0);
    console.log(fail ? 'FAILED ' + fail + '/' + n : 'ALL_PASS ' + n + '/' + n); srv.close(); process.exit(fail ? 1 : 0); })(); });