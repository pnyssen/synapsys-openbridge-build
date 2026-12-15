'use strict';
const assert = require('node:assert/strict');
const {test} = require('node:test');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const here = path.resolve(__dirname,'..');
const read = p=>readFileSync(path.join(here,p),'utf8');
const v1 = new Function('$','$input','$env',read('candidate/resolver-v1.js'));
const v2 = new Function('$','$input',read('candidate/resolver-v2.js'));
const baseV2 = new Function('$','$input',read('inputs/resolver-v2.js'));
const priorV2 = new Function('$','$input',JSON.parse(read('inputs/v2-delta.json')).after);
const hash = c=>c.repeat(64);
const step = {id:'current',operation:'vps_virtual-machines_list',target:'Hostinger account / scope inventory',scope:'read_only',codes:['inspect']};
const prefix = '05_AI_RETURNS_HASHED/WO-FIXTURE/';
const binding = {taskId:270,taskKey:'TASK-270',actor:'account:fixture',contextId:1,context:'CTX-SS',workObjectId:111,workObject:'WO-FIXTURE',
  serviceId:55,activationId:115,methodId:11,patternId:114,stateRevision:149,statePath:prefix+'STATE_CONTROL/STATE_v149.json',
  stateHash:hash('1'),manifestHash:hash('2'),controllerReturn:'RETURN_PARENT',returnPath:prefix+'RETURNS/RETURN_CHILD.md',
  releaseId:'EXACT_RELEASE',releaseHash:hash('3'),authorityRef:'exact activation authority',authorityHash:hash('4'),
  enforcementClass:'E1',operationRequestSha256:hash('5'),demandSourceSha256:hash('6'),stepId:step.id,
  operation:step.operation,target:step.target,scope:step.scope};
const manifestStep = {task_id:270,work_object_id:'WO-FIXTURE',state_revision:149,state_sha256:hash('1'),
  context_id:1,service_id:55,method_id:11,step_id:'current',demand_sha256:hash('6')};
const service = {id:55,x_service_code:'SC-09',x_service_status:'active',x_validation_status:'validated',x_processability_state:'structured',
  x_execution_input_contract:'Input',x_execution_outcome_schema:'Outcome',x_return_acceptance_schema:'Acceptance',
  x_ai_capability_requirements:'["read","inspect","return"]',x_method_id:[11,'RULE'],x_pattern_ids:[114],
  x_execution_profile_requirements:'[STEP_DEMAND_V1]'+JSON.stringify({method_id:11,authority_ref:'OWNER',evidence_ref:'PLAN',steps:{
    prior:{codes:['read']},current:{codes:['inspect']},remaining:{codes:['return']}}})+'[/STEP_DEMAND_V1]'};
const act = {id:115,x_active:true,x_activation_status:'active',x_context_id:[1,'CTX-SS'],
  x_service_catalogue_id:[55,'SC-09'],x_method_id:[11,'RULE'],x_authority_reference:binding.authorityRef};
const projection = {ingress:{actor:binding.actor,contextId:1,authProfileId:'server-profile',authEvidenceSha256:hash('7')},
  binding,current:{...binding,validUntil:Date.now()+86400000},workObject:{id:111,x_work_object_code:'WO-FIXTURE',
    x_status:'active',x_context_id:[1,'CTX-SS'],x_service_catalogue_id:[55,'SC-09'],x_current_state_revision:149,
    x_expected_return_ref:'RETURN_PARENT'},method:{id:11,x_active_flag:true,x_canonical_status:'active'},
  pattern:{id:114,adoptedServiceId:55,adoptedMethodId:11,adoptedContextId:1,adoptionSha256:hash('8')},activations:[act],
  plan:{sourceSha256:hash('6'),adoptionSha256:hash('8'),authorityRef:'OWNER',evidenceRef:'PLAN',
    steps:[{...step,id:'prior',codes:['read']},step,{...step,id:'remaining',codes:['return']}],
    completed:[{stepId:'prior',returnSha256:hash('9'),acceptanceSha256:hash('a')}]},
  manifest:{sha256:hash('2'),step_binding:manifestStep}};
const request = {context_id:1,expected_method_id:11,work_object_id:111,service_code:'SC-09',step_id:'current',authority_reference:binding.authorityRef};
const contract = (codes=['inspect'])=>'[CAPABILITY_CONTRACT_V1]'+JSON.stringify({codes,authority_ref:'RA',evidence_ref:'RE'})+'[/CAPABILITY_CONTRACT_V1]';
const route = (id=63)=>({id,x_route_external_id:'route-'+id,x_active:true,x_route_state:'active',
  x_service_catalogue_id:[55,'SC-09'],x_context_id:[1,'CTX-SS'],x_target_system:step.target,x_operation_class:step.operation,
  x_authority_class:'scoped_read',x_stop_hold_boundary:'exact operation only',x_health_state:'available',x_definition_verification_state:'verified_definition',
  x_last_verified_at:new Date(Date.now()-3600000).toISOString().slice(0,19).replace('T',' '),x_observed_version:'deployed-version',
  x_evidence_reference:'registry evidence',x_capability_summary:contract()});
const proof = (id=63)=>({routeId:id,externalId:'route-'+id,actor:binding.actor,executor:'executor:'+id,contextId:1,serviceId:55,
  operation:step.operation,target:step.target,scope:step.scope,authorityClass:'scoped_read',releaseHash:binding.releaseHash,
  authorityHash:binding.authorityHash,inputSha256:binding.operationRequestSha256,attestationState:'VERIFIED',availabilityState:'AVAILABLE',
  routeVersion:'deployed-version',routeProfileId:'scoped profile',attestationSha256:hash('b'),evidenceSha256:hash('c'),
  equivalenceSha256:hash('d'),registryEvidenceRef:'registry evidence',capabilityAuthorityRef:'RA',capabilityEvidenceRef:'RE',
  expiresAt:Date.now()+86400000,maxAgeMs:86400000});
const bind = (data)=>node=>({first:()=>{if (!Object.hasOwn(data,node)) throw Error('Absent node'); return {json:data[node]}}});
const input = value=>({first:()=>({json:value})});
const fixture = ()=>({projected:structuredClone({...projection,routeProofs:[proof()]}),request:structuredClone(request),services:[structuredClone(service)],
  routes:[route()],activationRead:{result:[structuredClone(act)]},flag:'1'});
const v1Run = f=>v1(bind({'Service Resolve Webhook':{body:f.request},'Read Adopted Operation and Route Attestations':f.projected,
  'Read Service Contract':{result:f.services}}),input({result:f.routes}),{SS_STEP_DEMAND_ENABLED:f.flag})[0].json;
const gate = (op,f,p)=>op(bind({'Service Resolve Webhook':{body:f.request},'Call Resolver v1':p}),input(f.activationRead))[0].json;
const assertHeld = p=>{
  assert.equal(p.next_state,'HELD');
  assert.equal(p.selected_provider,null); assert.deepEqual(p.fallback_providers,[]);
  assert.equal(p.eligible_provider_count,0); assert.equal(p.dispatch_permitted,false);
};

const run = f=>gate(v2,f,v1Run(f));
const results=[]; const ck = (name, ok)=>results.push({name,pass:!!ok});
function suite(){
const original=fixture(); ck('baseline eligible, no dispatch',run(original).selected_provider?.route_registry_id===63&&run(original).dispatch_permitted===false);
for (const [name,fn] of [['foreign Context',f=>f.routes[0].x_context_id=[2,'CTX-OTHER']],['wrong operation',f=>f.routes[0].x_operation_class='production_write'],['unknown health',f=>f.routes[0].x_health_state='unknown']]) {const f=fixture();fn(f);const q=run(f);ck(name+' refused',q.next_state==='HELD'&&q.selected_provider===null);}
function pair(){const f=fixture();f.routes.push(route(64));f.projected.routeProofs.push(proof(64));for (const [i,p] of f.projected.routeProofs.entries()) p.economics={state:'VERIFIED',routeVersion:p.routeVersion,equivalenceSha256:p.equivalenceSha256,evidenceSha256:hash('e'),cohortSha256:hash('a'),qualityAccepted:true,measuredAt:Date.now()-1000,expiresAt:Date.now()+10000,totalCostMicrousd:i===0?1000000:100000,accepted:10,attempts:10,p95LatencyMs:100};return f}
let f=pair(),q=run(f);ck('best cost per accepted outcome selected',q.selected_provider?.route_registry_id===64&&q.economic_ordering==='MEASURED_EQUIVALENT_ROUTES'&&q.dispatch_permitted===false);
f=pair();f.projected.routeProofs[1].economics.accepted=1;f.projected.routeProofs[1].economics.totalCostMicrousd=200000;ck('lower raw cost but worse accepted-unit cost loses',run(f).selected_provider?.route_registry_id===63);
f=pair();f.projected.routeProofs[1].economics.totalCostMicrousd=1000000;f.projected.routeProofs[1].economics.p95LatencyMs=10;ck('latency tie-break',run(f).selected_provider?.route_registry_id===64);
for(const [name,fn] of [['missing',m=>null],['expired',m=>({...m,expiresAt:Date.now()-1})],['foreign cohort',m=>({...m,cohortSha256:hash('b')})],['wrong version',m=>({...m,routeVersion:'foreign'})],['quality unaccepted',m=>({...m,qualityAccepted:false})],['zero accepted',m=>({...m,accepted:0})],['negative cost',m=>({...m,totalCostMicrousd:-1})],['invalid counts',m=>({...m,accepted:11})]]){f=pair();f.projected.routeProofs[1].economics=fn(f.projected.routeProofs[1].economics);q=run(f);ck(name+' no false economic ranking',q.selected_provider?.route_registry_id===63&&q.economic_ordering==='NOT_COMPARABLE');}
f=pair();f.routes[1].x_context_id=[2,'CTX-OTHER'];ck('cheap but foreign route excluded',run(f).selected_provider?.route_registry_id===63);
f=pair();f.projected.routeProofs[1].equivalenceSha256=hash('f');f.projected.routeProofs[1].economics.equivalenceSha256=hash('f');ck('non-equivalent route excluded from substitution',run(f).selected_provider?.route_registry_id===63&&run(f).fallback_providers.length===0);
f=pair();delete f.projected.routeProofs[1].economics;f.request.economics={totalCostMicrousd:0};ck('caller metrics ignored',run(f).selected_provider?.route_registry_id===63&&run(f).economic_ordering==='NOT_COMPARABLE');
f=pair();f.projected.routeProofs[0].economics.totalCostMicrousd=0;ck('zero cost valid',run(f).selected_provider?.route_registry_id===63);
}

function suite2(){
function pair(){const f=fixture();f.routes.push(route(64));f.projected.routeProofs.push(proof(64));for (const [i,p] of f.projected.routeProofs.entries()) p.economics={state:'VERIFIED',routeVersion:p.routeVersion,equivalenceSha256:p.equivalenceSha256,evidenceSha256:hash('e'),cohortSha256:hash('a'),qualityAccepted:true,measuredAt:Date.now()-1000,expiresAt:Date.now()+10000,totalCostMicrousd:i===0?1000000:100000,accepted:10,attempts:10,p95LatencyMs:100};return f}
for(const [name,fn] of [
 ['state not VERIFIED',m=>({...m,state:'PENDING'})],
 ['economics equivalence differs from route',m=>({...m,equivalenceSha256:hash('9')})],
 ['evidence digest malformed',m=>({...m,evidenceSha256:'zz'})],
 ['economics outlives route proof',m=>({...m,expiresAt:Date.now()+86400000*2})],
 ['measurement older than max age',m=>({...m,measuredAt:Date.now()-90000000})],
 ['negative latency',m=>({...m,p95LatencyMs:-1})],
 ['fractional latency',m=>({...m,p95LatencyMs:1.5})],
 ['unsafe integer cost',m=>({...m,totalCostMicrousd:2**60})],
 ['future measurement',m=>({...m,measuredAt:Date.now()+5000})]]){
 const f=pair();f.projected.routeProofs[1].economics=fn(f.projected.routeProofs[1].economics);const q=run(f);ck('EXTRA '+name+' no false economic ranking',q.selected_provider?.route_registry_id===63&&q.economic_ordering==='NOT_COMPARABLE');}
{const f=fixture();f.projected.routeProofs[0].economics={state:'VERIFIED',routeVersion:'deployed-version',equivalenceSha256:hash('d'),evidenceSha256:hash('e'),cohortSha256:hash('a'),qualityAccepted:true,measuredAt:Date.now()-1000,expiresAt:Date.now()+10000,totalCostMicrousd:5,accepted:1,attempts:1,p95LatencyMs:1};
 const q=run(f);ck('EXTRA single eligible route reports SINGLE_EQUIVALENT_ELIGIBLE_ROUTE',q.selected_provider?.route_registry_id===63&&q.economic_ordering==='SINGLE_EQUIVALENT_ELIGIBLE_ROUTE'&&q.fallback_providers.length===0);}
{const f=pair();f.projected.routeProofs[0].economics.accepted=10000;f.projected.routeProofs[0].economics.attempts=10000;f.projected.routeProofs[0].economics.totalCostMicrousd=1100000;f.projected.routeProofs[1].economics.accepted=1;f.projected.routeProofs[1].economics.attempts=1;f.projected.routeProofs[1].economics.totalCostMicrousd=10;
 const q=run(f);console.log('OBSERVATION no minimum sample size: 1-sample route beats 10000-sample route = '+(q.selected_provider?.route_registry_id===64));}
}
test('task270 economic ranking delta',()=>{suite();suite2();for(const r of results) console.log((r.pass?'PASS ':'FAIL ')+r.name);assert.equal(results.filter(r=>!r.pass).length,0);console.log('RESULTS '+results.filter(r=>r.pass).length+'/'+results.length);});
