'use strict';
// usage: node repro.cjs <validator.js> <gate.cjs> <admission-txn.cjs>  -- same scenarios against prior (v4) and corrected (v5) sources
const fs=require('fs'),path=require('path');const src=fs.readFileSync(process.argv[2],'utf8');const G=require(path.resolve(process.argv[3]));const {memStore}=require(path.resolve(process.argv[4]));
const K={contract_id:'C',provider:'anthropic',allowed_models:['claude-sonnet-5-5'],status_vocabulary:['RETURNED_COMPLETE','RETURNED_PARTIAL','RETURNED_HOLD']};
const ID=i=>({assignment_id:'ASG-'+i,task_id:'T'+(270+i),execution_id:'EXE-'+i,collector_id:'COL-'+i,recipient:'WORKER'});
const META=i=>({json:{wave_id:'W',work_object_id:'WO-'+i,expected_return:'RET-'+i,consumed_state_revision:149,authority_state:'NO_AUTHORITY_CONFERRED',contract:K,identity:ID(i)}});
const good=i=>({KNOWN:[{claim:'c',evidence_class:'RECOMPUTED',source:{path:'p',sha256:'a'.repeat(64)}}],ASSESSED:[{claim:'c',basis:'b'}],INFERRED:[],completed_delta:'x',remaining_delta:'y',evidence_state:'E',reality_state:'R',ppv_state:'NO_MOVEMENT',authority_state:'NO_AUTHORITY_CONFERRED',contradictions:[],learning:'l',exactly_one_next_action:{action:'a',owner:'o',trigger:'t'},replay_validity:'v',identity:ID(i),work_object_id:'WO-'+i,consumed_state_revision:149,expected_return:'RET-'+i,status:'RETURNED_COMPLETE'});
const resp=(i,o)=>({json:{id:'msg_0'+i,type:'message',role:'assistant',model:'claude-sonnet-5-5',stop_reason:'end_turn',content:[{type:'text',text:JSON.stringify(o)}]},pairedItem:{item:i}});
const q=[0,1,2].map(META),r=[0,1,2].map(i=>resp(i,good(i)));const bad=good(1);bad.status='ACCEPTED';r[1]=resp(1,bad);
let valid=0,note='';try{const o=new Function('$','$input',src)(()=>({all:()=>q}),{all:()=>r});valid=o.filter(x=>x.json.linkage_eligible).length;note='returned '+o.length+' items'}catch(e){note='batch threw '+e.message}
console.log('R1 A09 one invalid of three: valid siblings preserved = '+valid+' of 2 ('+note+')');
const ctx={current_state_revision:149};const mk=t=>({idempotency_key:t+'|A|R',return_canonical:'{"t":"'+t+'"}',accepted:false,status:'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED',disposition:'COMPLETE_CANDIDATE',return:{consumed_state_revision:149},identity:{task_id:t,assignment_id:'ASG-'+t,collector_id:'COL'}});
// R2 A10: crash after link create, before release create
{const b=memStore();const it=mk('T9');G.consume(b,it,ctx);const real=b.create;let n=0;const io={read:b.read,list:b.list,create:(p,x)=>{if(p.startsWith('CAPACITY_RELEASED/'))throw new Error('CRASH');return real(p,x)}};
 try{G.link(io,it,{accepted_by:'D009',accepted_payload_sha256:G.sha(it.return_canonical)})}catch{}
 const again=G.link(b,it,{accepted_by:'D009',accepted_payload_sha256:G.sha(it.return_canonical)});
 console.log('R2 A10 crash between link and release, restart re-entry: result='+again.result+' releases='+b.list('CAPACITY_RELEASED').length+' (want 1)');
 const rb=memStore();rb.create('SLOTS/T9.ASG-T9.json',Buffer.from('{"task":"T9","assignment":"ASG-T9"}'));rb.create('LINKS/T9.json',Buffer.from('{"task":"T9","assignment":"ASG-T9"}'));
 console.log('R3 A10 linked task without release: refill assigns '+G.refill(rb,1,[{task:'T1',assignment:'ASG-T1'}]).assigned.length+' (want 1, else capacity leaked)');}
{const b=memStore();const it=mk('T9');G.consume(b,it,ctx);console.log('R4 delayed redelivery after revision advance: '+G.consume(b,it,{current_state_revision:151}).result+' (want REPLAY)');}
console.log('R5 A06 cyclic lineage: '+G.selectSuccessor([{id:'a',disposition:'COMPLETE_CANDIDATE',accepted:true,supersedes:['b']},{id:'b',disposition:'COMPLETE_CANDIDATE',accepted:true,supersedes:['a']}]).state+' (want HOLD_CYCLIC_LINEAGE)');
{const b=memStore();const it=mk('T9');G.consume(b,it,ctx);const f={...it,return_canonical:'{"t":"forged"}'};console.log('R6 link of payload differing from recorded consumption: '+G.link(b,f,{accepted_by:'D009',accepted_payload_sha256:G.sha(f.return_canonical)}).result+' (want PAYLOAD_NOT_RECORDED)');}
{let big=good(1);big.KNOWN=Array.from({length:5000},()=>({claim:'c',evidence_class:'SOURCE_CLAIM',source:null}));const r2=[0,1,2].map(i=>resp(i,good(i)));r2[1]=resp(1,big);let t='';try{const o=new Function('$','$input',src)(()=>({all:()=>q}),{all:()=>r2});t=o[1].json.error_code||'accepted '+o[1].json.disposition}catch(e){t='threw '+e.message}console.log('R7 A12 5000-element KNOWN: '+t+' (want RETURN_TOO_LARGE)');}
