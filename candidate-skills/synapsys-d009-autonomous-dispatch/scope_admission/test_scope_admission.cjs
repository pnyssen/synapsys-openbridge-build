// Offline tests for scope_admission.js. Fixture member bytes are SYNTHETIC (names/paths/state/controller/return identities are the real ones);
// no live system is contacted. Also replays the LIVE Core predicate on the same packets for a before/after comparison.
const assert=require('assert'),fs=require('fs'),vm=require('vm'),path=require('path');
const A=require('./scope_admission.js'); const H=A.H;
const WN='WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001', WA='WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001';
const S149='8794b80fdbf9ace133b7a561dddc1f4954db875753c8a1817d450d7d4a661ec4', S56='d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269';
const NOW=Date.parse('2026-12-15T12:00:00Z'), CTX='SYNAPSYS_INTERNAL';
const cfg={registrars:['D007_RELEASE_AUTHORITY'],contexts:[CTX]};
function world(kind){
  const files={};
  const mk=(p,txt)=>{files[p]=Buffer.from(txt);return {path:p,bytes:files[p].length,sha256:A.sha(files[p])};};
  let wo,rev,st,ctl,ret,members,mpath;
  if(kind==='V7'){wo=WN;rev=149;st=S149;ctl='RETURN_PORTAL_ACCURACY_INVARIANT_V1';ret='RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261215_V7';
    const b=H+WN+'/CANDIDATES/';members=['ss_release_n8n_mcp_resolver_20261215_v7.sh','ss_rollback_n8n_mcp_resolver_20261215_v7_recovery_v1.sh','d007_console_place_n8n_resolver_v7_createonly_v1.sh','phil_mac_run_n8n_resolver_release_v7.sh','PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_v7.sh','PHIL_MAC_SIGN_N8N_RESOLVER_RECOVERY_20261215_v7.sh'].map(n=>mk(b+n,'fixture '+n));
    mpath=H+WN+'/CANDIDATES/MANIFEST_R189_V7_EVIDENCE_20261215_v1.json';}
  else{wo=WA;rev=56;st=S56;ctl='ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767';ret='RETURN_D009_TASK275_V20_SIGNING_ASSURANCE_20261215_V1';
    members=['ss_v20_11_7_release_v2.0.sh','ss_v20_11_7_release_v2.0_prompt.md','custody_v2.0.sh'].map(n=>mk(H+'20261215_RET_GEN_claude-code-'+n,'fixture '+n));
    mpath=H+WA+'/RETURNS/MANIFEST_V20_V2_0_EVIDENCE_20261215_v1.json';}
  const man=A.seal({manifest_id:'M-'+kind,work_object_id:wo,members,manifest_sha256:''},'manifest_sha256');
  files[mpath]=Buffer.from(JSON.stringify(man));
  const rec=A.seal({scope_id:'SCOPE-'+kind+'-20261215',context:CTX,work_object_id:wo,state_revision:rev,state_sha256:st,controller_expected_return:ctl,
    assurance_expected_return:ret,manifest_sha256:man.manifest_sha256,route:'EXECUTABLE',reviewer_ids:['CODEX_D009_EXEC'],status:'ACTIVE',
    not_before:'2026-12-15T00:00:00Z',expires_at:'2026-12-22T00:00:00Z',max_claims:1,registrar_ref:'D007_RELEASE_AUTHORITY',
    member_roots:kind==='V7'?[H+WN+'/']:[H+WA+'/',H+'20261215_RET_GEN_claude-code-'],record_sha256:''},'record_sha256');
  const pkt={work_object_id:wo,context:CTX,state_revision:rev,state_sha256:st,controller_expected_return:ctl,expected_return:ret,
    evidence_package_path:mpath,evidence_package_sha256:man.manifest_sha256};
  const c={registry:[rec],claims:{},now:NOW,cfg,stateExpectedReturn:ctl,stateRawHash:st,evidenceRawHash:man.manifest_sha256,
    fetchBytes:p=>files[p]||null,readManifest:p=>files[p]?JSON.parse(files[p].toString()):null,reviewer:{id:'CODEX_D009_EXEC',can_execute:true}};
  return {pkt,c,rec,man,files,mpath};
}
let n=0,f=0; const out=[];
function t(name,fn){n++;try{fn();out.push('PASS '+name);}catch(e){f++;out.push('FAIL '+name+' :: '+e.message);}}
const code=(w,mut)=>{const x=world(w);if(mut)mut(x);return A.admit(x.pkt,x.c);};
for(const k of ['V7','V20']){
  t(k+' legitimate successor admitted, executable clearance',()=>{const r=code(k);assert.strictEqual(r.code,'ADMITTED');assert.strictEqual(r.clearance_class,'EXECUTED_ASSURANCE');});
  t(k+' unregistered scope refused',()=>assert.strictEqual(code(k,x=>{x.c.registry=[];}).code,'SCOPE_UNREGISTERED'));
  t(k+' other assurance return name refused (not generic wildcard)',()=>assert.strictEqual(code(k,x=>{x.pkt.expected_return=x.pkt.expected_return.replace(/_V(\d+)$/,'_V9$1');}).code,'SCOPE_UNREGISTERED'));
  t(k+' changed member bytes refused',()=>assert.strictEqual(code(k,x=>{const p=x.man.members[0].path;x.files[p]=Buffer.from('tampered');}).code,'MANIFEST_MEMBER_BYTES_MISMATCH'));
  t(k+' same-length changed member refused by hash',()=>assert.strictEqual(code(k,x=>{const p=x.man.members[0].path;x.files[p]=Buffer.from('X'.repeat(x.man.members[0].bytes));}).code,'MANIFEST_MEMBER_HASH_MISMATCH'));
  t(k+' manifest edited (member hash swapped) refused',()=>assert.strictEqual(code(k,x=>{x.man.members[0].sha256='0'.repeat(64);x.files[x.mpath]=Buffer.from(JSON.stringify(x.man));}).code,'MANIFEST_SELF_HASH_MISMATCH'));
  t(k+' evidence hash differing from record refused',()=>assert.strictEqual(code(k,x=>{x.pkt.evidence_package_sha256='a'.repeat(64);x.c.evidenceRawHash='a'.repeat(64);}).code,'SCOPE_MANIFEST_HASH_MISMATCH'));
  t(k+' wrong state hash refused',()=>assert.strictEqual(code(k,x=>{x.pkt.state_sha256='b'.repeat(64);}).code,'STATE_HASH_MISMATCH'));
  t(k+' state revision drift refused',()=>assert.strictEqual(code(k,x=>{x.pkt.state_revision+=1;}).code,'SCOPE_STATE_REVISION_MISMATCH'));
  t(k+' controller return altered refused',()=>assert.strictEqual(code(k,x=>{x.pkt.controller_expected_return='RETURN_X';}).code,'CONTROLLER_RETURN_MISMATCH'));
  t(k+' wrong Context refused',()=>assert.strictEqual(code(k,x=>{x.pkt.context='OTHER_CONTEXT';}).code,'SCOPE_CONTEXT_MISMATCH'));
  t(k+' wrong work object refused',()=>assert.strictEqual(code(k,x=>{x.pkt.work_object_id=(k==='V7'?WA:WN);x.c.stateExpectedReturn=x.pkt.controller_expected_return;}).code,'SCOPE_WORK_OBJECT_MISMATCH'));
  t(k+' expired authority refused',()=>assert.strictEqual(code(k,x=>{x.c.now=Date.parse('2026-12-23T00:00:00Z');}).code,'SCOPE_AUTHORITY_EXPIRED'));
  t(k+' not-yet-valid refused',()=>assert.strictEqual(code(k,x=>{x.c.now=Date.parse('2026-12-14T00:00:00Z');}).code,'SCOPE_NOT_YET_VALID'));
  t(k+' revoked scope refused',()=>assert.ok(/^SCOPE_NOT_ACTIVE/.test(code(k,x=>{x.c.registry=[A.seal({...x.rec,status:'REVOKED'},'record_sha256')];}).code)));
  t(k+' tampered record (field edited, hash stale) refused',()=>assert.strictEqual(code(k,x=>{x.c.registry=[{...x.rec,expires_at:'2030-01-01T00:00:00Z'}];}).code,'SCOPE_RECORD_TAMPERED'));
  t(k+' unauthorised registrar (self-registered) refused',()=>assert.strictEqual(code(k,x=>{x.c.registry=[A.seal({...x.rec,registrar_ref:'CLAUDE_CODE_LANE'},'record_sha256')];}).code,'SCOPE_REGISTRAR_UNAUTHORISED'));
  t(k+' duplicate claim by a different packet refused',()=>assert.strictEqual(code(k,x=>{x.c.claims[x.rec.scope_id+'|'+x.rec.assurance_expected_return]={packet_sha256:'c'.repeat(64),state:'DISPATCHED'};}).code,'DUPLICATE_CLAIM'));
  t(k+' same packet resumes the same claim (no second claim)',()=>{const x=world(k);const a=A.admit(x.pkt,x.c);x.c.claims[a.claim_key]={packet_sha256:a.packet_sha256,state:'DISPATCHED'};const b=A.admit(x.pkt,x.c);assert.strictEqual(b.code,'ADMITTED_RESUME_SAME_CLAIM');assert.strictEqual(b.claim_key,a.claim_key);});
  t(k+' consumed scope cannot be reused',()=>{const x=world(k);const a=A.admit(x.pkt,x.c);x.c.claims[a.claim_key]={packet_sha256:a.packet_sha256,state:'RETURNED'};assert.strictEqual(A.admit(x.pkt,x.c).code,'SCOPE_ALREADY_CONSUMED');});
  t(k+' member path traversal refused',()=>{const x=world(k);const m=JSON.parse(JSON.stringify(x.man));m.members[0].path=m.members[0].path+'/../../x';const sm=A.seal(m,'manifest_sha256');assert.strictEqual(A.verifyManifest(sm,{allowedRoots:[H]},()=>Buffer.from('a')).code,'MANIFEST_MEMBER_INVALID');});
  t(k+' member outside registered roots refused',()=>{const x=world(k);const m=A.seal({...x.man,members:[{...x.man.members[0],path:'02_ACTIVE_CONTEXTS/other/y.sh'}]},'manifest_sha256');assert.strictEqual(A.verifyManifest(m,{allowedRoots:[H]},()=>Buffer.from('a')).code,'MANIFEST_MEMBER_OUT_OF_ROOT');});
  t(k+' duplicate manifest member refused',()=>{const x=world(k);const m=A.seal({...x.man,members:[x.man.members[0],x.man.members[0]]},'manifest_sha256');assert.strictEqual(A.verifyManifest(m,{allowedRoots:[H]},p=>x.files[p]).code,'MANIFEST_DUPLICATE_MEMBER');});
  t(k+' static-only reviewer cannot carry executable scope',()=>assert.strictEqual(code(k,x=>{x.c.reviewer={id:'V2_STATIC_OPENAI',can_execute:false};}).code,'REVIEWER_NOT_EXECUTABLE_OR_NOT_BOUND'));
  t(k+' unbound executable reviewer refused',()=>assert.strictEqual(code(k,x=>{x.c.reviewer={id:'SOME_OTHER',can_execute:true};}).code,'REVIEWER_NOT_EXECUTABLE_OR_NOT_BOUND'));
  t(k+' static route yields no signing clearance',()=>{const x=world(k);x.c.registry=[A.seal({...x.rec,route:'STATIC',reviewer_ids:['V2_STATIC_OPENAI']},'record_sha256')];x.c.reviewer={id:'V2_STATIC_OPENAI',can_execute:false};const r=A.admit(x.pkt,x.c);assert.strictEqual(r.ok,true);assert.strictEqual(r.clearance_class,'STATIC_REVIEW_ONLY_NO_SIGNING_CLEARANCE');});
}
t('same controller/assurance return needs no scope (legacy path unchanged)',()=>{const x=world('V7');x.pkt.expected_return=x.pkt.controller_expected_return;const r=A.admit(x.pkt,x.c);assert.ok(/^(SAME_RETURN|EXPECTED_RETURN_INVALID)/.test(r.code));});
// filing: atomic create-only + lost acknowledgement
function store(){const m={};return {m,putIfAbsent(p,b){if(m[p])return 'EXISTS';m[p]=b;return 'CREATED';},read:p=>m[p]||null};}
t('create-only filing creates once',()=>{const s=store();const r=A.fileCreateOnly(s,'p',Buffer.from('a'));assert.strictEqual(r.code,'CREATED');});
t('second filing of same bytes is idempotent, not an overwrite',()=>{const s=store();A.fileCreateOnly(s,'p',Buffer.from('a'));assert.strictEqual(A.fileCreateOnly(s,'p',Buffer.from('a')).code,'EXISTS_SAME_BYTES');});
t('filing different bytes over existing is refused, original intact',()=>{const s=store();A.fileCreateOnly(s,'p',Buffer.from('a'));const r=A.fileCreateOnly(s,'p',Buffer.from('b'));assert.strictEqual(r.code,'EXISTS_DIFFERENT_BYTES_NO_OVERWRITE');assert.strictEqual(s.m.p.toString(),'a');});
t('lost acknowledgement (write landed, response lost) recovers by readback',()=>{const s=store();const w=s.putIfAbsent;let first=true;s.putIfAbsent=(p,b)=>{w(p,b);if(first){first=false;throw new Error('timeout after write');}return 'EXISTS';};assert.strictEqual(A.fileCreateOnly(s,'p',Buffer.from('a')).code,'RECOVERED_SAME_BYTES');});
t('lost acknowledgement with a different winner is refused, not overwritten',()=>{const s=store();s.m.p=Buffer.from('other');s.putIfAbsent=()=>{throw new Error('timeout');};assert.strictEqual(A.fileCreateOnly(s,'p',Buffer.from('a')).code,'EXISTS_DIFFERENT_BYTES_NO_OVERWRITE');});
t('write that never landed retries and reports unconfirmed when it keeps failing',()=>{const s=store();s.putIfAbsent=()=>{throw new Error('down');};assert.strictEqual(A.fileCreateOnly(s,'p',Buffer.from('a'),1).code,'FILING_UNCONFIRMED');});
t('concurrent writers: exactly one CREATED',()=>{const s=store();const a=A.fileCreateOnly(s,'p',Buffer.from('a')),b=A.fileCreateOnly(s,'p',Buffer.from('b'));assert.deepStrictEqual([a.code,b.code],['CREATED','EXISTS_DIFFERENT_BYTES_NO_OVERWRITE']);});
// before/after against the LIVE Core predicate
const src=fs.readFileSync(path.join(__dirname,'live_core','core_d009-eq-5_bounded_fns_LIVE_973f62bd.js'),'utf8');
const vc={};vm.createContext(vc);vm.runInContext(src+';this.fn=boundedSeparateAssurance;',vc);
for(const k of ['V7','V20']){const x=world(k);
  t(k+' BEFORE: live Core refuses this separate return',()=>assert.ok(!vc.fn({...x.pkt,state_hash:x.pkt.state_sha256},x.pkt.state_sha256,x.pkt.evidence_package_sha256)));
  t(k+' AFTER: registered-scope admission accepts the same packet',()=>assert.strictEqual(A.admit(x.pkt,x.c).ok,true));}
console.log(out.join('\n'));console.log(`\n${n-f}/${n} passed`);process.exit(f?1:0);
