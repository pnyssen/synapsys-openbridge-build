'use strict';
// F5 release-ready delta (CANDIDATE, offline): create-only filing for caller WJxW3ouIYJ2CTMgh (v339ea424) and worker 5HAmg7T5MnldLiGj (vdcc06a65).
// usage: node build-f5-create-only-delta.cjs <caller_live.json> <worker_live.json> <outdir>   (live = n8n get_workflow export, unchanged)
// Deterministic anchored patches; every anchor must match exactly once or the build aborts. No network. Never activates, never writes n8n.
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
function patchNode(wf, name, fn) { const n = wf.nodes.find(x => x.name === name); if (!n) throw new Error('NODE_MISSING ' + name); fn(n); }
function once(s, a, b) { const i = s.indexOf(a); if (i < 0 || s.indexOf(a, i + 1) >= 0) throw new Error('ANCHOR_NOT_UNIQUE ' + JSON.stringify(a.slice(0, 60))); return s.replace(a, () => b); }

const IDEM_GUARD = "const _st=x=>Number(x.statusCode||x.status||0);\nfor(const [_n,_x] of [['RETURN',ret],['DISPATCH',disp]]){ if(![200,404].includes(_st(_x))) throw new Error('LOOKUP_UNVERIFIED_NO_LAUNCH:'+_n+':'+_st(_x)); }\n";
const TRUSTED_URL = "const _wo=String(req.work_object_id||''),_ex=String(req.expected_return||'');\nif(!/^WO-[A-Z0-9][A-Z0-9-]{4,}$/.test(_wo)||!/^RETURN_D009_[A-Z0-9_]+_V[0-9]+$/.test(_ex)) throw new Error('RETURN_IDENTITY_INVALID');\nconst _folder='/sites/SynapSys/Shared Documents/SynapSys-Control/11_WORKING_MEMORY/05_AI_RETURNS_HASHED/'+_wo;\nconst _site='https://synapsysgroup.sharepoint.com/sites/SynapSys';\nconst _up=_site+\"/_api/web/GetFolderByServerRelativeUrl('\"+_folder+\"')/Files/add(url='\"+_ex+\".md',overwrite=false)\";\nconst _rb=_site+\"/_api/web/GetFileByServerRelativeUrl('\"+_folder+'/'+_ex+\".md')/$value\";\n";
const VERIFY_CODE = "// F5: create-only filing outcome + exact readback. Foreign or different bytes are never accepted; nothing is overwritten.\nconst a=$('3 — Validate and Build Durable Return').first().json;\nconst put=$('4 — File Durable D009 Return').first().json||{};\nconst rb=$input.first().json||{};\nconst pc=Number(put.statusCode||put.status||0), rc=Number(rb.statusCode||rb.status||0);\nconst body=typeof rb.body==='string'?rb.body:(rb.body&&rb.body.data?String(rb.body.data):'');\nif(rc!==200) throw new Error('RETURN_READBACK_UNVERIFIED:'+rc+':put='+pc);\nif(body!==a.durable_return_content) throw new Error(pc>=200&&pc<300?'RETURN_READBACK_MISMATCH':'RETURN_FILE_CONFLICT_FOREIGN_BYTES');\nreturn [{json:{...a,filing:(pc>=200&&pc<300)?'FILED':'ALREADY_FILED_IDENTICAL'}}];";

function build(callerLive, workerLive) {
  const c = JSON.parse(JSON.stringify(callerLive)), w = JSON.parse(JSON.stringify(workerLive));
  for (const x of [c, w]) { delete x.activeVersion; delete x.shared; }
  patchNode(c, '2 — Validate Exact Assurance Package', n => { n.parameters.jsCode = once(n.parameters.jsCode, ",overwrite=true)\"", ",overwrite=false)\""); });
  patchNode(c, '5 — Resolve Idempotency State', n => { n.parameters.jsCode = once(n.parameters.jsCode, "const returnExists=code(ret)===200;", IDEM_GUARD + "const returnExists=code(ret)===200;"); });
  patchNode(w, '3 — Validate and Build Durable Return', n => {
    n.parameters.jsCode = once(n.parameters.jsCode, "const md=['# '+req.expected_return,'',", TRUSTED_URL + "const md=['# '+req.expected_return,'',");
    n.parameters.jsCode = once(n.parameters.jsCode, "return [{json:{...req,d009_result:j,verdict,durable_return_content:md}}];", "return [{json:{...req,d009_result:j,verdict,durable_return_content:md,return_upload_url:_up,return_readback_url:_rb}}];");
  });
  patchNode(w, '4 — File Durable D009 Return', n => { const r = n.parameters.options.response.response; r.neverError = true; r.fullResponse = true; });
  w.nodes.push({ id: 'w4b', name: '4B — Readback Durable Return', type: 'n8n-nodes-base.httpRequest', typeVersion: 4.2, position: [910, 0],
    credentials: JSON.parse(JSON.stringify(w.nodes.find(x => x.id === 'w4').credentials)),
    parameters: { authentication: 'predefinedCredentialType', nodeCredentialType: 'microsoftSharePointOAuth2Api', method: 'GET', url: "={{ $('3 — Validate and Build Durable Return').first().json.return_readback_url }}",
      options: { response: { response: { fullResponse: true, neverError: true, responseFormat: 'text' } } } } });
  w.nodes.push({ id: 'w4c', name: '4C — Verify Create-Only And Readback', type: 'n8n-nodes-base.code', typeVersion: 2, position: [1040, 0], parameters: { jsCode: VERIFY_CODE, language: 'javaScript', mode: 'runOnceForAllItems' } });
  w.nodes.find(x => x.id === 'w5').position = [1170, 0];
  w.connections['4 — File Durable D009 Return'] = { main: [[{ node: '4B — Readback Durable Return', type: 'main', index: 0 }]] };
  w.connections['4B — Readback Durable Return'] = { main: [[{ node: '4C — Verify Create-Only And Readback', type: 'main', index: 0 }]] };
  w.connections['4C — Verify Create-Only And Readback'] = { main: [[{ node: '5 — Worker Terminal', type: 'main', index: 0 }]] };
  return { caller: c, worker: w };
}
module.exports = { build, IDEM_GUARD, TRUSTED_URL, VERIFY_CODE };
if (require.main === module) {
  const [cf, wf, out] = process.argv.slice(2); fs.mkdirSync(out, { recursive: true });
  const r = build(JSON.parse(fs.readFileSync(cf)), JSON.parse(fs.readFileSync(wf)));
  for (const [k, v] of Object.entries(r)) { const b = JSON.stringify(v); fs.writeFileSync(path.join(out, 'TARGET_F5_' + k.toUpperCase() + '.json'), b); console.log(k, b.length, sha(b)); }
}
