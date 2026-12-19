// Code node "Classify INBOX Route State" (runOnceForAllItems). Read-only: no writes, no state change, no authority.
const parsed=$('Parse INBOX Packet And Return Path').all();
const statuses=$input.all();
const rows=parsed.map((it,i)=>{const s=statuses[i]?.json||{};const code=Number(s.statusCode!==undefined?s.statusCode:(s.error?.httpCode||0));return classifyPacket(it.json.packet,code);});
const count=(f)=>rows.filter(f).length;
const base=$('Verify Live Navigator Cycle').first().json;
return [{json:{...base,inbox_route_state:{checked_at:new Date().toISOString(),open_packets:rows.length,worker_actionable:count(r=>r.class==='WORKER_ACTIONABLE'),route_waiting:count(r=>r.class.startsWith('ROUTE_WAITING')),unaddressed:count(r=>r.class==='UNADDRESSED'),return_present_unconsumed:count(r=>r.return_state==='RETURN_PRESENT_UNCONSUMED'),rows,note:'read-only route visibility; consumption and acceptance are not performed here'}}}];
