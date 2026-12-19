const fs=require('fs'),cp=require('child_process'),a=require('assert');
const {FROZEN:C,preflight,buildPointer,sha256}=require('./gateway_recovery_node.js');
const FXD=process.env.TX002_FIXTURES||'../fixtures';const fx=n=>fs.readFileSync(FXD+'/'+n,'utf8');const PRE=fx('CURRENT_STATE_rev56_prestate.json'),V57=fx('STATE_v57.json'),NOW='2026-12-19T14:00:00Z';
const js=buildPointer(C,PRE,V57,NOW);
const py=cp.execFileSync('python3',['-I','-c',`
import sys;sys.path.insert(0,'.');import pointer_only_recovery as P
import os;D=os.environ.get('TX002_FIXTURES') or '../fixtures'
pre=open(D+'/CURRENT_STATE_rev56_prestate.json','rb').read();v=open(D+'/STATE_v57.json').read()
sys.stdout.write(P.dump_pointer(P.build_successor_pointer(pre,v,'${NOW}')))`],{encoding:'utf8'});
a.strictEqual(js,py);console.log('PARITY pointer bytes identical; sha256='+sha256(js),'bytes='+Buffer.byteLength(js));
const ok=preflight(C,C.controller,PRE,'"e"','V56?',V57,404,1);console.log('real prestate, v56 bytes unavailable offline ->',JSON.stringify(ok.reasons));
a.deepStrictEqual(ok.reasons,['STATE_V56_RAW_SHA_MISMATCH']);
a.strictEqual(preflight(C,'x',PRE,'"e"','V56?',V57,404,1).reasons.includes('CALLER_NOT_SOLE_WRITER'),true);
a.strictEqual(preflight(C,C.controller,PRE,'"e"','V56?',V57+' ',404,1).reasons.includes('STATE_V57_BYTES_OR_SHA_MISMATCH'),true);
a.strictEqual(preflight(C,C.controller,PRE,'"e"','V56?',V57,200,2).reasons.join(),'STATE_V56_RAW_SHA_MISMATCH,STATE_V58_EXISTS,STATE_V57_NOT_SINGLE_VERSION');
a.strictEqual(preflight(C,C.controller,js,'"e"','',V57,404,1).verdict,'ALREADY_EXECUTED');
console.log('JS parity + negative checks PASS');
