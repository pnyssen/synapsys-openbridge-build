// Suite A offline model: recoverable journal over a create-only store (maps to sp_create: conflictBehavior=fail).
// No new carrier/queue/ledger: this models the claim/return records the existing carrier already writes, with
// explicit reconciliation. Every external effect is idempotent by txn_id and fenced by an owner epoch.
'use strict';
const crypto=require('crypto'); const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const STATES=['INTENT','DISPATCHED','RECEIVED','RETURNED','ACCEPTED','CONSUMED','CAPACITY_RELEASED'];
class Crash extends Error{}
// store.create(path,bytes,writer)->'CREATED'|'EXISTS' ; store.read(path)->{bytes,writer}|null ; faults injected by wrapper
function txnId(scope){return sha([scope.scope_id,scope.assurance_expected_return,scope.packet_sha256].join('|')).slice(0,32);}
function head(store,txn){let last=null,prev='';for(const [i,s] of STATES.entries()){const r=store.read(`J/${txn}/${i}_${s}`);if(!r)break;const o=JSON.parse(r.bytes);if(o.prev!==prev)return {state:'CORRUPT'};prev=sha(r.bytes);last=s;}return {state:last,prev};}
function append(env,txn,state,body){ // durable transition: create-only, hash-chained, epoch-stamped
  const i=STATES.indexOf(state);const h=head(env.store,txn);
  const prev=i===0?'':(()=>{const r=env.store.read(`J/${txn}/${i-1}_${STATES[i-1]}`);return r?sha(r.bytes):null;})();
  if(prev===null)return 'GAP';
  const bytes=JSON.stringify({txn,state,prev,epoch:env.epoch,body:body||null});
  env.tick('before_journal:'+state);
  const r=env.store.create(`J/${txn}/${i}_${state}`,bytes,env.writer);
  env.tick('after_journal:'+state);
  return r;
}
function effect(env,txn,name,fn){ // remote effect is idempotent by key; local record is an observation, written after
  env.authority(txn,name);                       // A11: current scope/expiry/revocation/owner epoch checked HERE
  const key=txn+'|'+name; env.tick('before_effect:'+name);
  fn(key);                                       // remote dedupes by key: a repeat after a crash is a no-op
  env.tick('after_effect:'+name);
  return env.effects.create(`E/${txn}/${name}`,JSON.stringify({epoch:env.epoch}),env.writer);
}
const PLAN=[['INTENT',null],['DISPATCHED','dispatch'],['RECEIVED',null],['RETURNED',null],['ACCEPTED',null],['CONSUMED','consume'],['CAPACITY_RELEASED','release']];
// run/reconcile are the same function: derive position from durable state + effect observations, never from memory
function advance(env,txn,inputs){
  for(let guard=0;guard<20;guard++){
    const h=head(env.store,txn); if(h.state==='CORRUPT')return {ok:false,code:'JOURNAL_CORRUPT'};
    const idx=h.state?STATES.indexOf(h.state)+1:0; if(idx>=STATES.length)return {ok:true,code:'DONE',state:h.state};
    const [st,eff]=PLAN[idx];
    if(st==='RETURNED'){const ret=inputs.recipientReturn(txn); if(!ret)return {ok:true,code:'AWAIT_RETURN',state:h.state};
      if(ret.writer!==inputs.expectedRecipientWriter)return {ok:false,code:'RECIPIENT_PROVENANCE_MISMATCH'};}
    if(st==='ACCEPTED'){const v=inputs.acceptance(txn); if(!v)return {ok:true,code:'AWAIT_ACCEPTANCE',state:h.state};
      if(!inputs.acceptOk(v))return {ok:false,code:'ACCEPTANCE_REFUSED'};}
    if(eff){ // reconcile first: effect may already be applied although its journal record was lost
      effect(env,txn,eff,(key)=>inputs.run(eff,key));}
    const r=append(env,txn,st,null); if(r==='GAP')return {ok:false,code:'JOURNAL_GAP'};
    // r==='EXISTS' means another worker already recorded it: continue from durable truth (idempotent)
  }
  return {ok:false,code:'NO_PROGRESS'};
}
function retry(fn,max){let e;for(let i=0;i<max;i++){try{return {ok:true,v:fn()};}catch(x){if(x instanceof Crash)throw x;e=x;}}return {ok:false,error:String(e)};}
// A06 deterministic successor selection over lineage edges {id, supersedes, status}
function selectSuccessor(nodes){const by=new Map(nodes.map(n=>[n.id,n]));
  for(const n of nodes){let c=n,seen=new Set();while(c&&c.supersedes){if(seen.has(c.id))return {ok:false,code:'CYCLIC_LINEAGE'};seen.add(c.id);c=by.get(c.supersedes);}}
  const sup=new Set(nodes.map(n=>n.supersedes).filter(Boolean)); const heads=nodes.filter(n=>!sup.has(n.id));
  if(heads.length!==1)return {ok:false,code:heads.length?'AMBIGUOUS_HEADS':'NO_HEAD'};
  return {ok:true,head:heads[0].id,preserved_hold_lineage:nodes.filter(n=>n.status==='HOLD').map(n=>n.id)};}
// A09 mixed batch: isolate invalid items, keep valid siblings, shared controls unchanged
function processBatch(items,validate,handle){const res={ok:[],refused:[]};for(const it of items){const v=validate(it);if(!v.ok){res.refused.push({id:it.id,code:v.code});continue;}try{res.ok.push({id:it.id,r:handle(it)});}catch(e){res.refused.push({id:it.id,code:'HANDLER_ERROR'});}}return res;}
module.exports={STATES,Crash,txnId,head,append,effect,advance,retry,selectSuccessor,processBatch,sha};
