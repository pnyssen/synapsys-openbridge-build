'use strict';
// Computes the SC09 source/config projection (release field runner.source_projection_sha256) and the per-module hashes of a V6C step.
// usage: node projection-v6c.cjs <STEP.js>   (the step AFTER any D007 config overlay; the projection excludes jobs, provenance and the release/decision path+hash fields)
const fs = require('fs'), crypto = require('crypto');
const P = require(require('path').join(__dirname, '..', 'src', 'sc09-trusted-ports.cjs'));
const s = fs.readFileSync(process.argv[2], 'utf8'); const lines = s.split('\n');
const ci = lines.findIndex(l => l.startsWith('const C = ')); if (ci < 0) throw Error('NO_CONFIG_LINE');
const C = JSON.parse(lines[ci].slice(10, -1)); const src = {};
for (const l of lines) if (l.startsWith('__def(')) new Function('__def', l)((n, text) => { src[n] = text; });
const srcSha = Object.fromEntries(Object.keys(src).sort().map(k => [k, crypto.createHash('sha256').update(src[k]).digest('hex')]));
console.log(JSON.stringify({ step_sha256: crypto.createHash('sha256').update(s).digest('hex'), source_projection_sha256: P.projectionOf(C, srcSha, crypto), modules: srcSha }, null, 1));