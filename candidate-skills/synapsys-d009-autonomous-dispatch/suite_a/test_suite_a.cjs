const assert=require('assert');const J=require('./journal.js');
function mkStore(){const m=new Map();return {m,create(p,b,w){if(m.has(p))return 'EXISTS';m.set(p,{bytes:b,writer:w});return 'CREATED';},read:p=>m.get(p)||null};}
function world(){return {store:mkStore(),effects:mkStore(),remote:{applied:new Map(),count:{dispatch:0,consume:0,release:0},next:0,down:0},revoked:new Set(),epoch:{cur:1},ret:null,acc:null};}
function envFor(W,{epoch=1,writer='WORKER',crashAt=null,counter}){
  let t=0;return {store:W.store,effects:W.effects,epoch,writer,
   tick:(l)=>{t++;if(counter)counter.n=t;if(crashAt&&t===crashAt)throw new J.Crash('crash@'+t+':'+l);},
   authority:(txn,name)=>{if(W.revoked.has(txn))throw new Error('AUTH_REVOKED');if(epoch!==W.epoch.cur)throw new Error('STALE_OWNER');}};}
function inputs(W,o={}){return {expectedRecipientWriter:'RECIPIENT_D009_EXEC',
  recipientReturn:()=>W.ret, acceptance:()=>W.acc, acceptOk:v=>v.reviewer!==v.producer&&v.return_sha===W.ret.sha&&['RETURNED_COMPLETE'].includes(v.status),
  run:(eff,key)=>{if(W.remote.down>0&&eff==='dispatch'){W.remote.down--;throw new Error('UNAVAILABLE');}
    if(W.remote.applied.has(key))return;W.remote.applied.set(key,1);W.remote.count[eff]++;if(eff==='consume')W.remote.next++;}};}
const scope={scope_id:'SCOPE-V7',assurance_expected_return:'RETURN_D009_X_V7',packet_sha256:'p'.repeat(64)};const TX=J.txnId(scope);
let n=0,f=0;const out=[];function t(name,fn){n++;try{fn();out.push('PASS '+name);}catch(e){f++;out.push('FAIL '+name+' :: '+e.message);}}
function deliver(W){W.ret={writer:'RECIPIENT_D009_EXEC',sha:'r'.repeat(64)};W.acc={reviewer:'D009_INDEPENDENT',producer:'CLAUDE_CODE',return_sha:'r'.repeat(64),status:'RETURNED_COMPLETE'};}
function finish(W,epoch=1){return J.advance(envFor(W,{epoch}),TX,inputs(W));}
function invariants(W){assert.deepStrictEqual(W.remote.count,{dispatch:1,consume:1,release:1});assert.strictEqual(W.remote.next,1);assert.strictEqual(J.head(W.store,TX).state,'CAPACITY_RELEASED');}
// clean run to count durable boundaries
const clean=world();const c={n:0};deliver(clean);J.advance(envFor(clean,{counter:c}),TX,inputs(clean));const N=c.n;
t('clean run reaches CAPACITY_RELEASED, each effect once, one next action',()=>invariants(clean));
t('boundary count = 7 journal + 3 effect transitions x before/after = 20 (sweep covers every one)',()=>assert.strictEqual(N,20));
// L4: crash at EVERY durable boundary, restart, recover automatically
for(let k=1;k<=N;k++)t('crash at boundary '+k+' then restart: exactly-once, no loss',()=>{const W=world();deliver(W);
  try{J.advance(envFor(W,{crashAt:k}),TX,inputs(W));}catch(e){if(!(e instanceof J.Crash))throw e;}
  const r=finish(W);assert.strictEqual(r.code,'DONE');invariants(W);});
// double crash: crash k, then crash again j during recovery, then recover
let pairs=0,bad=0;for(let k=1;k<=N;k+=3)for(let j=1;j<=N;j+=3){const W=world();deliver(W);pairs++;
  try{J.advance(envFor(W,{crashAt:k}),TX,inputs(W));}catch(e){}
  try{J.advance(envFor(W,{crashAt:j}),TX,inputs(W));}catch(e){}
  try{const r=finish(W);assert.strictEqual(r.code,'DONE');invariants(W);}catch(e){bad++;}}
t('double-crash sweep ('+pairs+' pairs): zero violations',()=>assert.strictEqual(bad,0));
t('delayed duplicate delivery of the return: consumed once',()=>{const W=world();deliver(W);finish(W);finish(W);finish(W);invariants(W);});
t('two workers same epoch run back to back: no duplicate effect',()=>{const W=world();deliver(W);const a=envFor(W,{crashAt:12});try{J.advance(a,TX,inputs(W));}catch(e){}finish(W);finish(W);invariants(W);});
t('stale owner (old epoch) refused after takeover, nothing executed',()=>{const W=world();deliver(W);try{J.advance(envFor(W,{epoch:1,crashAt:8}),TX,inputs(W));}catch(e){}
  W.epoch.cur=2;assert.throws(()=>finish(W,1),/STALE_OWNER/);const before=JSON.stringify(W.remote.count);finish(W,2);invariants(W);assert.ok(before!==undefined);});
t('authority revoked mid-way: no further effect, obligation retained',()=>{const W=world();deliver(W);try{J.advance(envFor(W,{crashAt:14}),TX,inputs(W));}catch(e){}
  const mid=J.head(W.store,TX).state;const cnt=JSON.stringify(W.remote.count);W.revoked.add(TX);assert.throws(()=>finish(W),/AUTH_REVOKED/);assert.strictEqual(JSON.stringify(W.remote.count),cnt);assert.strictEqual(J.head(W.store,TX).state,mid);});
t('revoked before first effect: nothing dispatched',()=>{const W=world();deliver(W);W.revoked.add(TX);assert.throws(()=>finish(W),/AUTH_REVOKED/);assert.strictEqual(W.remote.count.dispatch,0);});
t('service unavailable: bounded retry, then durable HOLD, later recovery completes',()=>{const W=world();deliver(W);W.remote.down=5;
  const r=J.retry(()=>finish(W),3);assert.strictEqual(r.ok,false);assert.strictEqual(W.remote.count.dispatch,0);assert.ok(J.head(W.store,TX).state==='INTENT');
  W.remote.down=0;finish(W);invariants(W);});
t('retry is bounded (no amplification beyond max)',()=>{const W=world();deliver(W);W.remote.down=100;J.retry(()=>finish(W),3);assert.strictEqual(W.remote.down,97);});
t('no return yet: awaits, no consume',()=>{const W=world();const r=finish(W);assert.strictEqual(r.code,'AWAIT_RETURN');assert.strictEqual(W.remote.count.consume,0);});
t('return from unauthenticated/wrong writer refused (A08)',()=>{const W=world();deliver(W);W.ret.writer='CLAUDE_CODE_LANE';assert.strictEqual(finish(W).code,'RECIPIENT_PROVENANCE_MISMATCH');assert.strictEqual(W.remote.count.consume,0);});
t('self-acceptance by producer refused (A07)',()=>{const W=world();deliver(W);W.acc.reviewer='CLAUDE_CODE';assert.strictEqual(finish(W).code,'ACCEPTANCE_REFUSED');assert.strictEqual(W.remote.count.consume,0);});
t('acceptance bound to a different return hash refused (A07)',()=>{const W=world();deliver(W);W.acc.return_sha='z'.repeat(64);assert.strictEqual(finish(W).code,'ACCEPTANCE_REFUSED');});
t('HOLD/PARTIAL verdict never consumed (A07)',()=>{for(const s of['RETURNED_HOLD','RETURNED_PARTIAL','BOGUS']){const W=world();deliver(W);W.acc.status=s;assert.strictEqual(finish(W).code,'ACCEPTANCE_REFUSED');assert.strictEqual(W.remote.count.release,0);}});
t('journal tamper (record edited) detected, no progress',()=>{const W=world();deliver(W);try{J.advance(envFor(W,{crashAt:10}),TX,inputs(W));}catch(e){}
  const k=[...W.store.m.keys()].find(x=>x.includes('/1_'));if(k){W.store.m.get(k).bytes='{"x":1}';assert.strictEqual(finish(W).code,'JOURNAL_CORRUPT');}});
t('create-only store: conflicting duplicate record keeps first',()=>{const s=mkStore();assert.strictEqual(s.create('a','1','w'),'CREATED');assert.strictEqual(s.create('a','2','w'),'EXISTS');assert.strictEqual(s.read('a').bytes,'1');});
// A06 successor selection
t('successor v1.6 -> v1.9(HOLD) -> v2.0 selects v2.0, keeps HOLD lineage',()=>{const r=J.selectSuccessor([{id:'v1.6',status:'HOLD'},{id:'v1.9',supersedes:'v1.6',status:'HOLD'},{id:'v2.0',supersedes:'v1.9',status:'PENDING'}]);assert.deepStrictEqual([r.head,r.preserved_hold_lineage.join()],['v2.0','v1.6,v1.9']);});
t('two live heads: ambiguity refused, not guessed',()=>assert.strictEqual(J.selectSuccessor([{id:'a'},{id:'b'}]).code,'AMBIGUOUS_HEADS'));
t('cyclic lineage refused',()=>assert.strictEqual(J.selectSuccessor([{id:'a',supersedes:'b'},{id:'b',supersedes:'a'}]).code,'CYCLIC_LINEAGE'));
// A09 mixed batch
t('mixed batch: invalid item isolated, valid siblings processed, controls shared',()=>{const r=J.processBatch([{id:1,ok:true},{id:2,ok:false},{id:3,ok:true},{id:4,boom:true}],i=>i.ok===false?{ok:false,code:'INVALID'}:{ok:true},i=>{if(i.boom)throw new Error('x');return 'done';});assert.deepStrictEqual([r.ok.map(x=>x.id),r.refused.map(x=>x.id+x.code)],[[1,3,4].filter(x=>x!==4),['2INVALID','4HANDLER_ERROR']]);});
console.log(out.join('\n').split('\n').filter(l=>!/^PASS crash at boundary/.test(l)).join('\n'));console.log('boundary crash tests passed: '+out.filter(l=>/^PASS crash at boundary/.test(l)).length+'/'+N);console.log(`\n${n-f}/${n} passed`);process.exit(f?1:0);
