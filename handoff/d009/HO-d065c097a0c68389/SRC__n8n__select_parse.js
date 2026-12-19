// "Select Recent INBOX Packets": newest PKT-*.json files within 72h, max 10.
const files=($input.first().json?.d?.results)||($input.first().json?.value)||[];
const cut=Date.now()-72*3600*1000;
const pick=files.filter(f=>/^PKT-[A-Za-z0-9._-]+\.json$/.test(String(f.Name||''))&&Date.parse(f.TimeLastModified)>=cut).slice(0,10);
return pick.map(f=>({json:{name:f.Name}}));
