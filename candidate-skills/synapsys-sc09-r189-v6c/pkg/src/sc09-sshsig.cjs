'use strict';
// Pure verifier for OpenSSH detached SSHSIG signatures (ssh-keygen -Y sign), ed25519 only. No IO, no key material beyond the PUBLIC key in the signature.
// verify({message:Buffer, armored:string, namespace:string, fingerprint:'SHA256:...'}) -> {ok:true,fingerprint} | {ok:false,code}
const crypto = require('node:crypto');
const SPKI = Buffer.from('302a300506032b6570032100', 'hex');
function reader(buf) { let o = 0; return {
  u32() { if (o + 4 > buf.length) throw Error('SSHSIG_TRUNCATED'); const v = buf.readUInt32BE(o); o += 4; return v; },
  str() { const n = this.u32(); if (o + n > buf.length) throw Error('SSHSIG_TRUNCATED'); const s = buf.subarray(o, o + n); o += n; return s; },
  raw(n) { if (o + n > buf.length) throw Error('SSHSIG_TRUNCATED'); const s = buf.subarray(o, o + n); o += n; return s; },
  done() { return o === buf.length; } }; }
const S = b => { const l = Buffer.alloc(4); l.writeUInt32BE(b.length); return Buffer.concat([l, b]); };
function verify({ message, armored, namespace, fingerprint }) {
  try {
    if (!Buffer.isBuffer(message) || typeof armored !== 'string' || typeof namespace !== 'string' || !/^SHA256:[A-Za-z0-9+/]{43}$/.test(fingerprint || '')) return { ok: false, code: 'SSHSIG_INPUT' };
    const m = /^-----BEGIN SSH SIGNATURE-----\r?\n([A-Za-z0-9+/=\r\n]+)\r?\n-----END SSH SIGNATURE-----\r?\n?$/.exec(armored);
    if (!m) return { ok: false, code: 'SSHSIG_ARMOR' };
    const r = reader(Buffer.from(m[1].replace(/\s+/g, ''), 'base64'));
    if (r.raw(6).toString('latin1') !== 'SSHSIG') return { ok: false, code: 'SSHSIG_MAGIC' };
    if (r.u32() !== 1) return { ok: false, code: 'SSHSIG_VERSION' };
    const pubBlob = r.str(); const ns = r.str().toString('utf8'); r.str(); const halg = r.str().toString('latin1'); const sigBlob = r.str();
    if (!r.done()) return { ok: false, code: 'SSHSIG_TRAILING' };
    if (ns !== namespace) return { ok: false, code: 'SSHSIG_NAMESPACE' };
    const pr = reader(pubBlob); if (pr.str().toString('latin1') !== 'ssh-ed25519') return { ok: false, code: 'SSHSIG_KEYTYPE' };
    const pub = pr.str(); if (pub.length !== 32 || !pr.done()) return { ok: false, code: 'SSHSIG_KEY' };
    const fp = 'SHA256:' + crypto.createHash('sha256').update(pubBlob).digest('base64').replace(/=+$/, '');
    if (fp !== fingerprint) return { ok: false, code: 'SSHSIG_KEY_NOT_TRUSTED' };
    if (!['sha256', 'sha512'].includes(halg)) return { ok: false, code: 'SSHSIG_HASH' };
    const sr = reader(sigBlob); if (sr.str().toString('latin1') !== 'ssh-ed25519') return { ok: false, code: 'SSHSIG_SIGTYPE' };
    const sig = sr.str(); if (sig.length !== 64 || !sr.done()) return { ok: false, code: 'SSHSIG_SIG' };
    const signed = Buffer.concat([Buffer.from('SSHSIG'), S(Buffer.from(namespace)), S(Buffer.alloc(0)), S(Buffer.from(halg)), S(crypto.createHash(halg).update(message).digest())]);
    const ok = crypto.verify(null, signed, crypto.createPublicKey({ key: Buffer.concat([SPKI, pub]), format: 'der', type: 'spki' }), sig);
    return ok ? { ok: true, fingerprint: fp } : { ok: false, code: 'SSHSIG_BAD_SIGNATURE' };
  } catch (e) { return { ok: false, code: 'SSHSIG_MALFORMED' }; }
}
module.exports = { verify };
