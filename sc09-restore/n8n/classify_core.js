// Pure core of the read-only INBOX route-state branch. Mirrors gate_route_classifier.py (parity-tested).
const OWNER_LANES = ['d002','d004','d007','d009','hub','evolve','claude_code'];
const WORKER_LANES = ['worker','mesh_queue_worker','claude_worker'];
function laneOf(goal){const m=/^\s*EXECUTOR:\s*([A-Za-z0-9_]+)/.exec(String(goal||''));return m?m[1].toLowerCase():null;}
function targetHint(p){const t=String(p.target_lane||'').toLowerCase();for(const k of ['d002','d007','d009']){if(new RegExp('\\b'+k+'\\b').test(t))return k;}return t.includes('owner')?'context_owner':null;}
function classifyPacket(p,returnStatus){
  const lane=laneOf(p.goal),hint=targetHint(p);let cls;
  if(WORKER_LANES.includes(lane))cls='WORKER_ACTIONABLE';
  else if(OWNER_LANES.includes(lane))cls='ROUTE_WAITING';
  else if(lane===null&&hint)cls='ROUTE_WAITING_UNMARKED';
  else if(lane===null)cls='UNADDRESSED';
  else cls='ROUTE_WAITING';
  // returnStatus: HTTP status of an exact-path read of expected_return (never a RETURNS listing). 200 = present (consumption is the Worker's), 404 = pending.
  const ret=returnStatus===200?'RETURN_PRESENT_UNCONSUMED':(returnStatus===404?'RETURN_PENDING':'RETURN_UNVERIFIED');
  return {id:p.id||null,executor:lane,target_hint:hint,class:cls,return_state:ret,expected_return:p.expected_return||null};
}
