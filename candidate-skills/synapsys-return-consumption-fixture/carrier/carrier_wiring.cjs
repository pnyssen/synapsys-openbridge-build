'use strict';
// Wires dispatch-record consumption to the EXISTING SC-09 carrier ledger (sc09-ledger_v5.cjs, vendored verbatim, hash-pinned by the workflow's own __def hashes).
// No new controller, queue or scheduler: it only fixes the ORDER of calls the carrier already offers.
//   commitReturn (ledger: verified return bytes)  ->  dispatch link observed (STEP 1h fixture, Python)  ->  consumeReturn  ->  admitNext
// consumeReturn is called ONLY after the dispatch record is observed to hold x_return_ref. Replays are idempotent at every step:
// commitReturn ALREADY_COMMITTED, link ALREADY_LINKED_NOOP, consumeReturn ALREADY_CONSUMED (same consumer id), admitNext ALREADY_ADMITTED.
const path = require('node:path'), fs = require('node:fs'), cp = require('node:child_process');
const L = require('./sc09_vendor/sc09-ledger_v5.cjs');
const { createLogStore } = require('./sc09_vendor/sc09-store-logcas.cjs');

function fileStore(dir) {
  fs.mkdirSync(dir, { recursive: true });
  return createLogStore({
    list: async d => fs.readdirSync(d),
    read: async f => fs.readFileSync(f, 'utf8'),
    createOnly: async (f, c) => { try { fs.writeFileSync(f, c, { flag: 'wx' }); return 'ok'; } catch (e) { if (e.code === 'EEXIST') return 'exists'; throw e; } },
  }, dir);
}
const FIX = path.join(__dirname, '..');
function linkDispatch(db, k, rid, tid, killAt) {            // real durable Python projection in its own process
  const env = { ...process.env }; delete env.SS_KILL_AT; if (killAt) env.SS_KILL_AT = killAt;
  const r = cp.spawnSync('python3', ['-I', path.join(FIX, 'durable_worker.py'), db, k, String(rid), tid], { env, encoding: 'utf8' });
  if (r.status !== 0) return { died: true, status: r.status };
  return JSON.parse(r.stdout);
}
const LINKED = new Set(['LINKED', 'ALREADY_LINKED_NOOP']);
class Crash extends Error {}
// step(): one idempotent pass. crashAfter: 'commit' | 'link' | 'consume' simulates process death after that step.
async function releaseNext(o) {
  const { store, cfg, pred, ret, verify, consumer, nextJob, bound, db, k, rid, tid, crashAfter, linkKill } = o;
  const c = await L.commitReturn(store, pred, ret, cfg, verify);
  if (!['COMMITTED', 'ALREADY_COMMITTED', 'VERIFIED_UPGRADE'].includes(c.state)) return { released: false, at: 'commit', state: c.state };
  if (crashAfter === 'commit') throw new Crash('commit');
  const d = linkDispatch(db, k, rid, tid, linkKill);
  if (d.died) return { released: false, at: 'link', state: 'LINK_PROCESS_DIED' };
  if (!LINKED.has(d.dispatch_state) && d.harness_state !== 'SKIPPED_CONSUMED') return { released: false, at: 'link', state: d.dispatch_state };
  if (crashAfter === 'link') throw new Crash('link');
  const s = await L.consumeReturn(store, pred, consumer, cfg);
  if (!['CONSUMED', 'ALREADY_CONSUMED'].includes(s.state)) return { released: false, at: 'consume', state: s.state };
  if (crashAfter === 'consume') throw new Crash('consume');
  const n = await L.admitNext(store, pred, nextJob, bound, cfg);
  return { released: true, state: n.state, jobName: n.jobName, gen: n.gen };
}
module.exports = { L, fileStore, linkDispatch, releaseNext, Crash };
