'use strict';
// Maps the DOCUMENTED Managed Agents shapes (platform.claude.com, Sessions: GET /v1/sessions/{id}, GET /v1/sessions/{id}/events; beta managed-agents-2026-04-01)
// to the readback contract that sc09-fixture-session-v2.cjs consumes. Pure, offline. Live shapes remain UNVERIFIED until the first native run.
// Documented: session {id, agent:{id,version}, environment_id, metadata, status: rescheduling|running|idle|terminated, usage:{list_cost:{amount,currency}|null}, budget};
// events {data:[{id,type,processed_at,...}]}, agent.message.content[{type:'text',text}], session.status_idle with a stop_reason object (values not documented in the pages read).
const ISO = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/;
const costCents = lc => (lc && lc.currency === 'USD' && typeof lc.amount === 'string' && /^(0|[1-9][0-9]*)$/.test(lc.amount)) ? lc.amount : null; // minor units of USD = cents
const {createHash}=require('node:crypto');
const sha=s=>createHash('sha256').update(s,'utf8').digest('hex');
const nonEmpty=v=>typeof v==='string'&&v.length>0;
const tms=e=>e&&typeof e.processed_at==='string'&&ISO.test(e.processed_at)?Date.parse(e.processed_at):NaN;
 const payloadBound=(e,job)=>!!e&&typeof e.id==='string'&&e.id.length>0&&typeof e.processed_at==='string'&&e.processed_at.length>0&&Array.isArray(e.content)&&e.content.length===1&&e.content[0]?.type==='text'&&typeof e.content[0].text==='string'&&sha(e.content[0].text)===job.payloadSha;
 function causalTurn(ev,job,money){
  const idx=t=>ev.map((e,i)=>e&&e.type===t?i:-1).filter(i=>i>=0);
  const users=idx('user.message');
  if(users.length!==1||!payloadBound(ev[users[0]],job))return {ok:false,why:'REQUEST_NOT_SINGLE_BOUND'};
  const u=users[0];
  const run=idx('session.status_running').filter(i=>i>u),idle=idx('session.status_idle');
  if(!run.length)return {ok:false,why:'NO_RUN_AFTER_REQUEST'};
  const r=run[0],rLast=run[run.length-1]; // V5: several run events are legitimate; output must follow the FIRST run after the request
  const fin=idle.filter(i=>i>u);
  if(fin.length!==1||fin[0]<rLast)return {ok:false,why:'TERMINAL_NOT_UNIQUE_AFTER_RUN'};
  const i=fin[0];
  if(!ev[i].stop_reason||ev[i].stop_reason.type!=='end_turn')return {ok:false,why:'TERMINAL_NOT_END_TURN'};
  const msgIdx=idx('agent.message');
  if(msgIdx.some(m=>m<u))return {ok:false,why:'OUTPUT_BEFORE_REQUEST'};
  if(msgIdx.some(m=>m>i))return {ok:false,why:'OUTPUT_AFTER_TERMINAL'};
  if(msgIdx.some(m=>m<r))return {ok:false,why:'OUTPUT_BEFORE_RUN'};
  if(!msgIdx.length)return {ok:false,why:'NO_OUTPUT'};
  const msgs=msgIdx.map(m=>ev[m]);
  for(const m of msgs){ // ADV03/ADV06: well-formed provenance and real string text blocks; no coercion
   if(!nonEmpty(m.id)||!nonEmpty(m.processed_at)||!Array.isArray(m.content))return {ok:false,why:'MALFORMED_OUTPUT_EVENT'};
   for(const b of m.content)if(!b||typeof b!=='object'||typeof b.type!=='string'||(b.type==='text'&&typeof b.text!=='string'))return {ok:false,why:'MALFORMED_OUTPUT_BLOCK'};
  }
  if(new Set(msgs.map(m=>m.id)).size!==msgs.length)return {ok:false,why:'DUPLICATE_OUTPUT_EVENT_ID'};
  // V6 SC09-V5-04: documented provider order is ... agent.message, session.usage (snapshot), session.status_idle. The final usage snapshot must follow the last output and precede the terminal idle; any usage event after the terminal idle is undocumented and refused. Earlier per-request usage snapshots are allowed.
  const usageAll=idx('session.usage').filter(x=>x>u);
  if(usageAll.some(x=>x>i))return {ok:false,why:'USAGE_AFTER_TERMINAL_UNDOCUMENTED'};
  const lastMsg=msgIdx[msgIdx.length-1];
  const usage=usageAll.filter(x=>x>lastMsg&&x<i);
  const finalUse=usage.length?ev[usage[usage.length-1]]:null;
  if(!finalUse||!finalUse.usage||!finalUse.usage.list_cost||finalUse.usage.list_cost.currency!=='USD'||finalUse.usage.list_cost.amount!==money.amount)return {ok:false,why:'FINAL_USAGE_NOT_BEFORE_TERMINAL'};
  // V6 SC09-V5-02: every event in the turn (all runs, outputs, usage snapshots, terminal idle) carries an id and a strict ISO timestamp, in non-decreasing order along the event sequence.
  const turn=[];for(let k=u;k<=i;k++)if(['user.message','session.status_running','agent.message','session.usage','session.status_idle'].includes(ev[k]&&ev[k].type))turn.push(ev[k]);
  if(!turn.every(e=>nonEmpty(e.id)))return {ok:false,why:'EVENT_IDENTITY_MISSING'};
  const chain=turn.map(tms);
  if(chain.some(x=>Number.isNaN(x)))return {ok:false,why:'MALFORMED_TIMESTAMP'};
  for(let k=1;k<chain.length;k++)if(chain[k]<chain[k-1])return {ok:false,why:'CONTRADICTORY_TIMESTAMPS'};
  return {ok:true,u,r,i,msgs,msg:msgs[msgs.length-1],user:ev[u],snap:finalUse};
 }
function terminalCost(ev,session,events,expectedPayloadSha,authenticated){
  if(authenticated!==true||session.status!=='idle'||!Array.isArray(ev)||!ev.length||events.next_page!=null||events.has_more===true||events.hasMore===true)return null;
  if(!ev.every(e=>nonEmpty(e?.id)&&Number.isFinite(tms(e)))||new Set(ev.map(e=>e.id)).size!==ev.length||ev.some((e,i)=>i>0&&tms(e)<tms(ev[i-1])))return null;
  const u=ev.map((e,i)=>e.type==='user.message'?i:-1).filter(i=>i>=0);if(u.length!==1||!payloadBound(ev[u[0]],{payloadSha:expectedPayloadSha}))return null;
  const run=ev.findIndex((e,i)=>i>u[0]&&e.type==='session.status_running'),last=ev.length-1;
  if(run<0||ev[last].type!=='session.status_idle'||!nonEmpty(ev[last].stop_reason?.type)||ev.filter((e,i)=>i>u[0]&&e.type==='session.status_idle').length!==1||ev.some((e,i)=>e.type==='agent.message'&&i<run))return null;
  const activity=ev.reduce((n,e,i)=>['session.status_running','agent.message'].includes(e.type)?i:n,run),usage=ev.filter((e,i)=>i>activity&&i<last&&e.type==='session.usage'),final=usage[usage.length-1],amount=costCents(session.usage?.list_cost);
  if(amount===null||!final||costCents(final.usage?.list_cost)!==amount)return null;
  const evidence={sessionId:session.id,agentId:session.agent?.id,agentVersion:session.agent?.version,environmentId:session.environment_id,jobName:session.metadata?.sc09_job,gen:session.metadata?.gen,payloadSha:expectedPayloadSha,amount,currency:'USD',terminalReason:ev[last].stop_reason.type,terminalId:ev[last].id,usageId:final.id,eventsSha:sha(JSON.stringify(ev))};
  return {amount,evidence,evidenceHash:sha(JSON.stringify(evidence))};
}
function normaliseReadback(session, events, authenticated, expectedPayloadSha) {
  if (!session || typeof session !== 'object' || typeof session.id !== 'string') return null;
  const ev = events && Array.isArray(events.data) ? events.data : null;
  let stop = null, text = null, ordered = false;
  if (ev) {
    // every event needs an id and a strict ISO time in non-decreasing order; anything else makes the receipt unusable
    ordered = ev.every((e, i) => e && typeof e.id === 'string' && ISO.test(e.processed_at || '') && (i === 0 || ev[i - 1].processed_at <= e.processed_at));
    const idle = ev.filter(e => e.type === 'session.status_idle');
    if (ordered && idle.length === 1 && ev[ev.length - 1] === idle[0]) { const sr = idle[0].stop_reason; stop = sr && typeof sr === 'object' && typeof sr.type === 'string' ? sr.type : (typeof sr === 'string' ? sr : null); }
    const msgs = ev.filter(e => e.type === 'agent.message');
    if (msgs.length) { const last = msgs[msgs.length - 1]; const t = Array.isArray(last.content) ? last.content.filter(b => b && b.type === 'text' && typeof b.text === 'string').map(b => b.text).join('') : ''; text = t.length ? t : null; }
  }
  let cost=costCents(session.usage&&session.usage.list_cost),costProof=null,failureReason=null;
  if(expectedPayloadSha!==undefined){costProof=terminalCost(ev,session,events,expectedPayloadSha,authenticated);const turn=costProof?causalTurn(ev,{payloadSha:expectedPayloadSha},session.usage.list_cost):{ok:false,why:'TERMINAL_COST_UNVERIFIED'};cost=costProof?costProof.amount:null;stop=costProof?costProof.evidence.terminalReason:null;text=turn.ok?turn.msgs.flatMap(m=>m.content.filter(b=>b.type==='text').map(b=>b.text)).join('')||null:null;if(!turn.ok||!text)failureReason=turn.ok?'NO_OUTPUT':turn.why;}
  return {
    id: session.id, authenticated: authenticated === true,
    agent_id: session.agent && session.agent.id, agent_version: session.agent && session.agent.version, environment_id: session.environment_id,
    metadata: session.metadata, status: session.status,
    stop_reason: session.status === 'idle' ? stop : null, // terminal evidence only when the session is idle and the last event is its single idle event
    usage:{list_cost_cents:cost},final_message:text,...(expectedPayloadSha!==undefined?{costProof,failureReason}:{}),
  };
}
module.exports = { normaliseReadback, costCents };
