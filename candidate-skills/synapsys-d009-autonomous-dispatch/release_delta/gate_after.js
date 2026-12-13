function sha256Hex(str){const u=new TextEncoder().encode(str);const K=[];let H=[];const isP=x=>{for(let i=2;i*i<=x;i++)if(x%i===0)return false;return true};const fr=x=>Math.floor((x-Math.floor(x))*4294967296);for(let n=2;K.length<64;n++){if(isP(n)){K.push(fr(Math.cbrt(n)));if(H.length<8)H.push(fr(Math.sqrt(n)))}}
const l=u.length;const n=(((l+8)>>6)+1)<<6;const b=new Uint8Array(n);b.set(u);b[l]=0x80;const bl=l*8;const hi=Math.floor(bl/4294967296);b[n-8]=(hi>>>24)&255;b[n-7]=(hi>>>16)&255;b[n-6]=(hi>>>8)&255;b[n-5]=hi&255;b[n-4]=(bl>>>24)&255;b[n-3]=(bl>>>16)&255;b[n-2]=(bl>>>8)&255;b[n-1]=bl&255;const W=new Array(64);const r=(x,c)=>(x>>>c)|(x<<(32-c));for(let o=0;o<n;o+=64){for(let i=0;i<16;i++)W[i]=(b[o+4*i]<<24)|(b[o+4*i+1]<<16)|(b[o+4*i+2]<<8)|b[o+4*i+3];for(let i=16;i<64;i++){const s0=r(W[i-15],7)^r(W[i-15],18)^(W[i-15]>>>3);const s1=r(W[i-2],17)^r(W[i-2],19)^(W[i-2]>>>10);W[i]=(W[i-16]+s0+W[i-7]+s1)|0;}let [a,bb,c,d,e,f,g,h]=H;for(let i=0;i<64;i++){const S1=r(e,6)^r(e,11)^r(e,25);const ch=(e&f)^(~e&g);const t1=(h+S1+ch+K[i]+W[i])|0;const S0=r(a,2)^r(a,13)^r(a,22);const mj=(a&bb)^(a&c)^(bb&c);const t2=(S0+mj)|0;h=g;g=f;f=e;e=(d+t1)|0;d=c;c=bb;bb=a;a=(t1+t2)|0;}H=[(H[0]+a)|0,(H[1]+bb)|0,(H[2]+c)|0,(H[3]+d)|0,(H[4]+e)|0,(H[5]+f)|0,(H[6]+g)|0,(H[7]+h)|0];}return H.map(x=>(x>>>0).toString(16).padStart(8,'0')).join('');}
const BASE='/sites/SynapSys/Shared Documents/SynapSys-Control/11_WORKING_MEMORY/';const SP='https://synapsysgroup.sharepoint.com/sites/SynapSys/_api/web/';const fileUrl=(p)=>SP+"GetFileByServerRelativeUrl('"+encodeURI(BASE+p)+"')";
const out=[];const reads=$input.all();
for(let i=0;i<reads.length;i++){
 const j=reads[i].json||{};
 if(Number(j.statusCode)!==200)continue;
 const raw=typeof j.raw==='string'?j.raw:(typeof j.body==='string'?j.body:'');
 if(!raw||raw.includes(String.fromCharCode(65533))||raw.charCodeAt(0)===0xFEFF)continue;
 const meta=$('Packet Paths').itemMatching(i).json;
 let p;try{p=JSON.parse(raw)}catch(e){continue}
 if(!p||p.route!=='lane_v1')continue;
 const lane=String(p.lane||'');if(!['D001','D008','D009','D011'].includes(lane))continue;
 const er=String(p.expected_return||'');
 const em=er.match(/^MESH_QUEUE\/RETURNS\/RETURN_(D0\d\d)_[A-Z0-9_]+(_v\d+)?\.md$/);if(!em||em[1]!==lane)continue;
 const pkSha=sha256Hex(raw);
 if(meta.caller_packet_sha256&&meta.caller_packet_sha256!==pkSha)continue;
 const srcs=Array.isArray(p.sources)?p.sources:[];
 if(srcs.length<2||srcs.length>8)continue;
 if(!srcs.every(s=>s!==null&&typeof s==='object'&&!Array.isArray(s)))continue;
 if(!/^MESH_QUEUE\/KIT\/LANES\/D0\d\d_LANE_PROFILE_v\d+\.md$/.test(String(srcs[0].path))||!String(srcs[0].path).includes(lane+'_LANE_PROFILE'))continue;
 if(!/^MESH_QUEUE\/KIT\/LANES\/CORE_D000_D001_D002_PROFILE_v\d+\.md$/.test(String(srcs[1].path)))continue;
 if(!srcs.every(s=>s&&/^[A-Za-z0-9_\/.\-]+$/.test(String(s.path||''))&&/^[a-f0-9]{64}$/.test(String(s.sha256||''))&&!String(s.path).includes('..')))continue;
 out.push({json:{lane,packet_path:meta.packet_path,packet_sha256:pkSha,packet:p,expected_return:er,return_name:er.split('/').pop(),return_check_url:fileUrl(er)+'?$select=Name'}});
}
return out;
