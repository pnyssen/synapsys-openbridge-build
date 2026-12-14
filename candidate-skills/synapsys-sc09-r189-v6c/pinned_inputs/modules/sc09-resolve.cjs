'use strict';
// SC09 v5 candidate: Work Object job register + capability/intelligence resolver. PURE: no IO, no clock, no secrets.
// The runner fetches the register, capability manifest, Goal Anchor and input texts by exact path, hash-checks them against release pins,
// then calls resolveSlots(). Anything unknown or unpinned fails closed. The manifest can never widen what the release allows (allowAgents).
const crypto = require('node:crypto');
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const fail = c => { throw new Error(c); };
const ID = /^[A-Za-z0-9_.-]{1,80}$/;
const HEX = /^[a-f0-9]{64}$/;
function pinned(text, pin, name) { if (typeof text !== 'string' || !HEX.test(String(pin)) || sha(text) !== pin) fail('RESOLVE_' + name + '_HASH_MISMATCH'); return text; }
function parseObj(text, name) { let o; try { o = JSON.parse(text); } catch { fail('RESOLVE_' + name + '_JSON'); } if (!o || typeof o !== 'object' || Array.isArray(o)) fail('RESOLVE_' + name + '_SHAPE'); return o; }
// Next-eligible planning: a job is eligible when every dependency is in `done`. Slot A = first eligible with no deps; slot B = first remaining job whose deps are exactly {A}.
function plan(reg) {
  if (!Array.isArray(reg.jobs) || reg.jobs.length < 1 || reg.jobs.length > 50) fail('REGISTER_JOBS_INVALID');
  const ids = new Set();
  for (const j of reg.jobs) { if (!j || typeof j !== 'object' || !ID.test(String(j.id)) || ids.has(j.id)) fail('REGISTER_JOB_ID_INVALID'); ids.add(j.id); }
  for (const j of reg.jobs) { if (!Array.isArray(j.deps || [])) fail('REGISTER_DEPS_INVALID'); for (const d of (j.deps || [])) if (!ids.has(d) || d === j.id) fail('REGISTER_DEP_UNKNOWN'); }
  const order = []; const done = new Set(); let progress = true;
  while (order.length < reg.jobs.length && progress) { progress = false; for (const j of reg.jobs) { if (done.has(j.id)) continue; if ((j.deps || []).every(d => done.has(d))) { order.push(j); done.add(j.id); progress = true; } } }
  if (order.length !== reg.jobs.length) fail('REGISTER_CYCLE');
  const A = order.find(j => (j.deps || []).length === 0); if (!A) fail('REGISTER_NO_ROOT');
  const B = order.find(j => j.id !== A.id && (j.deps || []).length === 1 && j.deps[0] === A.id) || null;
  return { A, B, remaining: order.filter(j => j !== A && j !== B).map(j => j.id) };
}
function pickAgent(manifest, cap, allow) {
  const c = manifest.capabilities && Object.hasOwn(manifest.capabilities, cap) ? manifest.capabilities[cap] : null;
  if (!c || !Array.isArray(c.agents)) fail('CAPABILITY_UNRESOLVED');
  const ok = c.agents.filter(a => a && a.status === 'ACTIVE' && /^agent_[A-Za-z0-9]+$/.test(a.agentId) && Number.isInteger(a.agentVersion) && /^env_[A-Za-z0-9]+$/.test(a.envId) && typeof a.costRank === 'number' && allow.includes(a.agentId + '@' + a.agentVersion + '@' + a.envId));
  if (!ok.length) fail('CAPABILITY_UNRESOLVED');
  ok.sort((x, y) => x.costRank - y.costRank || (x.agentId < y.agentId ? -1 : x.agentId > y.agentId ? 1 : 0));
  return { agent: ok[0], considered: c.agents.length, eligible: ok.length };
}
function slotConfig(j, manifest, anchor, texts, allow, slot, discovered) {
  if (typeof j.capability !== 'string' || !ID.test(j.capability)) fail('REGISTER_CAPABILITY_INVALID');
  if (typeof j.instruction !== 'string' || !j.instruction || typeof j.waveId !== 'string' || !ID.test(j.waveId) || typeof j.expectedReturn !== 'string' || !/^[A-Za-z0-9_.-]+\.md$/.test(j.expectedReturn)) fail('REGISTER_JOB_FIELDS_INVALID');
  const inputs = Array.isArray(j.inputs) ? j.inputs : fail('REGISTER_INPUTS_INVALID'); if (!inputs.length || inputs.length > 10) fail('REGISTER_INPUTS_INVALID');
  const parts = []; const bound = [];
  for (const i of inputs) { if (!i || !ID.test(String(i.name))) fail('REGISTER_INPUT_INVALID');
    if (i.discover !== undefined) { const d = (discovered || {})[i.name]; if (!d || typeof d.text !== 'string' || sha(d.text) !== d.sha256) fail('RESOLVE_DISCOVERED_INPUT_MISSING'); parts.push('### ' + i.name + '\n' + d.text); bound.push({ name: i.name, sha256: d.sha256, discovered: true, sources: d.sources.map(x => x.hash) }); continue; }
    if (!HEX.test(String(i.sha256))) fail('REGISTER_INPUT_INVALID'); const t = texts[i.name]; if (typeof t !== 'string' || sha(t) !== i.sha256) fail('RESOLVE_INPUT_HASH_MISMATCH'); parts.push('### ' + i.name + '\n' + t); bound.push({ name: i.name, sha256: i.sha256 }); }
  const pick = pickAgent(manifest, j.capability, allow);
  const inputText = parts.join('\n\n');
  // Goal inheritance: the agent is told which Goal Anchor governs the job, by identity and hash. The receipt (not the model) is the evidence.
  const instruction = 'GOAL ANCHOR ' + anchor.id + ' sha256:' + anchor.sha256 + '\nWork object: ' + anchor.workObjectId + ' job: ' + j.id + '\n\n' + j.instruction;
  return { slot, jobId: j.id, waveId: j.waveId, expectedReturn: j.expectedReturn, instruction, inputText, inputSha256: sha(inputText),
    provider: { agentId: pick.agent.agentId, agentVersion: pick.agent.agentVersion, envId: pick.agent.envId }, capability: j.capability, inputs: bound, selection: { considered: pick.considered, eligible: pick.eligible } };
}
// docs: { register, manifest, anchor } raw texts; pins: { register, manifest, anchor } sha256; texts: name->text; opts: { workObjectId, allowAgents:[agentId@version@envId], anchorId }
function resolveSlots(docs, pins, texts, opts) {
  const reg = parseObj(pinned(docs.register, pins.register, 'REGISTER'), 'REGISTER');
  const manifest = parseObj(pinned(docs.manifest, pins.manifest, 'MANIFEST'), 'MANIFEST');
  pinned(docs.anchor, pins.anchor, 'ANCHOR');
  if (reg.workObjectId !== opts.workObjectId) fail('REGISTER_WORK_OBJECT_MISMATCH');
  if (!Array.isArray(opts.allowAgents) || !opts.allowAgents.length) fail('ALLOW_AGENTS_REQUIRED');
  const anchor = { id: String(opts.anchorId || ''), sha256: pins.anchor, workObjectId: opts.workObjectId }; if (!ID.test(anchor.id)) fail('ANCHOR_ID_INVALID');
  const p = plan(reg); const out = { A: slotConfig(p.A, manifest, anchor, texts, opts.allowAgents, 'A', opts.discovered) };
  if (p.B) out.B = slotConfig(p.B, manifest, anchor, texts, opts.allowAgents, 'B', opts.discovered);
  out.provenance = { workObjectId: opts.workObjectId, anchorId: anchor.id, anchorSha256: pins.anchor, registerSha256: pins.register, manifestSha256: pins.manifest, remainingJobs: p.remaining };
  return out;
}
function discoverSpecs(registerText, pin) { const reg = parseObj(pinned(registerText, pin, 'REGISTER'), 'REGISTER'); const p = plan(reg); const out = {}; for (const j of [p.A, p.B].filter(Boolean)) for (const i of (Array.isArray(j.inputs) ? j.inputs : [])) if (i && i.discover !== undefined) { if (!ID.test(String(i.name))) fail('REGISTER_INPUT_INVALID'); out[i.name] = i.discover; } return out; }
module.exports = { resolveSlots, plan, pickAgent, sha, discoverSpecs };
