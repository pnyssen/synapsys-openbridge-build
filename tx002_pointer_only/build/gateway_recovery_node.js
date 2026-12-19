// CAS-RECOVERY-TX-002 pointer-only recovery: n8n Code-node logic (candidate, NOT deployed). sha256 below is copied verbatim from the live gateway Ix6pWtgiELwSrQNX node gw-5.
function sha256(m){function R(x,n){return(x>>>n)|(x<<(32-n));}var K=[1116352408,1899447441,3049323471,3921009573,961987163,1508970993,2453635748,2870763221,3624381080,310598401,607225278,1426881987,1925078388,2162078206,2614888103,3248222580,3835390401,4022224774,264347078,604807628,770255983,1249150122,1555081692,1996064986,2554220882,2821834349,2952996808,3210313671,3336571891,3584528711,113926993,338241895,666307205,773529912,1294757372,1396182291,1695183700,1986661051,2177026350,2456956037,2730485921,2820302411,3259730800,3345764771,3516065817,3600352804,4094571909,275423344,430227734,506948616,659060556,883997877,958139571,1322822218,1537002063,1747873779,1955562222,2024104815,2227730452,2361852424,2428436474,2756734187,3204031479,3329325298];var H=[1779033703,3144134277,1013904242,2773480762,1359893119,2600822924,528734635,1541459225],by=[];for(var i=0;i<m.length;i++){var c=m.charCodeAt(i);if(c<128)by.push(c);else if(c<2048)by.push(192|(c>>6),128|(c&63));else if(c<55296||c>=57344)by.push(224|(c>>12),128|((c>>6)&63),128|(c&63));else{i++;var c2=m.charCodeAt(i),cp=65536+(((c&1023)<<10)|(c2&1023));by.push(240|(cp>>18),128|((cp>>12)&63),128|((cp>>6)&63),128|(cp&63));}}var bl=by.length*8;by.push(128);while(by.length%64!==56)by.push(0);var hi=Math.floor(bl/4294967296),lo=bl>>>0;by.push((hi>>>24)&255,(hi>>>16)&255,(hi>>>8)&255,hi&255,(lo>>>24)&255,(lo>>>16)&255,(lo>>>8)&255,lo&255);var w=new Array(64);for(var j=0;j<by.length;j+=64){for(var t=0;t<16;t++)w[t]=((by[j+t*4]<<24)|(by[j+t*4+1]<<16)|(by[j+t*4+2]<<8)|by[j+t*4+3])|0;for(t=16;t<64;t++){var s0=R(w[t-15],7)^R(w[t-15],18)^(w[t-15]>>>3),s1=R(w[t-2],17)^R(w[t-2],19)^(w[t-2]>>>10);w[t]=(w[t-16]+s0+w[t-7]+s1)|0;}var a=H[0],b=H[1],c=H[2],d=H[3],e=H[4],f=H[5],g=H[6],h=H[7];for(t=0;t<64;t++){var S1=R(e,6)^R(e,11)^R(e,25),ch=(e&f)^((~e)&g),t1=(h+S1+ch+K[t]+w[t])|0,S0=R(a,2)^R(a,13)^R(a,22),mj=(a&b)^(a&c)^(b&c),t2=(S0+mj)|0;h=g;g=f;f=e;e=(d+t1)|0;d=c;c=b;b=a;a=(t1+t2)|0;}H[0]=(H[0]+a)|0;H[1]=(H[1]+b)|0;H[2]=(H[2]+c)|0;H[3]=(H[3]+d)|0;H[4]=(H[4]+e)|0;H[5]=(H[5]+f)|0;H[6]=(H[6]+g)|0;H[7]=(H[7]+h)|0;}var hex='';for(i=0;i<8;i++)hex+=('00000000'+(H[i]>>>0).toString(16)).slice(-8);return hex;}
const FROZEN={tx:'CAS-RECOVERY-TX-002',controller:'ChatGPT Hub / Navigator',wo:'WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001',
 preSha:'049eda7c92eb7c672b0fdd6d1237a25f1022452d026fe42abde513f1bfbe2b7e',preBytes:1025,
 v56Sha:'d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269',
 v57Sha:'03c4ac52a77797788ea11485a39f52ff2f964df3d74d5bb9ccdbdb6dbad41a73',v57Bytes:16054,
 v57Canon:'6030365a2e6959f5b7d117b9f142d7ba359b0105da28cedbc6f302798d3acace',
 auth:'STEWARD_D001_CAS_RECOVERY_TX002_REV56_PRESTATE_AUTHORITY_V1'};
const SC='05_AI_RETURNS_HASHED/'+FROZEN.wo+'/STATE_CONTROL/';
const byteLen=s=>Buffer.byteLength(s,'utf8');
function preflight(c,caller,pointerRaw,etag,v56Raw,v57Raw,v58Status,v57Versions){
 const r=[];let ptr;try{ptr=JSON.parse(pointerRaw);}catch(e){return{verdict:'CONFLICT',reasons:['POINTER_JSON_INVALID']};}
 let v57=null;try{v57=JSON.parse(v57Raw);}catch(e){r.push('V57_JSON_INVALID');}
 const v57ok=sha256(v57Raw)===c.v57Sha&&byteLen(v57Raw)===c.v57Bytes;
 if(ptr.current_revision===57&&ptr.state_sha256===c.v57Canon&&ptr.last_transaction_id===c.tx&&v57ok&&ptr.state_path===SC+'STATE_v57.json')return{verdict:'ALREADY_EXECUTED',reasons:[]};
 if(caller!==c.controller)r.push('CALLER_NOT_SOLE_WRITER');
 if(sha256(pointerRaw)!==c.preSha)r.push('POINTER_PRESTATE_SHA_MISMATCH');
 if(byteLen(pointerRaw)!==c.preBytes)r.push('POINTER_PRESTATE_BYTES_MISMATCH');
 if(!etag)r.push('ETAG_MISSING');
 if(ptr.work_object_id!==c.wo)r.push('POINTER_WORK_OBJECT_MISMATCH');
 if(ptr.current_revision!==56)r.push('STALE_REVISION');
 if(ptr.state_sha256!==c.v56Sha)r.push('POINTER_STATE_SHA_MISMATCH');
 if(ptr.state_path!==SC+'STATE_v56.json')r.push('POINTER_STATE_PATH_MISMATCH');
 if(ptr.sole_writer!==c.controller)r.push('SOLE_WRITER_MISMATCH');
 if(sha256(v56Raw)!==c.v56Sha)r.push('STATE_V56_RAW_SHA_MISMATCH');
 if(!v57ok)r.push('STATE_V57_BYTES_OR_SHA_MISMATCH');
 else{ if(sha256(JSON.stringify(v57))!==c.v57Canon)r.push('STATE_V57_CANONICAL_SHA_MISMATCH');
  if(v57.work_object_id!==c.wo)r.push('V57_WORK_OBJECT_MISMATCH');
  if(v57.state_revision!==57||v57.consumed_state_revision!==56)r.push('V57_REVISION_BINDING_MISMATCH');
  if(((v57.reconciliation_history||{}).predecessor_sha256)!==c.v56Sha)r.push('V57_PREDECESSOR_BINDING_MISMATCH');
  if(v57.sole_writer_lane!==c.controller)r.push('V57_WRITER_MISMATCH');}
 if(v58Status!==404)r.push('STATE_V58_EXISTS');
 if(v57Versions!==1)r.push('STATE_V57_NOT_SINGLE_VERSION');
 return{verdict:r.length?'CONFLICT':'PASS',reasons:r};}
function buildPointer(c,preRaw,v57Raw,now){
 const pre=JSON.parse(preRaw),s=JSON.parse(v57Raw);
 const er=(s.expected_return&&s.expected_return.return_id)||(s.next_action&&s.next_action.expected_return)||'UNRESOLVED';
 const n=Object.assign({},pre);
 Object.assign(n,{current_revision:57,state_path:SC+'STATE_v57.json',state_sha256:c.v57Canon,expected_return:er,updated_at:now,
  previous_pointer:{current_revision:56,state_sha256:c.v56Sha,pointer_file_sha256:c.preSha},reconciliation_reference:SC+'STATE_v57.json',
  advanced_by:'ChatGPT Hub / Navigator via CAS-RECOVERY-TX-002 pointer-only recovery rebound to existing STATE_v57 raw '+c.v57Sha});
 Object.assign(n,{hash_algorithm:'SHA256_CANONICAL_JSON_V1',state_commit_protocol:'LEGACY_UNSEALED_REBOUND',state_seal_status:'V57_EXISTING_UNSEALED_NOT_SEALED_BY_THIS_RECOVERY',last_transaction_id:c.tx,last_authority_reference:c.auth,
  recovery_binding:'REBOUND_EXISTING_UNSEALED_STATE_v57__PREDECESSOR_BOUND_BY_reconciliation_history.predecessor_sha256'});
 return JSON.stringify(n,null,2)+'\n';}
if(typeof module!=='undefined')module.exports={FROZEN,preflight,buildPointer,sha256};
