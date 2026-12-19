// "Parse INBOX Packet And Return Path": parse each packet body; fail closed to an UNREADABLE row, never throw.
const out=[];
const names=$('Select Recent INBOX Packets').all();
$input.all().forEach((it,i)=>{if(names[i]?.json?.sentinel){out.push({json:{packet:{},sentinel:true,unreadable:false,return_path_invalid:true,return_path:'MESH_QUEUE/RETURNS/_INVALID_RETURN_PATH_'}});return;}let p={},bad=false;try{p=JSON.parse(String(it.json.data||''));if(!p||typeof p!=='object'||Array.isArray(p))throw 0}catch(e){bad=true;p={id:names[i]?.json?.name||null,goal:'',expected_return:''}}
 const rp=String(p.expected_return||'');
 const ok=/^(MESH_QUEUE|05_AI_RETURNS_HASHED)\/[A-Za-z0-9._\/-]{3,300}$/.test(rp)&&!rp.includes('..');
 out.push({json:{packet:p,unreadable:bad,return_path_invalid:!ok,return_path:ok?rp:'MESH_QUEUE/RETURNS/_INVALID_RETURN_PATH_'}});});
return out;
