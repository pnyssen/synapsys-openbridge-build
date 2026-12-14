'use strict';
const A = require('./admission-core.cjs'), V = require('./admission_vectors.json');
const fn = { funding_ok: A.fundingOk, lease_ok: A.leaseOk, lookup_class: A.lookupClass, filing_class: A.filingClass, aggregate_ok: A.aggregateOk, assignment_diff: A.assignmentDiff, duplicate_fields: A.duplicateFields };
let pass = 0, fail = 0;
for (const [k, list] of Object.entries(V)) for (const v of list) { const got = fn[k](...v.in); if (JSON.stringify(got) === JSON.stringify(v.out)) pass++; else { fail++; console.log('FAIL', k, JSON.stringify(v.in), 'py', JSON.stringify(v.out), 'js', JSON.stringify(got)); } }
console.log('vectors pass', pass, 'fail', fail); process.exit(fail ? 1 : 0);
