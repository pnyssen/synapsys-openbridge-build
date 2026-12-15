'use strict';
// Reference consumption gate for the Mesh Queue Worker (sole writer). FIXTURE/REFERENCE ONLY: it reuses the existing create-only store API
// {create, read, list} of admission-txn.cjs; it is not a new ledger and writes nothing outside the store it is handed.
const crypto = require('node:crypto');
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const J = o => Buffer.from(JSON.stringify(o));
const rd = (io, p) => { const b = io.read(p); return b ? JSON.parse(b.toString()) : null; };
// Successor selection: among returns for one task, never select HOLD/partial/superseded lineage; exactly one head or HOLD_AMBIGUOUS.
function selectSuccessor(cands) {
  const superseded = new Set(cands.flatMap(c => c.supersedes || []));
  const live = cands.filter(c => !superseded.has(c.id));
  const eligible = live.filter(c => c.disposition === 'COMPLETE_CANDIDATE' && c.accepted === true);
  if (live.length === 0) return { state: 'NO_RETURN', id: null };
  if (eligible.length === 1 && live.length === 1) return { state: 'SELECTED', id: eligible[0].id };
  if (eligible.length === 0 && live.length === 1) return { state: 'EVIDENCE_ONLY', id: null };
  return { state: 'HOLD_AMBIGUOUS', id: null };
}
// Consumption of one validated item. accept = {accepted_by, accepted_payload_sha256} from independent acceptance (not the producer).
function consume(io, item, ctx) {
  const key = sha(item.idempotency_key), psha = sha(item.return_canonical);
  if (item.accepted !== false || item.status !== 'RETURNED_SCHEMA_FILTERED_NOT_ACCEPTED') return { result: 'REJECTED', reason: 'VALIDATOR_OUTPUT_INVALID' };
  if (item.return.consumed_state_revision !== ctx.current_state_revision) return { result: 'REJECTED', reason: 'STALE_STATE' };
  const rec = { key: item.idempotency_key, payload_sha256: psha, disposition: item.disposition, state: 'EVIDENCE_RECORDED' };
  if (!io.create(`CONSUMPTION/${key}.json`, J(rec))) {
    const prior = rd(io, `CONSUMPTION/${key}.json`);
    return prior.payload_sha256 === psha ? { result: 'REPLAY', prior } : { result: 'CONFLICT_FIRST_RETAINED', prior };
  }
  return { result: 'RECORDED', rec };
}
// Link + capacity release only for a COMPLETE_CANDIDATE with independent acceptance naming the exact payload; HOLD/partial never link or release.
function link(io, item, accept) {
  const key = sha(item.idempotency_key), psha = sha(item.return_canonical);
  const prior = rd(io, `CONSUMPTION/${key}.json`);
  if (!prior) return { result: 'NOT_RECORDED' };
  if (item.disposition !== 'COMPLETE_CANDIDATE') return { result: 'NOT_LINKABLE', reason: item.disposition };
  if (!accept || accept.accepted_payload_sha256 !== psha || !accept.accepted_by || accept.accepted_by === item.identity.collector_id) return { result: 'NOT_ACCEPTED_INDEPENDENTLY' };
  if (!io.create(`LINKS/${item.identity.task_id}.json`, J({ task: item.identity.task_id, assignment: item.identity.assignment_id, payload_sha256: psha, accepted_by: accept.accepted_by }))) return { result: 'ALREADY_LINKED' };
  io.create(`CAPACITY_RELEASED/${item.identity.assignment_id}.json`, J({ task: item.identity.task_id }));
  return { result: 'LINKED' };
}
// Capacity: N slots; a slot is held by an assignment until released; refill assigns the next-ranked task id not yet held/linked.
function refill(io, slots, ranking) {
  const held = io.list('SLOTS').map(f => rd(io, `SLOTS/${f}`)).filter(Boolean);
  const heldTasks = new Set(held.map(h => h.task)), released = new Set(io.list('CAPACITY_RELEASED').map(f => f.replace('.json', '')));
  const live = held.filter(h => !released.has(h.assignment));
  const linked = new Set(io.list('LINKS').map(f => f.replace('.json', '')));
  const out = [];
  for (const t of ranking) {
    if (live.length + out.length >= slots) break;
    if (heldTasks.has(t.task) || linked.has(t.task)) continue;
    if (io.create(`SLOTS/${t.task}.${t.assignment}.json`, J({ task: t.task, assignment: t.assignment }))) out.push(t);
  }
  return { assigned: out.map(t => t.task), live: live.length + out.length };
}
module.exports = { selectSuccessor, consume, link, refill, sha };
