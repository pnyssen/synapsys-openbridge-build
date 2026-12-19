// "Select Recent INBOX Packets": newest PKT-*.json files within 72h, max 10.
const files=($input.first().json?.d?.results)||($input.first().json?.value)||[];
const cut=Date.now()-72*3600*1000;
const pick=files.filter(f=>/^PKT-[A-Za-z0-9._-]+\.json$/.test(String(f.Name||''))&&Date.parse(f.TimeLastModified)>=cut).slice(0,10);
// A07/D007-A1: never emit zero items. An empty window must still reach Classify so it can state EMPTY_IN_WINDOW (or UNRESOLVED) explicitly.
if(pick.length===0)return [{json:{name:'__NO_PACKETS__',sentinel:true}}];
return pick.map(f=>({json:{name:f.Name}}));
