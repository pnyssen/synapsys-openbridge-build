// Runs the three Code-node sources exactly as stored in the patched workflow, against a $-shim and the real packet fields.
const fs=require('fs'),path=require('path'),assert=require('assert');
const wf=JSON.parse(fs.readFileSync(process.argv[2]));const src=n=>wf.nodes.find(x=>x.name===n).parameters.jsCode;
const run=async(code,env)=>{const f=new Function('$input','$',`return (async()=>{${code}})()`);return f(env.$input,env.$);};
const FX=path.join(__dirname,'../fixtures');
(async()=>{
 const pk=fs.readdirSync(FX).filter(f=>f.startsWith('PKT-')).map(f=>JSON.parse(fs.readFileSync(path.join(FX,f))));
 const now=new Date().toISOString();
 const listing={d:{results:[...pk.map(p=>({Name:p.id+'.json',TimeLastModified:now})),{Name:'NOTE-old.md',TimeLastModified:now},{Name:'PKT-old.json',TimeLastModified:'2020-01-01T00:00:00Z'}]}};
 const sel=await run(src('Select Recent INBOX Packets'),{$input:{first:()=>({json:listing})},$:()=>null});
 assert.strictEqual(sel.length,5);
 const bodies=sel.map((s,i)=>({json:{data:JSON.stringify(pk.find(p=>p.id+'.json'===s.json.name))}}));bodies.push({json:{data:'{not json'}});
 const selWithBad=[...sel,{json:{name:'PKT-bad.json'}}];
 const parsed=await run(src('Parse INBOX Packet And Return Path'),{$input:{all:()=>bodies},$:(n)=>({all:()=>selWithBad})});
 assert.strictEqual(parsed.length,6);assert.ok(parsed[5].json.return_path.includes('_INVALID_'));assert.ok(parsed.slice(0,5).every(p=>p.json.return_path.startsWith('MESH_QUEUE/RETURNS/')));
 const statuses=parsed.map(()=>({json:{statusCode:404}}));
 const out=await run(src('Classify INBOX Route State'),{$input:{all:()=>statuses},$:(n)=>n==='Parse INBOX Packet And Return Path'?{all:()=>parsed}:(n==='List Open INBOX Packets'?{first:()=>({json:listing})}:{first:()=>({json:{status:'PASS'}})})});
 const r=out[0].json.inbox_route_state;
 assert.strictEqual(r.open_packets,6);assert.strictEqual(r.worker_actionable,0);assert.strictEqual(r.route_waiting,5);assert.strictEqual(r.ambiguous,0);assert.strictEqual(r.unaddressed,0);assert.strictEqual(r.unreadable,1);assert.strictEqual(r.listing_state,'LISTED');assert.strictEqual(r.evidence_complete,false);assert.strictEqual(r.rows[5].return_state,'RETURN_UNVERIFIED');assert.strictEqual(r.return_present_unconsumed,0);assert.strictEqual(out[0].json.status,'PASS');
 // a landed return flips only that packet
 const st2=parsed.map((_,i)=>({json:{statusCode:i===3?200:404}}));
 const o2=(await run(src('Classify INBOX Route State'),{$input:{all:()=>st2},$:(n)=>n==='Parse INBOX Packet And Return Path'?{all:()=>parsed}:{first:()=>({json:{}})}}))[0].json.inbox_route_state;
 assert.strictEqual(o2.return_present_unconsumed,1);
 // A05: a failed listing is UNRESOLVED, never an empty inbox
 const o3=(await run(src('Classify INBOX Route State'),{$input:{all:()=>[]},$:(n)=>n==='Parse INBOX Packet And Return Path'?{all:()=>[]}:(n==='List Open INBOX Packets'?{first:()=>({json:{error:{httpCode:'503'}}})}:{first:()=>({json:{}})})}))[0].json.inbox_route_state;
 assert.strictEqual(o3.listing_state,'UNRESOLVED');assert.strictEqual(o3.evidence_complete,false);
 // D007-A1: an empty or all-stale window still emits one sentinel so Classify runs and says EMPTY_IN_WINDOW, never silence
 const emptyListing={d:{results:[{Name:'PKT-old.json',TimeLastModified:'2020-01-01T00:00:00Z'}]}};
 const selE=await run(src('Select Recent INBOX Packets'),{$input:{first:()=>({json:emptyListing})},$:()=>null});
 assert.strictEqual(selE.length,1);assert.strictEqual(selE[0].json.sentinel,true);
 const parsedE=await run(src('Parse INBOX Packet And Return Path'),{$input:{all:()=>[{json:{data:'x'}}]},$:()=>({all:()=>selE})});
 assert.strictEqual(parsedE.length,1);assert.strictEqual(parsedE[0].json.sentinel,true);
 const oE=(await run(src('Classify INBOX Route State'),{$input:{all:()=>[{json:{statusCode:404}}]},$:(n)=>n==='Parse INBOX Packet And Return Path'?{all:()=>parsedE}:(n==='List Open INBOX Packets'?{first:()=>({json:emptyListing})}:{first:()=>({json:{}})})}))[0].json.inbox_route_state;
 assert.strictEqual(oE.open_packets,0);assert.strictEqual(oE.inbox_observation,'EMPTY_IN_WINDOW');assert.strictEqual(oE.listing_state,'LISTED');assert.strictEqual(oE.evidence_complete,true);assert.strictEqual(oE.rows.length,0);
 // a failed listing with a sentinel is UNRESOLVED, not empty
 const oF=(await run(src('Classify INBOX Route State'),{$input:{all:()=>[{json:{statusCode:404}}]},$:(n)=>n==='Parse INBOX Packet And Return Path'?{all:()=>parsedE}:(n==='List Open INBOX Packets'?{first:()=>({json:{error:{httpCode:'503'}}})}:{first:()=>({json:{}})})}))[0].json.inbox_route_state;
 assert.strictEqual(oF.inbox_observation,'UNRESOLVED');assert.strictEqual(oF.evidence_complete,false);
 assert.strictEqual(r.inbox_observation,'PACKETS_PRESENT');
 console.log('node sim ok');
})().catch(e=>{console.error(e);process.exit(1)});
