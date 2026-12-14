'use strict';
// JS port of the pure admission decision functions in d009_consume_strict.py (the reference). For KDX, task276 and n8n Code nodes.
// Must reproduce admission_vectors.json exactly (test-admission-core.cjs). Decimal money is exact (BigInt, 18 places); exponent forms are refused (stricter than Python).
const SCALE = 18n;
function money(x) {
  const s = String(x);
  if (!/^-?[0-9]+(?:\.[0-9]+)?$/.test(s)) throw new Error('MONEY');
  const neg = s.startsWith('-'); const [i, f = ''] = s.replace('-', '').split('.');
  if (f.length > 18) throw new Error('MONEY');
  const v = BigInt(i) * 10n ** SCALE + BigInt((f + '0'.repeat(18)).slice(0, 18));
  if (neg && v !== 0n) throw new Error('MONEY');      // negative money is refused, as in the Python reference
  return v;
}
const ASSIGN_KEYS = ['task_id', 'external_id', 'register', 'claim_key', 'controller_expected_return', 'assignment_expected_return', 'role', 'evidence_path', 'packet_sha256', 'cost_cap', 'funding_id', 'lease'];
const ECHO = ['task_id', 'external_id', 'claim_key', 'controller_expected_return', 'register', 'role', 'evidence_path', 'assignment_expected_return'];
const SINGLE = ['status', 'lane', 'authority', 'producer_lane', 'processor_provider', 'processor_model', 'provider_response_id', 'packet_sha256', 'cost_usd', 'output_tokens', 'reviewer_identity', 'signature'].concat(ECHO);
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function fundingOk(f, cap) { try { return !!f && 'window_usd' in f && money(f.approved_usd) >= money(cap) && money(f.window_usd) >= money(cap); } catch (e) { return false; } }
function leaseOk(l, holder, nowIso) { return holder === l.holder && Date.parse(l.expires_utc) > Date.parse(nowIso); }
const lookupClass = s => s === 404 ? 'ABSENT' : s === 200 ? 'PRESENT' : 'UNVERIFIED';
function filingClass(put, rb, equal) { if (rb !== 200) return 'READBACK_UNVERIFIED'; const ok = put >= 200 && put < 300; if (!equal) return ok ? 'READBACK_MISMATCH' : 'CONFLICT_FOREIGN_BYTES'; return ok ? 'FILED' : 'ALREADY_FILED_IDENTICAL'; }
function aggregateOk(used, cap, win) { try { return money(used) + money(cap) <= money(win); } catch (e) { return false; } }
function assignmentDiff(t, c) { if (!t || typeof t !== 'object' || !c || typeof c !== 'object') return ['ALL']; return ASSIGN_KEYS.filter(k => !eq(t[k], c[k])).sort(); }
function duplicateFields(text) { const lines = text.split('\n').map(l => l.trim()); return SINGLE.filter(k => lines.filter(l => new RegExp('^' + k + '\\s*:', 'i').test(l)).length > 1).sort(); }
module.exports = { fundingOk, leaseOk, lookupClass, filingClass, aggregateOk, assignmentDiff, duplicateFields, ASSIGN_KEYS, ECHO, SINGLE };
