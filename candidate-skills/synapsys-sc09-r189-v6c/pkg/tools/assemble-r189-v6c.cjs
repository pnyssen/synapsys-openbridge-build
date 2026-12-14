'use strict';
// Materialises the R189 V6C SC09 Step from (1) the LIVE prestep (sha bb0a43b7...), (2) the filed module assembly + composed replay deltas
// (reproducing 400d1782...), then (3) the v6 delta: corrected store, ssh signature verifier, four trusted ports, odoo_read credential kind.
// usage: node assemble-r189-v6.cjs <prestep.js> <module.json> <replay.json> <dir with store/sshsig/ports> <out.js>
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const sha = x => crypto.createHash('sha256').update(x).digest('hex');
const [prestepP, modP, repP, dir, outP] = process.argv.slice(2);
const M = JSON.parse(fs.readFileSync(modP, 'utf8')), R = JSON.parse(fs.readFileSync(repP, 'utf8')), pre = fs.readFileSync(prestepP, 'utf8');
const materialise = eval('(' + M.materialiser + ')');
let s = materialise(pre, M.target.oldStepSha256, sha, M.modules, M.configPins);
if (sha(s) !== M.target.materialisedStepSha256) throw Error('MODULE_STEP_SHA_MISMATCH');
for (const e of R.edits) { if (e.node !== 'sc09-step') continue; if (s.split(e.before).length !== 2) throw Error('REPLAY_EDIT_ANCHOR ' + e.before.slice(0, 40)); s = s.replace(e.before, () => e.after); }
if (sha(s) !== R.assembledStepSha256) throw Error('COMPOSED_STEP_SHA_MISMATCH ' + sha(s));
const composedSha = sha(s);
const once = (a, b) => { if (s.split(a).length !== 2) throw Error('V6_ANCHOR ' + a.slice(0, 50)); s = s.replace(a, () => b); };
const mods = { './sc09-store-logcas.cjs': 'sc09-store-logcas.cjs', './sc09-sshsig.cjs': 'sc09-sshsig.cjs', './sc09-trusted-ports.cjs': 'sc09-trusted-ports.cjs', './sc09-native-runner.cjs': 'sc09-native-runner.cjs', './sc09-fixture-session-v3.cjs': 'sc09-fixture-session-v3.cjs' };
const lines = s.split('\n'); const pinsNew = {};
for (const [n, f] of Object.entries(mods)) { const body = fs.readFileSync(path.join(dir, f), 'utf8'); const pin = sha(body); pinsNew[n] = pin; const def = '__def(' + JSON.stringify(n) + ', ' + JSON.stringify(body) + ', ' + JSON.stringify(pin) + ');';
  const i = lines.findIndex(l => l.startsWith('__def(' + JSON.stringify(n) + ','));
  if (i >= 0) lines[i] = def; else { const j = lines.findIndex(l => l.startsWith('__def("./sc09-native-runner.cjs"')); if (j < 0) throw Error('DEF_ANCHOR'); lines.splice(j, 0, def); } }
const ci = lines.findIndex(l => l.startsWith('const C = ')); const C = JSON.parse(lines[ci].slice(10, -1));
C.pins.runner = pinsNew['./sc09-native-runner.cjs']; C.pins.adapter = pinsNew['./sc09-fixture-session-v3.cjs']; C.pins.store = pinsNew['./sc09-store-logcas.cjs']; C.pins.sshsig = pinsNew['./sc09-sshsig.cjs']; C.pins.ports = pinsNew['./sc09-trusted-ports.cjs'];
// V6C config defaults (bound by the release projection): one cap policy, one lock scope, one isolated no-provider namespace, the state folder key. Authority/roleBindings are supplied by D007 at assembly from the signed release.
C.caps = C.caps || { unitNano: 1e7, jobCapCents: 25, aggregateCapCents: 50 }; C.lockScope = C.lockScope || 'SC09_V6_RUN_LOCK'; C.f02Namespace = C.f02Namespace || 'SC09_F02_ISOLATED'; const __root = C.sp.folders.WO.replace(/\/[^/]*$/, ''); C.sp.folders.WOROOT = C.sp.folders.WOROOT || __root; C.sp.folders.STATE = C.sp.folders.STATE || __root + '/STATE_CONTROL';
if (process.env.SC09_CONFIG_OVERLAY) Object.assign(C, JSON.parse(fs.readFileSync(process.env.SC09_CONFIG_OVERLAY, 'utf8')));
lines[ci] = 'const C = ' + JSON.stringify(C) + ';'; s = lines.join('\n');
once("const kinds=['sp_read','sp_write','anthropic','sleep'];", "const kinds=['sp_read','sp_write','anthropic','odoo_read','sleep'];");
once("if(!r||!['sp_read','sp_write','anthropic'].includes(r.cred)", "if(!r||!['sp_read','sp_write','anthropic','odoo_read'].includes(r.cred)");
once("const runner = __req('./sc09-native-runner.cjs')({ ", "const __P = __req('./sc09-trusted-ports.cjs').createPorts({ http, crypto, ledger: __req('./sc09-ledger_v5.cjs'), createLogStore: __req('./sc09-store-logcas.cjs').createLogStore, store: __req('./sc09-store-logcas.cjs'), sshsig: __req('./sc09-sshsig.cjs'), now: replay.now, fresh: replay.fresh, config: C, srcSha: Object.fromEntries(Object.keys(__src).sort().map(k => [k, crypto.createHash('sha256').update(__src[k]).digest('hex')])) });\nconst runner = __req('./sc09-native-runner.cjs')({ authoriseGoal: __P.authoriseGoal, observeAcceptance: __P.observeAcceptance, observeFailureDisposition: __P.observeFailureDisposition, verifyFailureDisposition: __P.verifyFailureDisposition, ");
once("executionId: String($execution.id), C,", "executionId: String($execution.id), workflowId: String($workflow.id), C,");
fs.writeFileSync(outP, s);
console.log(JSON.stringify({ prestepSha256: sha(pre), moduleStepSha256: M.target.materialisedStepSha256, composedStepSha256: composedSha, v6StepSha256: sha(s), bytes: Buffer.byteLength(s), pins: pinsNew }, null, 1));