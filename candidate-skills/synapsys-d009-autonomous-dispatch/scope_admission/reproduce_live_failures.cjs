// Replays the LIVE Core (7N5mIIiAbGWoFsS2 v973f62bd) bounded-assurance functions and the LIVE Caller (WJxW3ouIYJ2CTMgh v339ea424)
// validation rules against the two successor packages. Offline: loads the extracted live code text, calls it, sends nothing.
const fs=require('fs'),vm=require('vm'),path=require('path');
const src=fs.readFileSync(path.join(__dirname,'live_core','core_d009-eq-5_bounded_fns_LIVE_973f62bd.js'),'utf8');
const ctx={}; vm.createContext(ctx); vm.runInContext(src+';this.fn=boundedSeparateAssurance;',ctx);
const WN='WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001', WA='WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001';
const H='05_AI_RETURNS_HASHED/';
const S149='8794b80fdbf9ace133b7a561dddc1f4954db875753c8a1817d450d7d4a661ec4', S56='d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269';
const pk={
 V7:{work_object_id:WN,state_revision:149,state_register_path:H+WN+'/STATE_CONTROL/STATE_v149.json',state_sha256:S149,controller_expected_return:'RETURN_PORTAL_ACCURACY_INVARIANT_V1',
     expected_return:'RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261215_V7',evidence_package_path:H+WN+'/CANDIDATES/ss_release_n8n_mcp_resolver_20261215_v7.sh',
     evidence_package_sha256:'8c3737bd5ae6adcd9c3c2c22f7e181857d61c658f206b427910b87c6f46574e3',state_hash:S149},
 V20:{work_object_id:WA,state_revision:56,state_register_path:H+WA+'/STATE_CONTROL/STATE_v56.json',state_sha256:S56,controller_expected_return:'ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767',
     expected_return:'RETURN_D009_TASK275_V20_SIGNING_ASSURANCE_20261215_V1',evidence_package_path:H+WA+'/RETURNS/RETURN_CLAUDE_CODE_TASK275_V20_EVIDENCE_INDEX_20261215_v1.md',
     evidence_package_sha256:'26d6cb024ee61b6e6535a733331980241f31bb948364fc7b1173703ba1f7599c',state_hash:S56}};
// positive control: the live CHG771 tuple (extracted from the same live text) must still be admitted
const chg771={work_object_id:WA,state_revision:56,state_register_path:H+WA+'/STATE_CONTROL/STATE_v56.json',state_sha256:S56,controller_expected_return:'ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767',
 expected_return:'RETURN_D009_CHG771_PRIMARY_CLASSIFIER_ASSURANCE_V1',evidence_package_path:H+WA+'/D007_RETURNS/RETURN_D007_CHG771_PRIMARY_CLASSIFIER_IMPLEMENTATION_V1.json',
 evidence_package_sha256:'ec7fab392d4a00b8248e99ff199a2c92c35d15f31ea8cc712e57d934885470d2',state_hash:S56};
function core(p){return !!ctx.fn(p,p.state_hash,p.evidence_package_sha256);}
function caller(p){const wo=p.work_object_id,e=p.expected_return,ev=p.evidence_package_path;
 if(!/^WO-[A-Z0-9][A-Z0-9-]{4,}$/.test(wo))return 'WORK_OBJECT_ID_INVALID';
 if(!/^RETURN_D009_[A-Z0-9_]+_V[0-9]+$/.test(e))return 'EXPECTED_RETURN_INVALID';
 if(!ev.startsWith(H+wo+'/')||ev.includes('..')||!/\.(md|json|txt)$/i.test(ev))return 'EVIDENCE_PATH_INVALID';
 return 'OK';}
let fail=0; const out=[];
function row(name,got,want){const ok=got===want;if(!ok)fail++;out.push((ok?'PASS ':'FAIL ')+name+' -> '+got);}
row('live Core admits legacy CHG771 tuple (positive control)',core(chg771),true);
row('live Core admits R189 V7 separate assurance return (defect if false)',core(pk.V7),false);
row('live Core admits V20 v2.0 separate assurance return (defect if false)',core(pk.V20),false);
row('live Caller accepts V7 evidence path (.sh) (defect if not OK)',caller(pk.V7),'EVIDENCE_PATH_INVALID');
row('live Caller accepts V20 evidence index path',caller(pk.V20),'OK');
const rootRel={...pk.V20,evidence_package_path:H+'20261215_RET_GEN_claude-code-ss_v20_11_7_release_v2.0.sh'};
row('live Caller accepts V20 release at WM root (.sh) as evidence',caller(rootRel),'EVIDENCE_PATH_INVALID');
const lower={...pk.V7,expected_return:'RETURN_D009_RESOLVER_V7_CHANGED_EFFECTS_20261215_v1'};
row('live Caller accepts a lower-case _v1 return name',caller(lower),'EXPECTED_RETURN_INVALID');
// structural defects read from the live Caller text (cited, not executed): overwrite=true upload, exists-then-write race, 15 min stale redispatch, single inlined evidence document
out.push('NOTE Caller upload URL is Files/add(...,overwrite=true) for both return and dispatch receipt (node 2 addUrl); exists-check and write are separate nodes (3,4,9): not atomic.');
out.push('NOTE Caller node 5 treats a dispatch receipt older than 15 minutes as stale and dispatches again: duplicate assurance possible, no claim record.');
out.push('NOTE Core node d009-eq-5 inlines exactly one evidence document into the prompt; a multi-file release can only be reviewed through that one document (no hash-bound member list).');
console.log(out.join('\n')); console.log(fail?('REPRODUCTION MISMATCH: '+fail):'REPRODUCED: all expectations met'); process.exit(fail?1:0);
