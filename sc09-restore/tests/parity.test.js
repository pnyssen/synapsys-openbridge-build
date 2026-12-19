const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const ctx={};vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../n8n/classify_core.js'),'utf8')+';this.classifyPacket=classifyPacket;this.laneOf=laneOf;',ctx);
const FX=path.join(__dirname,'../fixtures');const exp={
 'PKT-20261219-D009-PW399-CHALLENGE-001':'ROUTE_WAITING','PKT-20261219-D007-PW399-RELEASE-INQUIRY-001':'ROUTE_WAITING_UNMARKED',
 'PKT-20261219-D002-PW399-METHOD-KIND-001':'ROUTE_WAITING_UNMARKED','PKT-20261219-POWERWELLS-OWNER-EVIDENCE-001':'ROUTE_WAITING_UNMARKED','PKT-20261219-AVALIRA-OWNER-EVIDENCE-001':'ROUTE_WAITING_UNMARKED'};
let n=0;for(const f of fs.readdirSync(FX).filter(f=>f.startsWith('PKT-'))){const p=JSON.parse(fs.readFileSync(path.join(FX,f)));const r=ctx.classifyPacket(p,404);assert.strictEqual(r.class,exp[p.id],p.id);assert.strictEqual(r.return_state,'RETURN_PENDING');n++;}
assert.strictEqual(n,5);
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: worker go'},200).class,'WORKER_ACTIONABLE');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: worker go'},200).return_state,'RETURN_PRESENT_UNCONSUMED');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'see EXECUTOR: worker'},0).class,'UNADDRESSED');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: worker'},500).return_state,'RETURN_UNVERIFIED');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: zzz'},404).class,'AMBIGUOUS');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'do',target_lane:'D009 seat'},404).target_hint,'d009');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: d009',target_lane:'D007 seat'},404).class,'AMBIGUOUS');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: worker',target_lane:'D007'},404).class,'AMBIGUOUS');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: worker'},200,{unreadable:true}).class,'UNREADABLE');
assert.strictEqual(ctx.classifyPacket({id:'x',goal:'EXECUTOR: d009'},404,{returnPathInvalid:true}).return_state,'RETURN_UNVERIFIED');
console.log('parity ok',n);
