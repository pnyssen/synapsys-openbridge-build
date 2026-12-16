'use strict';
// Non-network, non-mutating candidate. Adapter must supply verified receipts.
const { createHash } = require('node:crypto');
const MODEL = { haiku:'claude-haiku-5-5', sonnet:'claude-sonnet-5-5' };
const ROUTINE = new Set(['classification','extraction','routing_preparation']);
const BASE = { [MODEL.haiku]:[100,125,200,10,500], [MODEL.sonnet]:[2000,2500,4000,100,10000] }; // nanoUSD/token
const fail = m => { throw new Error(m); };
const digest = s => createHash('sha256').update(s,'utf8').digest('hex');
function integer(x, name) { if(!Number.isSafeInteger(x)||x<0) fail('INVALID_'+name); return x; }
function price(model,total) { const p=BASE[model]; if(!p) fail('UNAPPROVED_MODEL'); return model===MODEL.haiku&&total>100000?p.map(x=>x*5):p; }
// trusted is resolved by the controller, NEVER supplied by model output or webhook caller.
function prepare(job,trusted) {
  for (const k of ['wave_id','work_object_id','context','primary_service','consumed_state_revision','objective','expected_return','authority_state']) if(job[k]===undefined||job[k]===null||!String(job[k]).trim()) fail('MISSING_'+k);
  if(!trusted || trusted.billingVerified!==true || trusted.creditEligibilityVerified!==true || trusted.autoReloadOff!==true || trusted.rightsVerified!==true) fail('BILLING_OR_RIGHTS_UNVERIFIED');
  for(const k of ['work_object_id','context','primary_service','consumed_state_revision','authority_state','expected_return']) if(trusted[k]!==job[k]) fail('STATE_OR_SCOPE_MISMATCH_'+k);
  if(!['ANALYSIS_ONLY_NO_AUTHORITY','FILED_EVIDENCE_ONLY_NO_AUTHORITY'].includes(job.authority_state)) fail('UNSUPPORTED_AUTHORITY');
  if(typeof trusted.organization!=='string'||!trusted.organization||typeof trusted.workspace!=='string'||!trusted.workspace) fail('MISSING_CACHE_SCOPE');
  if(trusted.referenceFreshnessVerified!==true || typeof trusted.referenceText!=='string' || !trusted.referenceText.trim() || digest(trusted.referenceText)!==trusted.expectedReferenceSHA256) fail('REFERENCE_INTEGRITY');
  // Keep the default incumbent for unqualified work; only reviewed classes may use Haiku.
  const model = trusted.haikuEligible===true && ROUTINE.has(trusted.taskClass) ? MODEL.haiku : MODEL.sonnet;
  if(model===MODEL.sonnet && trusted.sonnetAuthorized!==true) fail('ESCALATION_NOT_AUTHORIZED');
  if(typeof trusted.stableControls!=='string'||!trusted.stableControls.trim()||digest(trusted.stableControls)!==trusted.expectedControlsSHA256) fail('CONTROL_INTEGRITY');
  const stable = JSON.stringify({organization:trusted.organization,workspace:trusted.workspace,context:job.context,controls_sha256:trusted.expectedControlsSHA256,reference_sha256:trusted.expectedReferenceSHA256,controls:trusted.stableControls,references:trusted.referenceText});
  const dynamic = JSON.stringify({wave_id:job.wave_id,work_object_id:job.work_object_id,context:job.context,primary_service:job.primary_service,consumed_state_revision:job.consumed_state_revision,authority_state:job.authority_state,expected_return:job.expected_return,objective:job.objective,evidence_summary:job.evidence_summary??'Use only embedded evidence; declare gaps.'});
  const ttl=trusted.ttl??'5m'; if(!['5m','1h','off'].includes(ttl)) fail('INVALID_TTL');
  const max=integer(trusted.maxOutputTokens,'OUTPUT_BUDGET'); if(max<1||max>16000) fail('OUTPUT_LIMIT');
  const block={type:'text',text:stable};
  if(ttl!=='off') block.cache_control={type:'ephemeral',ttl};
  const request={model,max_tokens:max,system:[block],messages:[{role:'user',content:dynamic}]};
  return {request,model,ttl,scope:{organization:trusted.organization,workspace:trusted.workspace,context:job.context},referenceSHA256:trusted.expectedReferenceSHA256,controlsSHA256:trusted.expectedControlsSHA256,consumed_state_revision:job.consumed_state_revision};
}
// Count the EXACT final request (including framing) upstream; supply a conservative verified bound.
// Controller must atomically reserve this worst-case amount against a credit-only budget before send.
function reserveBound(prepared,inputUpperBound,availableNanoUSD) {
  const n=integer(inputUpperBound,'INPUT_BOUND'),available=integer(availableNanoUSD,'BUDGET');
  if(n<1) fail('INPUT_COUNT_REQUIRED');
  if(prepared.model===MODEL.haiku&&n>100000) fail('HAIKU_LOW_TIER_EXCEEDED');
  const p=price(prepared.model,n), rate=prepared.ttl==='1h'?p[2]:prepared.ttl==='5m'?p[1]:p[0];
  const bound=integer(n*Math.max(p[0],rate)+prepared.request.max_tokens*p[4],'RESERVATION');
  if(bound>available) fail('BUDGET_EXCEEDED'); return bound;
}
// Standard direct Messages API inference ONLY. No batch, server tools, speed or geography modifiers.
function telemetry(prepared,response,observations) {
  if(response?.model!==prepared.model) fail('RESPONSE_MODEL_MISMATCH');
  const u=response.usage;if(!u)fail('USAGE_MISSING');
  const input=integer(u.input_tokens,'INPUT'),output=integer(u.output_tokens,'OUTPUT');
  const read=integer(u.cache_read_input_tokens??0,'CACHE_READ'),write=integer(u.cache_creation_input_tokens??0,'CACHE_WRITE');
  const total=integer(input+read+write,'TOTAL_INPUT');
  const p=price(prepared.model,total);
  const m=u.cache_creation;
  const w5=m?integer(m.ephemeral_5m_input_tokens??0,'WRITE_5M'):prepared.ttl==='5m'?write:0;
  const w60=m?integer(m.ephemeral_1h_input_tokens??0,'WRITE_1H'):prepared.ttl==='1h'?write:0;
  if(w5+w60!==write)fail('CACHE_WRITE_BREAKDOWN_MISMATCH');
  if(output>prepared.request.max_tokens)fail('OUTPUT_LIMIT_VARIANCE');
  const cost=integer(input*p[0]+w5*p[1]+w60*p[2]+read*p[3]+output*p[4],'COST');
  const baseline=integer(total*p[0]+output*p[4],'BASELINE');
  const elapsed=integer(observations.elapsedMs,'ELAPSED'),interventions=integer(observations.humanInterventions,'INTERVENTIONS');
  const ttft=observations.ttftMs==null?null:integer(observations.ttftMs,'TTFT');if(ttft!==null&&ttft>elapsed)fail('TTFT_VARIANCE');
  return {model:prepared.model,requestId:response.id??null,referenceSHA256:prepared.referenceSHA256,controlsSHA256:prepared.controlsSHA256,consumed_state_revision:prepared.consumed_state_revision,cacheTTL:prepared.ttl,usage:{input,read,write,w5,w60,output,total},estimatedCostUSD:cost/1e9,uncachedEquivalentUSD:baseline/1e9,cacheSavingsUSD:(baseline-cost)/1e9,elapsedMs:elapsed,ttftMs:ttft,humanInterventions:interventions,stopReason:response.stop_reason??null,acceptance:'PENDING_INDEPENDENT_ACCEPTANCE',billingReconciliation:'PENDING',priceBasis:'Standard direct API, 2026-12-02'};
}
module.exports={MODEL,digest,prepare,reserveBound,telemetry};

// Input from the trusted controller/assurance receipt, never from a model's self-rating.
// All attempts (including retries, failures and escalations) must be represented.
function summariseHealth(attempts, acceptanceReceipts) {
  if(!Array.isArray(attempts)||!Array.isArray(acceptanceReceipts)||!attempts.length) fail('HEALTH_INPUT');
  const ids=new Set(), outcomes=new Set(); let total=0,unknownCost=0,failed=0,retries=0,missingIntervention=0,interventions=0,wall=0,missingElapsed=0,read=0,input=0,budgetViolations=0,missingUsage=0;
  for(const x of attempts){
    if(typeof x.attemptId!=='string'||!x.attemptId||ids.has(x.attemptId)||typeof x.outcomeId!=='string'||!x.outcomeId)fail('ATTEMPT_IDENTITY');ids.add(x.attemptId);outcomes.add(x.outcomeId);
    if(!['completed','failed','held','truncated'].includes(x.status))fail('ATTEMPT_STATUS');
    if(x.status!=='completed')failed++;
    if(x.retry===true)retries++;
    if(x.costNanoUSD==null)unknownCost++;else total=integer(total+integer(x.costNanoUSD,'ATTEMPT_COST'),'TOTAL_COST');
    if(x.reservedNanoUSD!=null&&x.costNanoUSD!=null&&x.costNanoUSD>integer(x.reservedNanoUSD,'RESERVED'))budgetViolations++;
    if(x.humanInterventions==null)missingIntervention++;else interventions+=integer(x.humanInterventions,'ATTEMPT_INTERVENTIONS');
    if(x.elapsedMs==null)missingElapsed++;else wall+=integer(x.elapsedMs,'ATTEMPT_ELAPSED');
    if(x.usage){read+=integer(x.usage.read,'ATTEMPT_CACHE_READ');input+=integer(x.usage.total,'ATTEMPT_TOTAL_INPUT');if(x.usage.read>x.usage.total)fail('CACHE_READ_VARIANCE');}else missingUsage++;
  }
  const accepted=new Set(),rejected=new Set(),receiptIds=new Set();
  for(const r of acceptanceReceipts){if(!outcomes.has(r.outcomeId)||typeof r.receiptId!=='string'||!r.receiptId||receiptIds.has(r.receiptId)||r.independent!==true||!['accepted','rejected'].includes(r.verdict))fail('ASSURANCE_RECEIPT');receiptIds.add(r.receiptId);if(accepted.has(r.outcomeId)||rejected.has(r.outcomeId))fail('DUPLICATE_OUTCOME_VERDICT');(r.verdict==='accepted'?accepted:rejected).add(r.outcomeId);}
  return {attempts:attempts.length,outcomes:outcomes.size,accepted:accepted.size,rejected:rejected.size,pending:outcomes.size-accepted.size-rejected.size,failedOrHeldAttempts:failed,retries,knownCostUSD:total/1e9,unknownCostAttempts:unknownCost,costPerAcceptedOutcomeUSD:unknownCost||!accepted.size?null:total/1e9/accepted.size,cacheReadShare:missingUsage||!input?null:read/input,observedInterventions:missingIntervention?null:interventions,observedAttemptElapsedMs:missingElapsed?null:wall,budgetViolations,completeMeasurement:!unknownCost&&!missingUsage&&!missingIntervention&&!missingElapsed,billingReconciliation:'PENDING'};
}
module.exports.summariseHealth=summariseHealth;
