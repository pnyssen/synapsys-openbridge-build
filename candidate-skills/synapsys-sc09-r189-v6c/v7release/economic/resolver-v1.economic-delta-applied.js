// Reused parser from the exact task270 reconstruction, with explicit Service input and source references.
const SOPEN='[STEP_DEMAND_V1]',SCLOSE='[/STEP_DEMAND_V1]';
function hasDupKeys(raw){
  const st=[];let i=0;const n=raw.length;
  while(i<n){const c=raw[i];
    if(c==='"'){let j=i+1;while(j<n&&raw[j]!=='"'){j+=raw[j]==='\\'?2:1;}
      let key;try{key=JSON.parse(raw.slice(i,j+1));}catch{key=raw.slice(i,j+1);}
      const top=st[st.length-1];
      if(top&&top.obj&&top.expectKey){if(top.keys.has(key))return true;top.keys.add(key);top.expectKey=false;}
      i=j+1;continue;}
    if(c==='{')st.push({obj:true,keys:new Set(),expectKey:true});
    else if(c==='[')st.push({obj:false});
    else if(c==='}'||c===']')st.pop();
    else if(c===','){const top=st[st.length-1];if(top&&top.obj)top.expectKey=true;}
    i++;}
  return false;
}
function parseStepDemand(text,serviceRequired){
  const s=String(text||'');
  const o=s.split(SOPEN).length-1,c=s.split(SCLOSE).length-1;
  if(o===0&&c===0)return {state:'MISSING',reason:'MARKER_MISSING'};
  if(o!==1||c!==1)return {state:'INVALID',reason:'MARKER_COUNT_INVALID'};
  const a=s.indexOf(SOPEN)+SOPEN.length,b=s.indexOf(SCLOSE,a);
  if(b<a)return {state:'INVALID',reason:'MARKER_ORDER_INVALID'};
  const raw=s.slice(a,b).trim();
  if(hasDupKeys(raw))return {state:'INVALID',reason:'DUPLICATE_JSON_KEY'};
  let obj;try{obj=JSON.parse(raw);}catch{return {state:'INVALID',reason:'JSON_INVALID'};}
  if(!obj||typeof obj!=='object'||Array.isArray(obj))return {state:'INVALID',reason:'OBJECT_REQUIRED'};
  if(!Number.isSafeInteger(obj.method_id)||obj.method_id<=0)return {state:'INVALID',reason:'METHOD_ID_REQUIRED'};
  if(!String(obj.authority_ref||'').trim()||!String(obj.evidence_ref||'').trim())return {state:'INVALID',reason:'AUTHORITY_AND_EVIDENCE_REQUIRED'};
  if(!obj.steps||typeof obj.steps!=='object'||Array.isArray(obj.steps))return {state:'INVALID',reason:'STEPS_OBJECT_REQUIRED'};
  const entries=Object.entries(obj.steps);
  if(!entries.length||entries.length>64)return {state:'INVALID',reason:'STEPS_COUNT_INVALID'};
  const steps=new Map();const union=new Set();
  for(const [id,def] of entries){
    if(!/^[A-Za-z0-9_.-]{1,64}$/.test(id))return {state:'INVALID',reason:'STEP_ID_INVALID'};
    if(!def||typeof def!=='object'||Array.isArray(def)||Object.keys(def).join()!=='codes'||!Array.isArray(def.codes))return {state:'INVALID',reason:'STEP_SHAPE_INVALID:'+id};
    const codes=def.codes.map(x=>typeof x==='string'?x.trim():'');
    if(!codes.length||codes.some(x=>!x)||new Set(codes).size!==codes.length)return {state:'INVALID',reason:'STEP_CODES_UNIQUE_NONEMPTY_REQUIRED:'+id};
    const outside=codes.filter(x=>!serviceRequired.includes(x));
    if(outside.length)return {state:'INVALID',reason:'STEP_CODE_NOT_IN_SERVICE_REQUIREMENTS:'+id+':'+outside.join('|')};
    codes.forEach(x=>union.add(x));steps.set(id,codes);
  }
  const uncovered=serviceRequired.filter(x=>!union.has(x));
  if(uncovered.length)return {state:'INVALID',reason:'SERVICE_OBLIGATIONS_NOT_COVERED_BY_STEPS:'+uncovered.join('|')};
  return {state:'VERIFIED',reason:null,steps,method_id:obj.method_id,authority_ref:obj.authority_ref,evidence_ref:obj.evidence_ref};
}
// Pure part of the existing v1 resolver. Values under projection come from
// private, authenticated server reads. The public request is used only for assertions.
function resolveTrustedService({request, projection, serviceRead, registryRead, now, stepEnabled}) {
  const held = (status, faults, diagnostics = []) => ({
    status, next_state: 'HELD', hold_reason: faults.join(', '),
    selected_provider: null, fallback_providers: [], eligible_provider_count: 0,
    capability_diagnostics: diagnostics, dispatch_permitted: false
  });
  const label = x => typeof x === 'string' && x.trim() === x && x.length > 0;
  const id = x => Number.isSafeInteger(x) && x > 0;
  const digest = x => typeof x === 'string' && /^[0-9a-f]{64}$/.test(x);
  const relation = x => Array.isArray(x) && id(x[0]) ? x[0] : null;
  const codes = x => Array.isArray(x) && x.length > 0 && x.every(label) && new Set(x).size === x.length;
  const covers = (have, need) => need.every(code => have.includes(code));
  const sameCodes = (a,b) => codes(a) && codes(b) && a.length === b.length && covers(a,b);
  const list = x => {
    if (Array.isArray(x)) return x;
    if (typeof x !== 'string') return [];
    try { return JSON.parse(x); } catch { return x.split(',').map(s => s.trim()); }
  };
  const fields = ['taskId','taskKey','actor','contextId','context','workObjectId','workObject',
    'serviceId','activationId','methodId','patternId','stateRevision','statePath','stateHash','manifestHash',
    'controllerReturn','returnPath','releaseId','releaseHash','authorityRef','authorityHash',
    'enforcementClass','operationRequestSha256','demandSourceSha256'];
  const srv = serviceRead?.result;
  const routeRows = registryRead?.result;
  if (serviceRead?.error || !Array.isArray(srv) || srv.length !== 1)
    return held('SERVICE_DEFINITION_HOLD', ['SERVICE_READ_FAILED_OR_AMBIGUOUS']);
  if (registryRead?.error || !Array.isArray(routeRows) || routeRows.length >= 50)
    return held('SERVICE_EXECUTION_GAP', ['ROUTE_READ_FAILED_OR_POSSIBLY_TRUNCATED']);
  const service = srv[0];
  const serviceCodes = list(service?.x_ai_capability_requirements);
  if (!id(service?.id) || service.x_service_status !== 'active' || service.x_validation_status !== 'validated' ||
      !['x_execution_input_contract','x_execution_outcome_schema','x_return_acceptance_schema'].every(k => typeof service[k]==='string' && label(service[k].trim())) ||
      !codes(serviceCodes))
    return held('SERVICE_DEFINITION_HOLD', ['SERVICE_NOT_ACTIVE_VALIDATED_OR_COMPLETE']);
  if (!['structured','executable','active'].includes(service.x_processability_state))
    return held('SERVICE_NOT_EXECUTION_READY', ['SERVER_SERVICE_PROCESSABILITY_REQUIRED']);
  if (!request || typeof request !== 'object' || Array.isArray(request))
    return held('SERVICE_GOAL_TO_VALUE_ACTIVATION_HOLD', ['REQUEST_SCHEMA_INVALID']);
  if (Object.hasOwn(request,'available_providers'))
    return held('CALLER_PROVIDER_OVERRIDE_REJECTED', ['CALLER_ROUTE_SELECTION_REJECTED']);
  if (Object.hasOwn(request,'required_capability_codes'))
    return held('STEP_DEMAND_REJECTED', ['CALLER_DEMAND_REJECTED']);
  const {ingress, binding, current, workObject, activations, method, pattern, plan, manifest, routeProofs} = projection || {};
  if (!label(ingress?.actor) || !id(ingress.contextId) || !label(ingress?.authProfileId) ||
      !digest(ingress.authEvidenceSha256))
    return held('SERVICE_CONTEXT_GATE_HOLD', ['AUTHENTICATED_INGRESS_UNAVAILABLE']);
  const numeric = ['taskId','contextId','workObjectId','serviceId','activationId','methodId','patternId','stateRevision'];
  const hashes = ['stateHash','manifestHash','releaseHash','authorityHash','operationRequestSha256','demandSourceSha256'];
  if (!binding || !current || fields.some(k =>
      !(numeric.includes(k) ? id(binding[k]) : hashes.includes(k) ? digest(binding[k]) : label(binding[k])) ||
      binding[k] !== current[k]) ||
      binding.actor !== ingress.actor || binding.contextId !== ingress.contextId ||
      binding.serviceId !== service.id || !['E0','E1','E2'].includes(binding.enforcementClass) ||
      binding.returnPath === binding.controllerReturn || !id(now) ||
      !id(current.validUntil) || now >= current.validUntil)
    return held('SERVICE_CONTEXT_GATE_HOLD', ['CURRENT_ASSIGNMENT_UNAVAILABLE_OR_MISMATCHED']);
  const scopeRoot = '05_AI_RETURNS_HASHED/' + binding.workObject + '/';
  const basename = binding.returnPath.slice((scopeRoot + 'RETURNS/').length);
  if (!/^WO-[A-Z0-9-]+$/.test(binding.workObject) || !/^CTX-[A-Z0-9-]+$/.test(binding.context) ||
      binding.statePath !== scopeRoot + 'STATE_CONTROL/STATE_v' + binding.stateRevision + '.json' ||
      !binding.returnPath.startsWith(scopeRoot + 'RETURNS/') || !/^RETURN_[A-Za-z0-9_]+\.md$/.test(basename) ||
      basename.replace(/\.md$/,'') === binding.controllerReturn.replace(/\.md$/,''))
    return held('SERVICE_CONTEXT_GATE_HOLD', ['STATE_OR_RETURN_PATH_MISMATCH']);
  if (workObject?.id!==binding.workObjectId || workObject.x_work_object_code!==binding.workObject ||
      workObject.x_status!=='active' || relation(workObject.x_context_id)!==binding.contextId ||
      relation(workObject.x_service_catalogue_id)!==binding.serviceId ||
      workObject.x_current_state_revision!==binding.stateRevision ||
      workObject.x_expected_return_ref!==binding.controllerReturn ||
      (relation(workObject.x_method_id)!==null && relation(workObject.x_method_id)!==binding.methodId) ||
      (relation(workObject.x_primary_pattern_id)!==null && relation(workObject.x_primary_pattern_id)!==binding.patternId))
    return held('SERVICE_CONTEXT_GATE_HOLD',['CURRENT_WORK_OBJECT_IDENTITY_MISMATCH']);
  const activeRows = Array.isArray(activations) ? activations.filter(a =>
    a.x_activation_status === 'active' && a.x_active === true &&
    relation(a.x_context_id) === binding.contextId && relation(a.x_service_catalogue_id) === binding.serviceId) : [];
  const activation = activeRows[0];
  if (activeRows.length !== 1 || activation.id !== binding.activationId ||
      relation(activation.x_method_id) !== binding.methodId ||
      activation.x_authority_reference !== binding.authorityRef ||
      (relation(service.x_method_id) !== null && relation(service.x_method_id) !== binding.methodId) ||
      (relation(service.x_context_id) !== null && relation(service.x_context_id) !== binding.contextId) ||
      method?.id !== binding.methodId || method?.x_active_flag !== true || method?.x_canonical_status !== 'active' ||
      (relation(method.x_context_id) !== null && relation(method.x_context_id) !== binding.contextId) ||
      !Array.isArray(service.x_pattern_ids) || !service.x_pattern_ids.includes(binding.patternId) ||
      pattern?.id !== binding.patternId || pattern.adoptedMethodId !== binding.methodId ||
      pattern.adoptedServiceId !== binding.serviceId || pattern.adoptedContextId !== binding.contextId ||
      !digest(pattern.adoptionSha256))
    return held('SERVICE_CONTEXT_GATE_HOLD', ['UNBOUND_AMBIGUOUS_OR_MISMATCHED_ACTIVATION_METHOD_PATTERN']);
  const adoptedDemand = parseStepDemand(service.x_execution_profile_requirements,serviceCodes);
  if (adoptedDemand.state !== 'VERIFIED' || adoptedDemand.method_id !== binding.methodId ||
      !label(adoptedDemand.authority_ref) || adoptedDemand.authority_ref !== plan?.authorityRef ||
      !label(adoptedDemand.evidence_ref) || adoptedDemand.evidence_ref !== plan?.evidenceRef)
    return held('STEP_DEMAND_REJECTED', ['LIVE_SERVICE_DEMAND_ABSENT_OR_MISMATCHED']);
  if (!plan || plan.sourceSha256 !== binding.demandSourceSha256 || plan.adoptionSha256 !== pattern.adoptionSha256 ||
      !Array.isArray(plan.steps) || plan.steps.length === 0 ||
      plan.steps.some(s => !label(s?.id) || !label(s.operation) || !label(s.target) || !label(s.scope) ||
        !codes(s.codes) || !covers(serviceCodes,s.codes)) ||
      new Set(plan.steps.map(s=>s.id)).size !== plan.steps.length ||
      adoptedDemand.steps.size !== plan.steps.length ||
      plan.steps.some(s=>!sameCodes(s.codes,adoptedDemand.steps.get(s.id))) ||
      !sameCodes([...new Set(plan.steps.flatMap(s=>s.codes))], serviceCodes) ||
      !Array.isArray(plan.completed))
    return held('STEP_DEMAND_REJECTED', ['ADOPTED_OBLIGATION_TRACE_INCOMPLETE']);
  const stepIndex = plan.steps.findIndex(s => s.id === current.stepId);
  if (stepIndex < 0 || plan.completed.length !== stepIndex ||
      plan.completed.some((p,i) => p?.stepId !== plan.steps[i].id ||
        !digest(p.returnSha256) || !digest(p.acceptanceSha256)) ||
      new Set(plan.completed.map(p=>p.returnSha256)).size!==plan.completed.length ||
      new Set(plan.completed.map(p=>p.acceptanceSha256)).size!==plan.completed.length)
    return held('STEP_DEMAND_REJECTED', ['CURRENT_STEP_OR_COMPLETION_CHAIN_INVALID']);
  const step = plan.steps[stepIndex];
  if (binding.stepId !== step.id || binding.operation !== step.operation ||
      binding.target !== step.target || binding.scope !== step.scope ||
      ['operation','target','scope'].some(k => current[k] !== step[k]))
    return held('STEP_DEMAND_REJECTED', ['CURRENT_OPERATION_MISMATCH']);
  // Exact existing manifest step_binding schema. The caller cannot supply this manifest.
  const expectedManifestStep = {
    task_id:binding.taskId, work_object_id:binding.workObject, state_revision:binding.stateRevision,
    state_sha256:binding.stateHash, context_id:binding.contextId, service_id:binding.serviceId,
    method_id:binding.methodId, step_id:step.id, demand_sha256:binding.demandSourceSha256
  };
  const manifestStep = manifest?.step_binding;
  if (manifest?.sha256 !== binding.manifestHash || !manifestStep ||
      Object.keys(manifestStep).length !== Object.keys(expectedManifestStep).length ||
      Object.entries(expectedManifestStep).some(([k,v])=>manifestStep[k]!==v))
    return held('STEP_DEMAND_REJECTED',['PINNED_MANIFEST_STEP_MISMATCH']);
  if (stepEnabled === true && binding.enforcementClass !== 'E1')
    return held('STEP_DEMAND_REJECTED',['STEP_NARROWING_REQUIRES_E1']);
  const assertions = {
    task_id: binding.taskId, actor: binding.actor, context_id: binding.contextId, work_object_id: binding.workObjectId,
    service_code: service.x_service_code, expected_method_id: binding.methodId, pattern_id: binding.patternId,
    state_revision: binding.stateRevision, state_sha256: binding.stateHash, expected_return: binding.returnPath,
    step_id: step.id, operation: step.operation, target: step.target, scope: step.scope,
    enforcement_class: binding.enforcementClass, release_id: binding.releaseId,
    authority_reference: binding.authorityRef, input_sha256: binding.operationRequestSha256
  };
  const conflict = Object.keys(assertions).filter(k=>Object.hasOwn(request,k) && request[k] !== assertions[k]);
  if (conflict.length) return held('SERVICE_CONTEXT_GATE_HOLD', conflict.map(k=>'CALLER_ASSERTION_MISMATCH:'+k));
  const demand = stepEnabled === true ? step.codes : serviceCodes;
  const trace = {
    source_sha256: plan.sourceSha256, adoption_sha256: plan.adoptionSha256,
    service_codes: serviceCodes, current_step: step.id, current_codes: step.codes,
    completed: plan.completed.map((p,i)=>({stepId:p.stepId,returnSha256:p.returnSha256,acceptanceSha256:p.acceptanceSha256,codes:plan.steps[i].codes})),
    remaining: plan.steps.slice(stepIndex).map(s=>({step_id:s.id,operation:s.operation,target:s.target,scope:s.scope,codes:s.codes}))
  };
  if (!Array.isArray(routeProofs))
    return {...held('SERVICE_EXECUTION_GAP', ['TRUSTED_ROUTE_PROOFS_UNAVAILABLE']), obligation_trace: trace};
  const selected = [];
  const diagnostics = [];
  const opens = '[CAPABILITY_CONTRACT_V1]';
  const closes = '[/CAPABILITY_CONTRACT_V1]';
  const parseContract = summary => {
    if (typeof summary !== 'string' || summary.split(opens).length !== 2 || summary.split(closes).length !== 2) return null;
    const start = summary.indexOf(opens)+opens.length;
    const end = summary.indexOf(closes,start);
    if (end < start) return null;
    const raw = summary.slice(start,end);
    if (hasDupKeys(raw)) return null;
    try { return JSON.parse(raw); } catch { return null; }
  };
  const references = serverProof => ({
    route_registry_id: serverProof.routeId, route_external_id: serverProof.externalId,
    route_version: serverProof.routeVersion, route_attestation_sha256: serverProof.attestationSha256,
    route_evidence_sha256: serverProof.evidenceSha256, route_profile_id: serverProof.routeProfileId,
    route_expires_at: serverProof.expiresAt, execution_actor: serverProof.executor,
    equivalence_sha256: serverProof.equivalenceSha256
  });
  for (const route of routeRows.filter(r=>relation(r?.x_service_catalogue_id)===service.id)) {
    const matches = routeProofs.filter(p=>p?.routeId===route.id);
    const proof = matches[0];
    const contract = parseContract(route.x_capability_summary);
    const verifiedValue = route.x_definition_verification_state;
    const health = route.x_health_state;
    const evidenceDate = route.x_last_verified_at;
    const lastVerified = typeof evidenceDate === 'string' && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(evidenceDate) ?
      Date.parse(evidenceDate.replace(' ','T')+'Z') : NaN;
    const reason =
      !id(route.id) || !label(route.x_route_external_id) || routeRows.filter(r=>r?.id===route.id || r?.x_route_external_id===route.x_route_external_id).length !== 1 ? 'AMBIGUOUS_ROUTE_IDENTITY' :
      route.x_active !== true || route.x_route_state !== 'active' || !['available','healthy','operational'].includes(health) ? 'ROUTE_UNAVAILABLE' :
      !['verified','verified_definition','readback_pass'].includes(verifiedValue) ? 'DEFINITION_STATUS_UNVERIFIED' :
      relation(route.x_context_id)!==binding.contextId || route.x_operation_class!==step.operation ||
        route.x_target_system!==step.target || !label(route.x_authority_class) || !label(route.x_stop_hold_boundary) ? 'REGISTRY_SCOPE_MISMATCH' :
      !codes(contract?.codes) || !covers(contract.codes,demand) ? 'CAPABILITY_COVERAGE_MISSING' :
      matches.length!==1 || proof.externalId!==route.x_route_external_id || proof.actor!==binding.actor ||
        proof.contextId!==binding.contextId || proof.serviceId!==service.id || proof.operation!==step.operation ||
        proof.target!==step.target || proof.scope!==step.scope || proof.authorityClass!==route.x_authority_class ||
        proof.releaseHash!==binding.releaseHash || proof.authorityHash!==binding.authorityHash ||
        proof.inputSha256!==binding.operationRequestSha256 || proof.attestationState!=='VERIFIED' ||
        proof.availabilityState!=='AVAILABLE' ||
        !label(proof.executor) || !label(proof.routeVersion) || proof.routeVersion!==route.x_observed_version || !label(proof.routeProfileId) ||
        !digest(proof.attestationSha256) || !digest(proof.evidenceSha256) || !digest(proof.equivalenceSha256) ||
        !label(route.x_evidence_reference) || proof.registryEvidenceRef!==route.x_evidence_reference ||
        !label(contract.authority_ref) || proof.capabilityAuthorityRef!==contract.authority_ref ||
        !label(contract.evidence_ref) || proof.capabilityEvidenceRef!==contract.evidence_ref ? 'ROUTE_PROOF_INVALID_OR_MISSING' :
      !id(proof.expiresAt) || !id(proof.maxAgeMs) || now >= proof.expiresAt ||
        !Number.isFinite(lastVerified) || lastVerified > now || now-lastVerified > proof.maxAgeMs ||
        new Date(lastVerified).toISOString().slice(0,19).replace('T',' ') !== evidenceDate ? 'ATTESTATION_STALE_OR_INVALID' : null;
    diagnostics.push({route_registry_id: route.id, reason, missing_required_capability_codes:
      demand.filter(c=>!Array.isArray(contract?.codes) || !contract.codes.includes(c))});
    if (!reason) selected.push(references(proof));
  }
  if (!selected.length) return {...held('SERVICE_EXECUTION_GAP',['NO_EXACT_ATTESTED_ROUTE'],diagnostics),obligation_trace:trace};
  selected.sort((a,b)=>a.route_registry_id-b.route_registry_id);
  // Compare only equivalent, already eligible routes. Metrics come exclusively from
  // the private route-proof source; no public request or registry prose can supply them.
  const cohort = selected.filter(r=>r.equivalence_sha256===selected[0].equivalence_sha256);
  const measure = r => {
    const p = routeProofs.find(p=>p.routeId===r.route_registry_id), m=p?.economics;
    if (!m || m.state!=='VERIFIED' || m.routeVersion!==r.route_version ||
        m.equivalenceSha256!==r.equivalence_sha256 || !digest(m.evidenceSha256) ||
        !digest(m.cohortSha256) || m.qualityAccepted!==true ||
        !id(m.measuredAt) || !id(m.expiresAt) || m.measuredAt>now || now>=m.expiresAt ||
        m.expiresAt>p.expiresAt || now-m.measuredAt>p.maxAgeMs ||
        !Number.isSafeInteger(m.totalCostMicrousd) || m.totalCostMicrousd<0 ||
        !id(m.accepted) || !id(m.attempts) || m.accepted>m.attempts ||
        !Number.isSafeInteger(m.p95LatencyMs) || m.p95LatencyMs<0) return null;
    return m;
  };
  const metrics = cohort.map(measure);
  const comparable = cohort.length>1 && metrics.every(Boolean) &&
      metrics.every(m=>m.cohortSha256===metrics[0].cohortSha256);
  const economic_ordering = comparable ? 'MEASURED_EQUIVALENT_ROUTES' :
      (cohort.length===1 ? 'SINGLE_EQUIVALENT_ELIGIBLE_ROUTE' : 'NOT_COMPARABLE');
  if (comparable) {
    const byId = new Map(cohort.map((r,i)=>[r.route_registry_id,metrics[i]]));
    cohort.sort((a,b)=>{
      const x=byId.get(a.route_registry_id), y=byId.get(b.route_registry_id);
      const c=BigInt(x.totalCostMicrousd)*BigInt(y.accepted)-BigInt(y.totalCostMicrousd)*BigInt(x.accepted);
      return c<0n?-1:c>0n?1:x.p95LatencyMs-y.p95LatencyMs||a.route_registry_id-b.route_registry_id;
    });
  }
  const primary = cohort[0];
  const fallback = cohort.slice(1);
  return {
    status:'EXECUTION_PROFILE_RESOLVED', next_state:'READY_FOR_COMMON_GATE', hold_reason:null,
    enforcement:{enforcement_class:binding.enforcementClass},
    service:{id:service.id,code:service.x_service_code},
    service_binding:{...Object.fromEntries(fields.map(k=>[k,binding[k]])),
      stepId:step.id, operation:step.operation, target:step.target, scope:step.scope,
      ingressProfileId:ingress.authProfileId, ingressEvidenceSha256:ingress.authEvidenceSha256,
      validUntil:current.validUntil},
    demand_scope:stepEnabled===true?'STEP':'SERVICE', demand_codes:demand, obligation_trace:trace,
    selected_provider:primary, fallback_providers:fallback, eligible_provider_count:1+fallback.length,
    economic_ordering, capability_diagnostics:diagnostics, dispatch_permitted:false
  };
}
const trigger = $('Service Resolve Webhook').first().json || {};
const request = trigger.body || {};
const serviceRead = $('Read Service Contract').first().json || {};
const registryRead = $input.first().json || {};
let projection;
let stepEnabled = false;
try {
  // This private node must authenticate and resolve actual installed control sources.
  // It is absent in the active workflow. Never fall back to the webhook body.
  projection = $('Read Adopted Operation and Route Attestations').first().json;
  stepEnabled = $env.SS_STEP_DEMAND_ENABLED === '1';
} catch {
  // With the node or environment unavailable, the default remains disabled.
}
return [{json:resolveTrustedService({request,serviceRead,registryRead,projection,stepEnabled,now:Date.now()})}];
