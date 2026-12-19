// Independent re-implementation of the operational admission decision, written from the documented check order only
// (engagement.py docstring + trusted_state.py), NOT from the Python code. Usage: node decide.mjs vectors.json -> JSON array of decisions.
import { createHmac, timingSafeEqual } from 'node:crypto';
import { readFileSync } from 'node:fs';
const pj = (o) => { // json.dumps(sort_keys=True) formatting for the token body (ints, strings, null only)
  if (o === null) return 'null'; if (typeof o === 'number') return String(o); if (typeof o === 'string') return JSON.stringify(o);
  return '{' + Object.keys(o).sort().map((k) => JSON.stringify(k) + ': ' + pj(o[k])).join(', ') + '}'; };
const mac = (key, body) => createHmac('sha256', key).update(pj(body)).digest('hex');
function problems(st, now) {
  const p = []; if (st.read_at == null || now - st.read_at > 900 || now < st.read_at) p.push('STALE_OR_UNDATED_READ');
  const names = [['work_objects', 'NO_WORK_OBJECT_REGISTRY'], ['contexts', 'NO_CONTEXT_ENTITLEMENT_RECORD'], ['pointer', 'NO_REVISION_POINTER'], ['capsule_rev', 'NO_CAPSULE_REVISION'], ['spend', 'NO_SPEND_RECORD']];
  for (const [k, n] of names) { const v = st[k]; if (v == null || (typeof v === 'object' && Object.keys(v).length === 0) || v === '') p.push(n); } return p; }
function decide(c, seen) {
  if (!c.key_present) return 'REJECT_NO_AUTH_KEY';
  const t = c.token, body = { packet_id: t.packet_id, actor_user: t.actor_user, work_object: t.work_object, state_revision: t.state_revision, issued_at: t.issued_at };
  const tok = { ...body, mac: mac(t.key, body) }; const verifyKey = 'conformance-key-0000000000000000';          // the verifier's configured key
  const want = Buffer.from(mac(verifyKey, body)), got = Buffer.from(tok.mac);
  if (want.length !== got.length || !timingSafeEqual(want, got) || c.now - body.issued_at > 600 || body.issued_at > c.now + 5) return 'REJECT_UNAUTHENTICATED';
  const sc = c.scope, why = c.state_none ? ['NO_TRUSTED_STATE'] : problems({ ...c.state, read_at: c.now - c.state.read_age }, c.now);
  if (why.length) return 'REJECT_NO_TRUSTED_STATE:' + why[0];
  const D = c.state;
  if (!sc.context || !sc.work_object || !(sc.evidence_pins && sc.evidence_pins.length)) return 'REJECT_NO_SCOPE';
  if (body.work_object !== sc.work_object || body.state_revision !== (sc.state_revision ?? null) || body.packet_id !== sc.packet_id) return 'REJECT_TOKEN_SCOPE_MISMATCH';
  const wo = D.work_objects[sc.work_object]; if (!wo) return 'REJECT_WORK_OBJECT_UNKNOWN';
  if (wo.status !== 'open' || !wo.eligible) return 'REJECT_WORK_OBJECT_NOT_ELIGIBLE';
  if (wo.context !== sc.context) return 'REJECT_WORK_OBJECT_CONTEXT_MISMATCH';
  const cx = D.contexts[sc.context], a = body.actor_user;
  const ok = cx && Number.isInteger(a) && [cx.steward_user, ...cx.members].filter((u) => u !== null).includes(a); if (!ok) return 'REJECT_ACTOR_NOT_ENTITLED';
  const ptr = D.pointer;
  if (ptr.work_object === sc.work_object) { if (sc.state_revision !== ptr.revision || sc.state_sha256 !== ptr.state_sha256) return 'REJECT_STALE_REVISION'; }
  else if (sc.state_revision == null) return 'REJECT_NO_REVISION';
  if (wo.odoo_state_revision !== 0 && wo.odoo_state_revision != null && wo.odoo_state_revision !== sc.state_revision) return 'REJECT_REVISION_CONFLICT';
  if (D.spend.state !== 'KNOWN') return 'HELD_SPEND_UNKNOWN';
  const rc = sc.release_class ?? 'RC-00'; if (rc !== 'RC-00' && !(sc.d007_release_ref && sc.d007_release_ref.sha256)) return 'HELD_NEEDS_D007_RELEASE';
  const key = JSON.stringify([c.name === 'x' ? '' : 'hot_work_object', sc.context, sc.work_object, [...sc.evidence_pins].sort()]);
  if (seen.has(key)) return 'DUPLICATE_NOOP'; if (seen.size + 1 > c.budget) return 'HELD_BUDGET'; seen.add(key); return 'ADMITTED_OPERATIONAL'; }
const vectors = JSON.parse(readFileSync(process.argv[2], 'utf8'));
console.log(JSON.stringify(vectors.map((c) => { const seen = new Set(); const r = [decide(c, seen)]; if (c.repeat) r.push(decide(c, seen)); return r; })));
