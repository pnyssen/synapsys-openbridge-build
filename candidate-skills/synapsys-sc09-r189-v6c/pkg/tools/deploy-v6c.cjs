'use strict';
// Bounded no-provider install / readback / rollback of the R189 V6C target onto the EXISTING inactive runner workflow via the n8n public API.
// Never activates the workflow. Dry-run unless --execute. The workflow id and prestate version are fixed below; any mismatch aborts before any write.
// env: N8N_URL (e.g. https://host/api/v1), N8N_API_KEY. usage:
//   node deploy-v6c.cjs check                         -> reads live workflow, verifies prestate (version, inactive, 10 nodes), writes prestate backup JSON if --backup <file>
//   node deploy-v6c.cjs install  <TARGET.json> <prestate.json> [--execute]
//   node deploy-v6c.cjs rollback <prestate.json> <TARGET.json> [--execute]
// Controlled comparison = sha256 of canonical JSON of {name,nodes,connections,settings} (node: id,name,type,typeVersion,position,parameters,credentials,disabled,webhookId); versionId/updatedAt/timestamps are NOT compared.
const fs = require('fs'), crypto = require('crypto');
const WF = 'fgpAZxvmZ93T6aSI', PRE_VERSION = '683a5ff0-7784-40f9-a93e-02c2b302c166', PRE_NODES = 10;
const sha = x => crypto.createHash('sha256').update(x).digest('hex');
const canon = v => Array.isArray(v) ? '[' + v.map(canon).join(',') + ']' : v && typeof v === 'object' ? '{' + Object.keys(v).sort().filter(k => v[k] !== undefined).map(k => JSON.stringify(k) + ':' + canon(v[k])).join(',') + '}' : JSON.stringify(v);
const controlled = w => ({ name: w.name, nodes: [...w.nodes].map(n => ({ id: n.id, name: n.name, type: n.type, typeVersion: n.typeVersion, position: n.position, parameters: n.parameters, credentials: n.credentials, disabled: n.disabled, webhookId: n.webhookId })).sort((a, b) => a.id < b.id ? -1 : 1), connections: w.connections, settings: w.settings });
const chash = w => sha(canon(controlled(w)));
async function api(method, path, body) {
  const r = await fetch(process.env.N8N_URL.replace(/\/$/, '') + path, { method, headers: { 'X-N8N-API-KEY': process.env.N8N_API_KEY, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const t = await r.text(); if (!r.ok) throw Error('N8N_' + method + '_' + path + '_' + r.status + ' ' + t.slice(0, 200)); return JSON.parse(t);
}
const put = w => api('PUT', '/workflows/' + WF, { name: w.name, nodes: w.nodes, connections: w.connections, settings: { executionOrder: (w.settings || {}).executionOrder || 'v1' } });
const rd = f => JSON.parse(fs.readFileSync(f, 'utf8'));
async function main() {
  if (!process.env.N8N_URL || !process.env.N8N_API_KEY) throw Error('N8N_ENV_MISSING');
  const [cmd, a1, a2] = process.argv.slice(2), exec = process.argv.includes('--execute'); const out = { cmd, execute: exec };
  const live = await api('GET', '/workflows/' + WF); out.live = { versionId: live.versionId, active: live.active, nodes: live.nodes.length, controlledSha256: chash(live) };
  if (live.active !== false) throw Error('WORKFLOW_ACTIVE_ABORT');
  if (cmd === 'check') { if (live.versionId !== PRE_VERSION || live.nodes.length !== PRE_NODES) out.state = 'NOT_PRESTATE'; else { out.state = 'PRESTATE_OK'; const bi = process.argv.indexOf('--backup'); if (bi > 0) { fs.writeFileSync(process.argv[bi + 1], JSON.stringify(live)); out.backup = { file: process.argv[bi + 1], sha256: sha(JSON.stringify(live)) }; } } return out; }
  const from = cmd === 'install' ? rd(a2) : rd(a1), to = cmd === 'install' ? rd(a1) : rd(a2);
  if (cmd === 'install') { if (live.versionId !== PRE_VERSION) throw Error('PRESTATE_VERSION_CHANGED_ABORT ' + live.versionId); if (chash(live) !== chash(from)) throw Error('PRESTATE_BACKUP_MISMATCH_ABORT'); }
  else if (cmd === 'rollback') { if (chash(live) !== chash(from) && chash(live) !== chash(to)) throw Error('LIVE_NEITHER_TARGET_NOR_PRESTATE_ABORT'); } else throw Error('USAGE');
  const want = cmd === 'install' ? to : rd(a1); out.expectedControlledSha256 = chash(want);
  if (!exec) { out.state = 'DRY_RUN_NO_WRITE'; return out; }
  await put(want); const back = await api('GET', '/workflows/' + WF);
  out.readback = { versionId: back.versionId, active: back.active, controlledSha256: chash(back) };
  out.state = back.active === false && chash(back) === chash(want) ? (cmd === 'install' ? 'INSTALLED_READBACK_MATCH' : 'ROLLED_BACK_READBACK_MATCH') : 'READBACK_MISMATCH';
  return out;
}
main().then(o => { console.log(JSON.stringify(o, null, 1)); process.exit(/MISMATCH/.test(o.state || '') ? 2 : 0); }, e => { console.error(JSON.stringify({ error: String(e.message || e) })); process.exit(1); });