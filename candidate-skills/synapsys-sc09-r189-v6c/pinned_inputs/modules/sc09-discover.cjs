'use strict';
// SC09 v5 candidate: automatic discovery of the latest ACCEPTED returns for use as job inputs. Read-only; IO is injected.
// Trust chain per candidate (all must hold, otherwise the candidate is skipped and counted, never used):
//   marker file ACCEPT_SC09_<A|B>_<hash>.json  authored by a trusted principal  + verdict ACCEPTED + hash fields consistent
//   + (optional) release/work-object filters + exactly one return file RETURN_D007_SC09_*_<session_id>.md whose sha256 equals the marker hash.
// Ordering uses marker.accepted_at (ISO-8601, written by the trusted author); markers without a valid accepted_at rank oldest. Ties break by hash. Deterministic.
const crypto = require('node:crypto');
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const HEX = /^[a-f0-9]{64}$/;
const MK = /^ACCEPT_SC09_([AB])_([a-f0-9]{64})\.json$/;
const SESS = /^sesn_[A-Za-z0-9]+$/;
async function discoverAccepted(io, spec, opts) {
  const which = spec && spec.which, count = spec && spec.count;
  if (which !== 'A' && which !== 'B') throw new Error('DISCOVER_WHICH_INVALID');
  if (!Number.isInteger(count) || count < 1 || count > 3) throw new Error('DISCOVER_COUNT_INVALID');
  if (!Array.isArray(opts.trusted) || !opts.trusted.length) throw new Error('DISCOVER_TRUST_NOT_CONFIGURED');
  const names = await io.list('RETURNS'); const skipped = {}; const skip = r => { skipped[r] = (skipped[r] || 0) + 1; };
  const good = [];
  for (const n of names.filter(x => MK.test(x) && MK.exec(x)[1] === which)) {
    const hash = MK.exec(n)[2]; const path = 'RETURNS/' + n;
    let author; try { author = await io.author(path); } catch { skip('AUTHOR_UNREADABLE'); continue; }
    if (!author || !opts.trusted.includes(author)) { skip('AUTHOR_UNTRUSTED'); continue; }
    let m; try { m = JSON.parse(await io.read(path)); } catch { skip('MARKER_CORRUPT'); continue; }
    if (!m || m.verdict !== 'ACCEPTED' || m.return_hash !== hash || m.return_file_sha256 !== hash || !SESS.test(m.session_id || '')) { skip('MARKER_MISMATCH'); continue; }
    if (Array.isArray(opts.releaseIds) && !opts.releaseIds.includes(m.release_id)) { skip('RELEASE_FILTERED'); continue; }
    const files = names.filter(x => /^RETURN_D007_SC09_[A-Za-z0-9_.-]+\.md$/.test(x) && x.endsWith('_' + m.session_id + '.md'));
    if (files.length !== 1) { skip(files.length ? 'RETURN_FILE_AMBIGUOUS' : 'RETURN_FILE_MISSING'); continue; }
    if (typeof m.return_file === 'string' && m.return_file !== files[0]) { skip('RETURN_FILE_NAME_MISMATCH'); continue; }
    let text; try { text = await io.read('RETURNS/' + files[0]); } catch { skip('RETURN_FILE_UNREADABLE'); continue; }
    if (sha(text) !== hash) { skip('RETURN_FILE_CHANGED'); continue; }
    const t = typeof m.accepted_at === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/.test(m.accepted_at) ? Date.parse(m.accepted_at) : 0;
    good.push({ hash, file: files[0], text, t, session: m.session_id });
  }
  good.sort((x, y) => y.t - x.t || (x.hash < y.hash ? -1 : x.hash > y.hash ? 1 : 0));
  const picked = good.slice(0, count);
  if (!picked.length) throw new Error('DISCOVER_NONE_ACCEPTED');
  const text = picked.map(p => '[accepted return ' + p.hash + ']\n' + p.text).join('\n\n');
  return { text, sha256: sha(text), sources: picked.map(p => ({ hash: p.hash, file: p.file, session: p.session })), considered: names.filter(x => MK.test(x) && MK.exec(x)[1] === which).length, skipped };
}
module.exports = { discoverAccepted, sha };
