"""Mutate the n8n node sources (select/parse/wrapper) on a COPY, rebuild the patch, and require nodes_sim.test.js to fail.
usage: run_sensor_mutants.py PRESTATE_EXPORT.json"""
import os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H); EX = os.path.abspath(sys.argv[1])
M = [("select_parse.js", "if(pick.length===0)return [{json:{name:'__NO_PACKETS__',sentinel:true}}];", ""),
     ("parse_packet.js", "if(names[i]?.json?.sentinel){", "if(false){"),
     ("node_wrapper.js", "if(it.json.sentinel)return;", ""),
     ("node_wrapper.js", "!listing_ok?'UNRESOLVED':(rows.length===0?'EMPTY_IN_WINDOW':'PACKETS_PRESENT')", "(rows.length===0?'EMPTY_IN_WINDOW':'PACKETS_PRESENT')"),
     ("node_wrapper.js", "evidence_complete:listing_ok&&", "evidence_complete:true&&")]
killed = 0
for f, a, b in M:
    d = tempfile.mkdtemp(); shutil.copytree(R, d + "/r", ignore=shutil.ignore_patterns(".git"))
    p = d + "/r/n8n/" + f; s = open(p).read(); assert a in s, a
    open(p, "w").write(s.replace(a, b, 1))
    subprocess.run([sys.executable, "-I", d + "/r/n8n/build_patch.py", EX, d + "/p.json", d + "/rep.json"], capture_output=True, check=True)
    r = subprocess.run(["node", d + "/r/tests/nodes_sim.test.js", d + "/p.json"], capture_output=True); k = r.returncode != 0; killed += k
    print(("KILLED  " if k else "SURVIVED"), f, a[:55]); shutil.rmtree(d)
print(f"sensor mutants killed {killed}/{len(M)}"); sys.exit(0 if killed == len(M) else 1)
