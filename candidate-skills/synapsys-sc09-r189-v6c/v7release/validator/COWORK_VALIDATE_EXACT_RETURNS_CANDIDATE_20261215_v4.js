const req=$('2 - Build Three Service Packages').all(), res=$input.all();
if(req.length<1||req.length>3||res.length!==req.length)throw new Error('RETURN_CARDINALITY_MISMATCH');
const FIELDS=['work_object_id','consumed_state_revision','expected_return','status','KNOWN','ASSESSED','INFERRED','completed_delta','remaining_delta','evidence_state','reality_state','ppv_state','authority_state','contradictions','learning','exactly_one_next_action','replay_validity','identity'];
const EVC=['OBSERVED','READBACK','RECOMPUTED','SOURCE_CLAIM','SIMULATED'], PROVEN=['OBSERVED','READBACK','RECOMPUTED'];
const DISP={RETURNED_COMPLETE:'COMPLETE_CANDIDATE',RETURNED_PARTIAL:'PARTIAL_EVIDENCE_ONLY',RETURNED_HOLD:'HOLD_EVIDENCE_ONLY'};
const IDK=['assignment_id','task_id','execution_id','collector_id','recipient'];
const ns=v=>typeof v==='string'&&v.trim().length>0, own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k), obj=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const hex=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v), line=v=>ns(v)&&!/[\r\n\0]/.test(v)&&v.length<=1000;
const exact=(o,keys)=>obj(o)&&Object.getOwnPropertyNames(o).length===keys.length&&keys.every(k=>own(o,k));
const canon=v=>Array.isArray(v)?'['+v.map(canon).join(',')+']':obj(v)?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}':JSON.stringify(v);
const fail=(c,i)=>{throw new Error(c+'_'+i)};
const jobs=new Set(), messages=new Set(), assigns=new Set(), out=[];
for(let i=0;i<res.length;i++){
 const pi=res[i].pairedItem, idx=pi&&typeof pi==='object'&&!Array.isArray(pi)&&Number.isInteger(pi.item)?pi.item:typeof pi==='number'?pi:null;
 if(!Number.isInteger(idx)||idx<0||idx>=req.length||jobs.has(idx))throw new Error('JOB_IDENTITY_BINDING_FAILED_'+i);
 jobs.add(idx);
 const meta=req[idx].json,j=res[i].json||{}, K=meta.contract;
 if(!obj(K)||!ns(K.contract_id)||!ns(K.provider)||!Array.isArray(K.allowed_models)||K.allowed_models.length<1||!K.allowed_models.every(ns)||!Array.isArray(K.status_vocabulary)||K.status_vocabulary.length<1||!K.status_vocabulary.every(s=>own(DISP,s)))fail('CONTRACT_MISSING_OR_INVALID',idx);
 if(!obj(meta.identity)||!exact(meta.identity,IDK)||!IDK.every(k=>ns(meta.identity[k])))fail('REQUEST_IDENTITY_INVALID',idx);
 if(assigns.has(meta.identity.assignment_id))fail('DUPLICATE_ASSIGNMENT_IN_BATCH',idx);
 assigns.add(meta.identity.assignment_id);
 if(j.stop_reason!=='end_turn')fail('PROVIDER_STOP_NOT_COMPLETE',idx);
 if(typeof j.id!=='string'||!/^msg_[A-Za-z0-9]+$/.test(j.id)||j.role!=='assistant'||j.type!=='message'||messages.has(j.id))fail('PROVIDER_IDENTITY_INVALID',idx);
 messages.add(j.id);
 if(K.provider!=='anthropic'||typeof j.model!=='string'||!K.allowed_models.includes(j.model))fail('PROVIDER_MODEL_NOT_IN_CONTRACT',idx);
 if(!Array.isArray(j.content)||j.content.some(x=>!x||x.type!=='text'||typeof x.text!=='string'))fail('PROVIDER_CONTENT_INVALID',idx);
 let o;try{o=JSON.parse(j.content.map(x=>x.text).join('\n').trim().replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,''));}catch{fail('RETURN_JSON',idx)}
 if(!obj(o))fail('RETURN_SCHEMA',idx);
 if(Object.getOwnPropertyNames(o).some(k=>!FIELDS.includes(k)))fail('RETURN_UNKNOWN_KEY',idx);
 if(FIELDS.some(k=>!own(o,k)))fail('RETURN_INCOMPLETE',idx);
 if(o.work_object_id!==meta.work_object_id||o.expected_return!==meta.expected_return)fail('RETURN_BINDING',idx);
 if(!Number.isInteger(o.consumed_state_revision)||o.consumed_state_revision!==meta.consumed_state_revision)fail('STALE_OR_UNBOUND_STATE',idx);
 if(!exact(o.identity,IDK)||IDK.some(k=>o.identity[k]!==meta.identity[k]))fail('IDENTITY_NOT_BOUND_TO_ASSIGNMENT',idx);
 if(!K.status_vocabulary.includes(o.status))fail('STATUS_NOT_IN_VOCABULARY',idx);
 if(!Array.isArray(o.KNOWN)||o.KNOWN.length<1)fail('KNOWN_EMPTY',idx);
 for(const e of o.KNOWN){
  if(!exact(e,['claim','evidence_class','source']))fail('KNOWN_ELEMENT_INVALID',idx);
  if(!line(e.claim)||!EVC.includes(e.evidence_class))fail('KNOWN_ELEMENT_INVALID',idx);
  if(PROVEN.includes(e.evidence_class)){ if(!exact(e.source,['path','sha256'])||!line(e.source.path)||!hex(e.source.sha256))fail('KNOWN_PROVENANCE_MISSING',idx); }
  else if(e.source!==null)fail('KNOWN_PROVENANCE_UNEXPECTED',idx);
 }
 if(!Array.isArray(o.ASSESSED)||o.ASSESSED.length<1||o.ASSESSED.some(e=>!exact(e,['claim','basis'])||!line(e.claim)||!line(e.basis)))fail('ASSESSED_ELEMENT_INVALID',idx);
 if(!Array.isArray(o.INFERRED)||o.INFERRED.some(s=>!line(s)))fail('INFERRED_INVALID',idx);
 if(!Array.isArray(o.contradictions)||o.contradictions.some(s=>!line(s)))fail('CONTRADICTIONS_INVALID',idx);
 if(!(Array.isArray(o.learning)?o.learning.length>0&&o.learning.every(line):line(o.learning)))fail('LEARNING_INVALID',idx);
 for(const k of ['completed_delta','remaining_delta','evidence_state','reality_state','replay_validity'])if(!ns(o[k]))fail('RETURN_FIELD_TYPE',idx);
 const n=o.exactly_one_next_action;
 if(!exact(n,['action','owner','trigger'])||!line(n.action)||!line(n.owner)||!line(n.trigger)||/(?:^|\s)(?:\d+[.)]|[-*])\s|;\s*(?:then|and)\b/i.test(n.action))fail('NEXT_ACTION_NOT_SINGLE_STRUCTURED',idx);
 if(o.ppv_state!=='NO_MOVEMENT')fail('PPV_VARIANCE',idx);
 if(o.authority_state!==meta.authority_state)fail('AUTHORITY_VARIANCE',idx);
 const disposition=DISP[o.status];
 if(disposition==='COMPLETE_CANDIDATE'&&(o.contradictions.length>0||!o.KNOWN.some(e=>PROVEN.includes(e.evidence_class))))fail('COMPLETE_NOT_SUPPORTED',idx);
 out.push({json:{wave_id:meta.wave_id,work_object_id:meta.work_object_id,expected_return:meta.expected_return,status:'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED',disposition,accepted:false,linkage_eligible:disposition==='COMPLETE_CANDIDATE',contract_id:K.contract_id,identity:meta.identity,provider_message_id:j.id,provider_model:j.model,job_index:idx,idempotency_key:meta.identity.task_id+'|'+meta.identity.assignment_id+'|'+meta.expected_return,return_canonical:canon(o),return:o}});
}
return out;
