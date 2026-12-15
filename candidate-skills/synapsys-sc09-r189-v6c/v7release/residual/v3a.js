const req=$('2 - Build Three Service Packages').all(), res=$input.all();
if(req.length<1||req.length>3||res.length!==req.length)throw new Error('RETURN_CARDINALITY_MISMATCH');
const jobs=new Set(), messages=new Set(), out=[];
const fields=['work_object_id','consumed_state_revision','expected_return','status','KNOWN','ASSESSED','INFERRED','completed_delta','remaining_delta','evidence_state','reality_state','ppv_state','authority_state','contradictions','learning','exactly_one_next_action','replay_validity'];
const present=v=>v!==null&&v!==undefined&&(typeof v==='string'?v.trim().length>0:typeof v==='object'?true:false);
const nonempty=v=>typeof v==='string'&&v.trim().length>0;
for(let i=0;i<res.length;i++){
 const pi=res[i].pairedItem, idx=pi&&typeof pi==='object'&&!Array.isArray(pi)&&Number.isInteger(pi.item)?pi.item:typeof pi==='number'?pi:null;
 if(!Number.isInteger(idx)||idx<0||idx>=req.length||jobs.has(idx))throw new Error('JOB_IDENTITY_BINDING_FAILED_'+i);
 jobs.add(idx);
 const meta=req[idx].json,j=res[i].json||{};
 if(j.stop_reason!=='end_turn')throw new Error('PROVIDER_STOP_NOT_COMPLETE_'+idx);
 if(typeof j.id!=='string'||!/^msg_[A-Za-z0-9]+$/.test(j.id)||j.role!=='assistant'||j.type!=='message'||messages.has(j.id))throw new Error('PROVIDER_IDENTITY_INVALID_'+idx);
 messages.add(j.id);
 if(j.model!=='claude-sonnet-5-5')throw new Error('PROVIDER_MODEL_MISMATCH_'+idx);
 if(!Array.isArray(j.content)||j.content.some(x=>!x||x.type!=='text'||typeof x.text!=='string'))throw new Error('PROVIDER_CONTENT_INVALID_'+idx);
 let o;try{o=JSON.parse(j.content.map(x=>x.text).join('\n').trim().replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,''));}catch{throw new Error('RETURN_JSON_'+idx);}
 if(!o||typeof o!=='object'||Array.isArray(o))throw new Error('RETURN_SCHEMA_'+idx);
 if(o.work_object_id!==meta.work_object_id||o.expected_return!==meta.expected_return||!Number.isInteger(o.consumed_state_revision)||o.consumed_state_revision!==meta.consumed_state_revision)throw new Error('RETURN_BINDING_'+idx);
 if(fields.some(k=>!Object.prototype.hasOwnProperty.call(o,k)||(k!=='consumed_state_revision'&&!present(o[k]))))throw new Error('RETURN_INCOMPLETE_'+idx);
 if(Object.getOwnPropertyNames(o).some(k=>!fields.includes(k)))throw new Error('RETURN_UNKNOWN_KEY_'+idx);
 if(['KNOWN','ASSESSED'].some(k=>!Array.isArray(o[k])||o[k].length<1)||!Array.isArray(o.INFERRED)||!Array.isArray(o.contradictions)||(typeof o.learning==='object'&&!Array.isArray(o.learning)&&Object.keys(o.learning).length<1)||(Array.isArray(o.learning)&&o.learning.length<1))throw new Error('RETURN_EMPTY_CONTAINER_'+idx);
 if(/\b(FAIL|FAILED|ERROR|REJECTED|BLOCKED|REFUSED|ABORT|ABORTED)\b/i.test(o.status))throw new Error('RETURN_STATUS_NOT_RETURNED_'+idx);
 if(/\n\s*(?:\d+[.)]|[-*])\s|;\s*(?:then|and)\b|\n.*\n/i.test(o.exactly_one_next_action.trim()))throw new Error('RETURN_NEXT_ACTION_NOT_SINGLE_'+idx);
 if(!['status','evidence_state','reality_state','authority_state','exactly_one_next_action','replay_validity'].every(k=>nonempty(o[k])))throw new Error('RETURN_FIELD_TYPE_'+idx);
 if(o.ppv_state!=='NO_MOVEMENT')throw new Error('PPV_VARIANCE_'+idx);
 if(o.authority_state!==meta.authority_state)throw new Error('AUTHORITY_VARIANCE_'+idx);
 out.push({json:{wave_id:meta.wave_id,work_object_id:meta.work_object_id,expected_return:meta.expected_return,status:'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED',provider_message_id:j.id,job_index:idx,return:o}});
}
return out;
