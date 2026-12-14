'use strict';
// Offline emulator tests for the F5 delta. A fake SharePoint implements Files/add overwrite semantics; node code runs in vm with an n8n-like $ shim.
const vm = require('vm'), assert = require('assert'); const B = require('./build-f5-create-only-delta.cjs');
let pass = 0, fail = 0; const t = (n, f) => { try { f(); pass++; console.log('PASS', n); } catch (e) { fail++; console.log('FAIL', n, e.message); } };
const orig = { // minimal fixtures carrying the exact live anchors
  caller: { nodes: [{ name: '2 — Validate Exact Assurance Package', parameters: { jsCode: "const addUrl=n=>site+\"/_api/web/GetFolderByServerRelativeUrl('\"+safe(folder)+\"')/Files/add(url='\"+safe(n)+\"',overwrite=true)\";" } },
    { name: '5 — Resolve Idempotency State', parameters: { jsCode: "const ret=$('3').first().json||{};\nconst disp=$input.first().json||{};\nconst code=x=>Number(x.statusCode||x.status||0);\nconst returnExists=code(ret)===200;\nreturn [{json:{returnExists}}];" } }], connections: {} },
  worker: { nodes: [{ id: 'w3', name: '3 — Validate and Build Durable Return', parameters: { jsCode: "const req=$('2A').first().json||{};\nconst j={verdict:'PASS'};const verdict='PASS';\nconst md=['# '+req.expected_return,'',\n'x'].join('\\n');\nreturn [{json:{...req,d009_result:j,verdict,durable_return_content:md}}];" } },
    { id: 'w4', name: '4 — File Durable D009 Return', credentials: { a: 1 }, parameters: { options: { response: { response: { fullResponse: false, neverError: false } } } } }, { id: 'w5', name: '5 — Worker Terminal', position: [1040, 0], parameters: {} }], connections: {} } };
const T = B.build(orig.caller, orig.worker);
const code = (wf, name) => wf.nodes.find(n => n.name === name).parameters.jsCode;
const run = (src, env) => vm.runInNewContext('(function(){' + src + '\n})()', env);
const shim = (o) => ({ $input: { first: () => ({ json: o.input }) }, $: n => ({ first: () => ({ json: o.nodes[n] }) }) });
t('caller upload URL builder is create-only (overwrite=false, no overwrite=true left)', () => { const s = code(T.caller, '2 — Validate Exact Assurance Package'); assert(s.includes('overwrite=false') && !s.includes('overwrite=true')); });
for (const [st, ok] of [[200, true], [404, true], [401, false], [403, false], [429, false], [500, false], [503, false], [0, false]]) t('caller lookup status ' + st + (ok ? ' classified' : ' refused as unverified'), () => {
  const e = shim({ input: { statusCode: 404 }, nodes: { '3': { statusCode: st } } }); const f = () => run(code(T.caller, '5 — Resolve Idempotency State'), e);
  if (ok) f(); else assert.throws(f, /LOOKUP_UNVERIFIED_NO_LAUNCH/); });
t('caller dispatch lookup 503 refused', () => assert.throws(() => run(code(T.caller, '5 — Resolve Idempotency State'), shim({ input: { statusCode: 503 }, nodes: { '3': { statusCode: 404 } } })), /DISPATCH:503/));
const w3 = () => code(T.worker, '3 — Validate and Build Durable Return');
t('worker builds its OWN create-only URL, ignoring a caller-supplied return_upload_url', () => {
  const req = { work_object_id: 'WO-TEST-0001', expected_return: 'RETURN_D009_X_V1', return_upload_url: 'https://evil.example/add(overwrite=true)' };
  const out = run(w3(), shim({ input: {}, nodes: { '2A': req } }))[0].json; assert(out.return_upload_url.includes("add(url='RETURN_D009_X_V1.md',overwrite=false)") && !out.return_upload_url.includes('evil')); assert(out.return_readback_url.endsWith("/RETURN_D009_X_V1.md')/$value")); });
t('worker refuses invalid return identity', () => { for (const bad of [{ work_object_id: 'x', expected_return: 'RETURN_D009_X_V1' }, { work_object_id: 'WO-TEST-0001', expected_return: '../../a' }]) assert.throws(() => run(w3(), shim({ input: {}, nodes: { '2A': bad } })), /RETURN_IDENTITY_INVALID/); });
t('worker POST neverError + fullResponse; readback and verify nodes wired before terminal', () => { const r = T.worker.nodes.find(n => n.id === 'w4').parameters.options.response.response; assert(r.neverError && r.fullResponse); const c = T.worker.connections; assert(c['4 — File Durable D009 Return'].main[0][0].node.startsWith('4B') && c['4B — Readback Durable Return'].main[0][0].node.startsWith('4C') && c['4C — Verify Create-Only And Readback'].main[0][0].node.startsWith('5')); });
// fake SharePoint: files/add overwrite=false conflicts on existing
const V = require('../../synapsys-d009-autonomous-dispatch/admission_vectors.json');
for (const v of V.lookup_class) t('shared vector: caller lookup guard agrees with reference for status ' + v.in[0], () => { const e = shim({ input: { statusCode: 404 }, nodes: { '3': { statusCode: v.in[0] } } }); const f = () => run(code(T.caller, '5 — Resolve Idempotency State'), e); if (v.out === 'UNVERIFIED') assert.throws(f, /LOOKUP_UNVERIFIED_NO_LAUNCH/); else f(); });
const verify = (put, rb, content) => run(B.VERIFY_CODE, shim({ input: rb, nodes: { '3 — Validate and Build Durable Return': { durable_return_content: content }, '4 — File Durable D009 Return': put } }));
for (const v of V.filing_class) t('shared vector: filing outcome ' + JSON.stringify(v.in), () => { const [p, r, eqv] = v.in; const run1 = () => verify({ statusCode: p }, { statusCode: r, body: eqv ? 'abc' : 'zzz' }, 'abc'); if (['FILED', 'ALREADY_FILED_IDENTICAL'].includes(v.out)) assert.strictEqual(run1()[0].json.filing, v.out); else assert.throws(run1, v.out === 'READBACK_UNVERIFIED' ? /RETURN_READBACK_UNVERIFIED/ : v.out === 'READBACK_MISMATCH' ? /RETURN_READBACK_MISMATCH/ : /RETURN_FILE_CONFLICT_FOREIGN_BYTES/); });
t('FILED: 200 put, readback equal', () => assert.strictEqual(verify({ statusCode: 200 }, { statusCode: 200, body: 'abc' }, 'abc')[0].json.filing, 'FILED'));
t('ALREADY_FILED_IDENTICAL: 409 put, readback equal', () => assert.strictEqual(verify({ statusCode: 409 }, { statusCode: 200, body: 'abc' }, 'abc')[0].json.filing, 'ALREADY_FILED_IDENTICAL'));
t('foreign bytes: 409 put, readback different -> refused, nothing overwritten', () => assert.throws(() => verify({ statusCode: 409 }, { statusCode: 200, body: 'foreign' }, 'abc'), /RETURN_FILE_CONFLICT_FOREIGN_BYTES/));
t('200 put but readback differs -> mismatch', () => assert.throws(() => verify({ statusCode: 200 }, { statusCode: 200, body: 'zzz' }, 'abc'), /RETURN_READBACK_MISMATCH/));
for (const rc of [401, 403, 404, 500, 503]) t('readback ' + rc + ' -> unverified, no success', () => assert.throws(() => verify({ statusCode: 500 }, { statusCode: rc, body: '' }, 'abc'), /RETURN_READBACK_UNVERIFIED/));
t('anchors are unique or build aborts', () => assert.throws(() => B.build({ nodes: [{ name: '2 — Validate Exact Assurance Package', parameters: { jsCode: 'x' } }] }, orig.worker), /ANCHOR_NOT_UNIQUE|NODE_MISSING/));
t('build is deterministic', () => assert.strictEqual(JSON.stringify(B.build(orig.caller, orig.worker)), JSON.stringify(B.build(orig.caller, orig.worker))));
console.log('pass', pass, 'fail', fail); process.exit(fail ? 1 : 0);
