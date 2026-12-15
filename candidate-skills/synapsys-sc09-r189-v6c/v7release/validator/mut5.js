const fs=require('fs'),cp=require('child_process');
const V=fs.readFileSync('v5.js','utf8'),G=fs.readFileSync('gate.cjs','utf8');
const M=[
['validator','isolation: catch rethrows',V,"  const m=Number.isInteger(idx)","  throw e;const m=Number.isInteger(idx)"],
['validator','duplicate message claimants not both rejected',V,"msgN.get(j.id)>1","false"],
['validator','duplicate job claimants not both rejected',V,"||jobN.get(idx)>1",""],
['validator','duplicate assignment claimants not both rejected',V,"asgN.get(meta.identity.assignment_id)>1","false"],
['validator','text size bound dropped',V,"if(txt.length>MAX_TEXT)fail('RETURN_TOO_LARGE');",""],
['validator','array bound dropped',V,"o.KNOWN.length>MAX_ARR||",""],
['validator','fault does not fail closed (fault item marked linkable)',V,"linkage_eligible:false,error_code","linkage_eligible:true,error_code"],
['gate','link release repair dropped',G,"const repaired = io.create(`CAPACITY_RELEASED/${item.identity.assignment_id}.json`, J({ task: item.identity.task_id }));","const repaired = false;"],
['gate','link conflict check dropped',G,"if (l.payload_sha256 !== psha || l.assignment !== item.identity.assignment_id) return { result: 'LINK_CONFLICT_FIRST_RETAINED', prior: l };",""],
['gate','payload-vs-record check dropped',G,"if (prior.payload_sha256 !== psha) return { result: 'PAYLOAD_NOT_RECORDED' };",""],
['gate','replay-before-stale dropped',G,"if (seen) return seen.payload_sha256 === psha ? { result: 'REPLAY', prior: seen } : { result: 'CONFLICT_FIRST_RETAINED', prior: seen };",""],
['gate','refill leak guard dropped',G," && !linked.has(h.task));",");"],
['gate','cycle detection dropped',G,"if (cands.length > 0 && live.length === 0) return { state: 'HOLD_CYCLIC_LINEAGE', id: null };",""],
['gate','retry cap ignored',G,"for (let n = 1; n <= max; n++)","for (let n = 1; n <= max + 99; n++)"],
['gate','escalation not once',G,"const first = io.create(`ESCALATIONS/${k}.json`, J({ key, max, state: 'RETRY_EXHAUSTED_ESCALATE' }));","const first = true; io.create(`ESCALATIONS/${k}.${Math.random()}.json`, J({ key }));"],
['gate','reconcile no-op',G,"if (l && io.create(","if (false && io.create("],
];
let killed=0;
for(const [kind,name,base,a,b] of M){ if(!base.includes(a)){console.log(name+': PATTERN MISSING');continue}
 const v=kind==='validator'?base.replace(a,b):V,g=kind==='gate'?base.replace(a,b):G; fs.writeFileSync('/tmp/v5/_mv.js',v);fs.writeFileSync('/tmp/v5/_mg.cjs',g);
 let out='';try{out=cp.execFileSync('node',['v5.test.cjs','_mv.js','_mg.cjs','admission-txn.cjs'],{encoding:'utf8',stdio:['ignore','pipe','pipe']})}catch(e){out=(e.stdout||'')+(e.stderr||'')}
 const m=out.match(/RESULT pass=(\d+) fail=(\d+)/);const dead=!m||m[2]!=='0';if(dead)killed++;console.log(name+': '+(dead?'KILLED':'SURVIVED')+' ['+(m?m[0]:'crash')+']');}
console.log('MUTANTS killed='+killed+' of '+M.length);
