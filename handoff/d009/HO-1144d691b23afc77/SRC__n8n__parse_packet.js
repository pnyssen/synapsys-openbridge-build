// "Parse INBOX Packet And Return Path": parse each packet body; fail closed to an UNADDRESSED row, never throw.
const out=[];
const names=$('Select Recent INBOX Packets').all();
$input.all().forEach((it,i)=>{let p={};try{p=JSON.parse(String(it.json.data||''))}catch(e){p={id:names[i]?.json?.name||null,goal:'',expected_return:''}}
 const rp=String(p.expected_return||'');
 const ok=/^(MESH_QUEUE|05_AI_RETURNS_HASHED)\/[A-Za-z0-9._\/-]{3,300}$/.test(rp)&&!rp.includes('..');
 out.push({json:{packet:p,return_path:ok?rp:'MESH_QUEUE/RETURNS/_INVALID_RETURN_PATH_'}});});
return out;
