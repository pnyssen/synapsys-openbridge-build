const {test} = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const candidate = require('../n8n_patches/invocation_canary_patch_candidate.json');
const resolver = require('../n8n_patches/resolver_patch_candidate.json');
const prestate = require('../n8n_patches/resolver_prestate_v28.json');
const original = {body:{envelope:{record:{invocation_id:'fixture'}}}};
const run = (name,input,upstream={}) => {
  const code=candidate.new_nodes.find(n=>n.name===name).parameters.jsCode;
  const item=json=>({first:()=>({json})});
  return Function('$input','$','require',code)(item(input),n=>item(upstream[n]),require)[0].json;
};
const decision={verified:true,entitled:true,invocation_id:'fixture'};
const prepare=(d=decision,request=original)=>run('Prepare Verified Claim',d,{'Canary Webhook':request});
const prepared=prepare();
const nodes={'Prepare Verified Claim':prepared};
test('service lookup survives upstream response',()=>{
  const input={body:{service_code:'SC-09'}};
  function lookup(expr){
    const body=Function('$json','$','$env','return '+expr.slice(3,-2))({result:[]},()=>({first:()=>({json:input})}),{});
    return JSON.parse(body).params.args[5][0][0][2];
  }
  assert.equal(lookup(prestate.nodes.find(n=>n.name==='Read Service Contract').parameters.jsonBody),null);
  assert.equal(lookup(resolver.modified_node_read_service_contract.parameters.jsonBody),'SC-09');
});
test('malformed and refused requests stop before transport',()=>{
  for(const request of [{},{body:{}},{body:{envelope:{record:{invocation_id:'../x'}}}}])assert.throws(()=>prepare(decision,request));
  for(const d of [{},{...decision,entitled:false},{...decision,verified:false},{...decision,invocation_id:'other'}])assert.throws(()=>prepare(d));
  assert.throws(()=>run('Resolve Signed Entitlement',decision));
});
test('synthetic Ed25519 fixture rejects invalid signature before claim preparation',()=>{
  const {publicKey,privateKey}=crypto.generateKeyPairSync('ed25519');
  const bytes=Buffer.from(JSON.stringify(original.body.envelope));
  const signature=crypto.sign(null,bytes,privateKey);
  assert.equal(crypto.verify(null,bytes,publicKey,signature),true);
  signature[0]^=1;
  assert.throws(()=>prepare({...decision,verified:crypto.verify(null,bytes,publicKey,signature)}));
});
test('creation requires exact status and item identity',()=>{
  const body={id:'abc',name:'fixture.json'};
  for(const statusCode of [undefined,null,'201',200,202,204,400,401,403,404,409,412,429,500])
    assert.throws(()=>run('Confirm Claim Creation',{statusCode,body},nodes));
  for(const bad of [{},{statusCode:201,body:{}},{statusCode:201,body:{...body,name:'other'}}])assert.throws(()=>run('Confirm Claim Creation',bad,nodes));
  assert.deepEqual(run('Confirm Claim Creation',{statusCode:201,body},nodes),{id:'abc'});
});
test('interrupted or inconsistent readback refuses admission',()=>{
  for(const response of [{},{statusCode:500,body:prepared.claim},{statusCode:200,body:prepare().claim},{statusCode:200,body:{}}])
    assert.throws(()=>run('Confirm Claim Readback',response,nodes));
  assert.equal(run('Confirm Claim Readback',{statusCode:200,body:prepared.claim},nodes).admitted,true);
});
test('parallel attempts and retry after interrupted create',async()=>{
  const fs=require('node:fs/promises'),os=require('node:os'),path=require('node:path');
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),'sc09-'));
  async function attempt(interrupt){
    const data=prepare(),up={'Prepare Verified Claim':data},file=path.join(dir,'fixture.json');
    let statusCode=201;
    try{await fs.writeFile(file,JSON.stringify(data.claim),{flag:'wx'});}
    catch(e){if(e.code!=='EEXIST')throw e;statusCode=409;}
    run('Confirm Claim Creation',{statusCode,body:{id:'abc',name:'fixture.json'}},up);
    if(interrupt)throw Error('interrupted');
    return run('Confirm Claim Readback',{statusCode:200,body:JSON.parse(await fs.readFile(file))},up);
  }
  try{
    const results=await Promise.allSettled([attempt(false),attempt(false)]);
    assert.equal(results.filter(r=>r.status==='fulfilled').length,1);
    await fs.unlink(path.join(dir,'fixture.json'));
    await assert.rejects(attempt(true),/interrupted/);
    await assert.rejects(attempt(false),/CREATION_UNCONFIRMED/);
  }finally{await fs.rm(dir,{recursive:true,force:true});}
});
test('verified identity and each entitlement dimension bind the signed record',()=>{
  const record={invocation_id:'fixture',principal:'caller',context_id:'1',target:'target',operation:'read',service_code:'SC-09',enforcement_class:'E1'};
  const contract={principal_allowlist:['caller'],context_allowlist:['1'],allowed_targets:['target'],operation_class:'read',capability_codes:['SC-09']};
  const check=(r,principal='caller')=>run('Resolve Signed Entitlement',{},{
    'Verify Invocation':{verified:true,principal,record:r},
    'Trusted Route Entitlement':contract,
    'Canary Webhook':{body:{envelope:{record:r}}}
  });
  assert.deepEqual(check(record),decision);
  for(const field of ['principal','context_id','target','operation','service_code','enforcement_class'])
    assert.throws(()=>check({...record,[field]:'other'}));
  assert.throws(()=>check(record,'other'));
  assert.throws(()=>check({...record,enforcement_class:'E2'}));
});
