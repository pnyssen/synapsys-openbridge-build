#!/usr/bin/env python3 -I
"""Generate the seat transfer kit. Run from anywhere inside a clone that contains the pinned commits:
   python3 -I build_seat_kit.py <outdir>
Reads pins from expected_returns.json, reads files only via git at the pinned commits, writes messages, paste parts, sheet."""
import hashlib, io, json, os, subprocess, sys, tarfile, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "pnyssen/synapsys-openbridge-build"
RAW = "https://raw.githubusercontent.com/%s/" % REPO
OUT = sys.argv[1] if len(sys.argv) > 1 else HERE
KITBRANCH = "claude/project-thread-2emi7i"
KITDIR = "handoff/seats/20261219"
PART_LIMIT = 11000

def git(*a):
    return subprocess.check_output(("git", "-C", HERE) + a)
def sha(b): return hashlib.sha256(b).hexdigest()
def show(c, p): return git("show", "%s:%s" % (c, p))
def tree(c, prefix):
    out = git("ls-tree", "-r", "--full-tree", "--name-only", c, "--", prefix).decode().split("\n")
    return [x for x in out if x]

E = json.load(open(os.path.join(HERE, "expected_returns.json")))["transfers"]

def table(c, paths):
    rows = []
    for p in paths:
        b = show(c, p)
        rows.append("- %s\n  bytes %d  sha256 %s\n  %s%s/%s" % (p, len(b), sha(b), RAW, c, p))
    return "\n".join(rows)

def clone_block(t, folder, extra=""):
    c = E[t]["commit"]
    return textwrap.dedent("""\
        git clone https://github.com/%s.git sb && cd sb
        git checkout %s
        test "$(git rev-parse HEAD)" = "%s" && echo PIN_OK
        cd %s
        sha256sum -c SHA256SUMS
        %s""") % (REPO, c, c, folder, extra)

def return_protocol(t):
    e = E[t]
    return textwrap.dedent("""\
        RETURN PROTOCOL (exact)
        1. Produce ONE return file named: %(n)s
        2. Its FIRST LINE must be exactly (copy it, do not paraphrase):
        %(p)s
        3. Include one section per item below, each heading containing the item id, each with a one-word verdict
           (ACCEPT, HOLD, REJECT or NOT_RUN), the evidence you actually used, and any named residual: %(s)s
        4. Intended Working Memory path: %(w)s
        5. After saving, if you can run a shell, run: sha256sum %(n)s ; then end your chat reply with one line:
           RETURN_FILE: %(n)s sha256 <64 hex> bytes <n>
           If you cannot run a shell, end with: RETURN_FILE: %(n)s sha256 NOT_COMPUTED, and put the full return text in your reply.
           (The intake checker recomputes the hash from the bytes; a claimed hash that does not match is reported MISMATCH.)
        6. Do not claim anything is released, installed, applied or independently assured by reading it. Say NOT_RUN for anything you did not execute.
        """) % dict(n=e["return_name"], p=e["packet_line"], s=", ".join(e["required_sections"]), w=e["return_wm_path"])

NONAUTH = ("Candidate material. Non-authorising. Nothing here is applied, installed or released. "
           "This message needs no attachment and no Working Memory access; every path below is a public URL pinned to a commit.")

# ---------- T1
def msg_t1():
    t = "T1"; e = E[t]; c = e["commit"]; f = "handoff/d007/HO-984dd35e6460c57a"
    paths = tree(c, f)
    paths = [p for p in paths if not p.endswith("INDEX.md")] + [f + ".BINDING.txt"]
    brief = show(c, f + "/BRIEF.md").decode()
    cmds = clone_block(t, f, textwrap.dedent("""\
        sha256sum MANIFEST.json            # must print cddadd6fcec6bd81f7ed4b8cec44ceff8710f5019c4bff91da740811b0b0dfee
        cat ../HO-984dd35e6460c57a.BINDING.txt
        mkdir -p /tmp/t1src && tar xzf sc09_restore_src.tgz -C /tmp/t1src && cd /tmp/t1src/sc09-restore
        python3 -I -m unittest discover -s tests
        node tests/parity.test.js
        python3 -I tests/run_mutants.py
        # nodes_sim needs the original n8n export (not in this bundle; hash 3756e822...cae). Fetch it by pinned URL from the D009 kit commit and re-check the hash:
        curl -fsSL -o /tmp/prestate.json https://raw.githubusercontent.com/pnyssen/synapsys-openbridge-build/5550f1719d6d5fd2b584759abcd1104595b429f3/handoff/d009/HO-1144d691b23afc77/PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json
        sha256sum /tmp/prestate.json       # must print 3756e82204bb1b80a601350eb97339d7f75e8710a4a4a8a8d291998318293cae
        python3 -I n8n/build_patch.py /tmp/prestate.json /tmp/patched.json /tmp/report.json > /dev/null
        node tests/nodes_sim.test.js /tmp/patched.json   # node sim ok"""))
    return "\n".join([
        e["packet_line"], "",
        "TO: D007 (release seat). TRANSFER T1 of 3. FROM: Claude Code lane for the Steward (Phil).",
        NONAUTH, "",
        "ASK: review one combined bundle and return one verdict per part. You release nothing by reviewing; any protected effect stays yours to release separately.",
        "Pin: repo %s, branch %s, commit %s" % (REPO, e["branch"], c), "",
        "STEP 1 - fetch and verify (copy-paste):", cmds, "",
        "Expected results: PIN_OK; every line OK; MANIFEST sha as stated; unit tests OK; parity ok; mutants killed 7/7; node sim ok. If any differs, stop and return MISMATCH with the line that differed.", "",
        "STEP 2 - files (path, bytes, sha256, URL):", table(c, paths), "",
        "STEP 3 - the bundle brief (verbatim from the pinned commit, BRIEF.md sha256 8539d39b7615800035e371fc133ed75252b2c6361ab0e28bfbb810622c29616c):", "----", brief.rstrip("\n"), "----", "",
        "NOTE on Part 3: Task277 host script v2 is superseded by v3, which is reviewed under transfer T2 (separate message). Review Part 3 for lineage only; do not clear v2 for a custodian run.", "",
        return_protocol(t) .replace("each heading containing the item id", "each heading starting 'Part 1', 'Part 2', 'Part 3'"),
        "Honest limits: producer tests are offline only; native n8n, native Worker and host execution are NOT_RUN; productive cycles 0 of 2; Task277 U5 0 of 7.", ""])

# ---------- T2
def msg_t2():
    t = "T2"; e = E[t]; c = e["commit"]; f = "handoff/d007/task277-host-script-v3"
    paths = tree(c, f)
    cmds = clone_block(t, f, textwrap.dedent("""\
        sha256sum SHA256SUMS               # must print d7752a986e1863247bffe8ea39180dbef70d4430e760851d530662e8e341053a
        bash -n task277_host_intervention_v3.sh && echo SYNTAX_OK
        cat CLOSURE_MATRIX.md V2_TO_V3_CHANGES.md CUSTODIAN_PREREQUISITES.md"""))
    return "\n".join([
        e["packet_line"], "",
        "TO: D007 (release seat). TRANSFER T2 of 3. FROM: Claude Code lane for the Steward (Phil).",
        NONAUTH, "",
        "ASK: review Task277 host script v3 against your six defects C01-C06 and return a verdict per defect. This message does NOT ask for, or authorise, a custodian run on the host. A run needs your separate clearance, the custodian, and the inputs below.", 
        "Pin: repo %s, branch %s, commit %s" % (REPO, e["branch"], c), "",
        "STEP 1 - fetch and verify (copy-paste):", cmds, "",
        "Expected: PIN_OK; SHA256SUMS lines all OK; SYNTAX_OK.", "",
        "STEP 2 - files (path, bytes, sha256, URL):", table(c, paths), "",
        "STEP 3 - what to decide (from CLOSURE_MATRIX.md in the folder): C01 neutralisation required and verified before each scratch Odoo start; C02 sensitive evidence redaction with canary; C03 bundle integrity and exit status; C04 T0 collection vs T0 qualification (predicates P01-P08 are the producer's record: confirm or replace via T0_PREDICATES_FILE); C05 filestore functional check; C06 rollback functional comparison. Closure here = implemented and exercised against a fake docker only; v3 has never run on the host.", "",
        "OPTIONAL replay (needs two inputs NOT in the repo): synapsys_v20_cumulative_20261217.zip sha256 ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411 (1,774,040 B; held in the Steward's project files, deliberately not published in this public repo) and t0_collect_v2.sh (in the folder). If you do not hold the zip, report the replay as NOT_RUN and review statically; committed REGRESSION_RESULTS.txt and MUTATION_RESULTS.txt are the producer's own results, not independent.",
        "  bash run_all.sh \"$PWD/task277_host_intervention_v3.sh\" /path/to/synapsys_v20_cumulative_20261217.zip \"$PWD/t0_collect_v2.sh\"   # producer reports 14 preserved + 29 new scenarios", "",
        return_protocol(t),
        "Honest limits: host assumptions 1-8 in CUSTODIAN_PREREQUISITES.md are unverified; CHG-2026-795 scope approval, D009 signer and D007 release are separate and open; U5 0 of 7.", ""])

# ---------- T3
def t3_files():
    c = E["T3"]["commit"]
    b = show(c, "handoff/d009/HO-1144d691b23afc77/sc09_restore_src.tgz")
    tf = tarfile.open(fileobj=io.BytesIO(b), mode="r:gz")
    out = []
    for m in tf.getmembers():
        if m.isfile() and not m.name.startswith("sc09-restore/evidence/"):
            out.append((m.name, tf.extractfile(m).read()))
    nd = show(c, "handoff/d009/HO-1144d691b23afc77/NODE_DIFF.txt")
    out.append(("sc09-restore/evidence/NODE_DIFF_20261219.txt", nd))
    return sorted(out)

def paste_parts():
    files = t3_files(); parts = [[]]; size = 0
    for n, b in files:
        s = b.decode("utf-8")
        assert "\n#ENDFILE" not in s and "\n#FILE " not in s
        blk = "#FILE %s %d %s\n%s\n#ENDFILE %s\n" % (n, len(b), sha(b), s, n)
        if size + len(blk) > PART_LIMIT and parts[-1]:
            parts.append([]); size = 0
        parts[-1].append(blk); size += len(blk)
    res = []
    for i, blks in enumerate(parts, 1):
        body = "".join(blks)
        res.append("#PART %d/%d body_sha256=%s\n%s#ENDPART %d/%d\n" % (i, len(parts), sha(body.encode()), body, i, len(parts)))
    return res, files

EXTRACT = '''import hashlib,re,sys,os
# usage: python3 -I extract.py OUTDIR part1.txt part2.txt ...   (each part = the pasted text saved to a file)
out=sys.argv[1]; bad=0; n=0
for pf in sys.argv[2:]:
    t=open(pf,encoding="utf-8").read()
    m=re.match(r"#PART (\\d+)/(\\d+) body_sha256=([0-9a-f]{64})\\n",t)
    e=re.search(r"#ENDPART (\\d+)/(\\d+)\\n?$",t)
    if not m or not e: print("PART_BAD_FRAMING",pf); bad+=1; continue
    body=t[m.end():e.start()]
    ok=hashlib.sha256(body.encode()).hexdigest()==m.group(3)
    print("PART",m.group(1),"of",m.group(2),"BODY_HASH","OK" if ok else "MISMATCH"); bad+=not ok
    for f in re.finditer(r"#FILE (\\S+) (\\d+) ([0-9a-f]{64})\\n(.*?)\\n#ENDFILE \\1\\n",body,re.S):
        name,size,h,c=f.groups(); b=c.encode(); g=len(b)==int(size) and hashlib.sha256(b).hexdigest()==h
        print(" FILE",name,"OK" if g else "MISMATCH"); bad+=not g; n+=1
        p=os.path.join(out,name); os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"wb").write(b)
print("FILES",n,"RESULT","PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
'''

def msg_t3(parts, files):
    t = "T3"; e = E[t]; c = e["commit"]; f = "handoff/d009/HO-1144d691b23afc77"
    brief = show(c, f + "/BRIEF.md").decode()
    paths = [p for p in tree(c, f) if "PRESTATE" in p or p.endswith(("MANIFEST.json", "SHA256SUMS", "NODE_DIFF.txt", "BRIEF.md", "sc09_restore_src.tgz"))] + [f + ".BINDING.txt"]
    pre = show(c, f + "/PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json")
    cmds = clone_block(t, f, textwrap.dedent("""\
        sha256sum MANIFEST.json            # must print a257f9ecdfa392d3b9cc50dd0d48d3e583ede2c2808f612f146dee9653655886
        cat ../HO-1144d691b23afc77.BINDING.txt
        sha256sum PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json   # must print 3756e82204bb1b80a601350eb97339d7f75e8710a4a4a8a8d291998318293cae
        mkdir -p /tmp/t3src && tar xzf sc09_restore_src.tgz -C /tmp/t3src && cd /tmp/t3src/sc09-restore
        python3 -I -m unittest discover -s tests      # 20 tests OK
        node tests/parity.test.js                      # parity ok 5
        python3 -I tests/run_mutants.py                # 7/7
        python3 -I tests/run_promotion_mutants.py      # 14/14
        python3 -I n8n/build_patch.py "$OLDPWD/PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json" /tmp/patched.json /tmp/report.json > /dev/null
        node tests/nodes_sim.test.js /tmp/patched.json   # node sim ok
        python3 -I n8n/verify_patch_vs_export.py \\"$OLDPWD/PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json\\" n8n/ADDITIVE_PATCH.json   # RESULT PASS changed_originals=0""")).replace('\\"', '"')
    zipsha = "2e2623ebff09f93425214350cdcec0f7ecbdd0b242748f5fa6a09d294a57d21b"
    return "\n".join([
        e["packet_line"], "",
        "TO: D009 (independent assurance seat). TRANSFER T3 of 3. FROM: Claude Code lane for the Steward (Phil).",
        NONAUTH, "",
        "ASK: independently challenge the SC-09 INBOX route-state sensor, the verified-return promotion rule and the crash/duplicate tests. This answers your earlier HOLD (A01-A06). Return one verdict per item A01-A06.",
        "Pin: repo %s, branch %s, commit %s (evidence kit seq 4, zip sha256 %s in the Steward's files, not needed here)." % (REPO, e["branch"], c, zipsha), "",
        "TWO WAYS TO GET THE CODE - use whichever your environment allows, and say which in your return:",
        "PATH A (you can run a shell with internet). Copy-paste:", cmds, "",
        "PATH B (you cannot fetch anything). The next messages from the Steward are numbered PASTE parts 1..%d containing every source file and test inline, each part with a body hash and each file with bytes and sha256. Save each part to a file, then run this extractor (about 20 lines) if you can execute Python; otherwise just read the files inline and report executable checks as NOT_RUN:" % len(parts),
        "----extract.py----", EXTRACT.rstrip("\n"), "----",
        "  python3 -I extract.py ./kit part1.txt part2.txt ...   then cd kit/sc09-restore and run the same Path A test commands that do not need the original export (unittest, parity, run_mutants, run_promotion_mutants).",
        "PATH B limit, stated honestly: the 231,501 B original export (sha256 3756e822...cae, %d bytes) is too large to paste. In Path B you CANNOT replay A01 against the original export. The producer's NODE_DIFF is included inline as producer output only. Report A01 as NOT_RUN in Path B, or fetch the export by URL: %s%s/%s/PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json" % (len(pre), RAW, c, f), "",
        "FILES BY URL (path, bytes, sha256, URL):", table(c, paths), "",
        "THE BRIEF (verbatim from the pinned commit, sha256 33b2e73f54d9e0ecb32a9c4b917dd45341ed0bb8141e3f268fab1c70616f3368):", "----", brief.rstrip("\n"), "----", "",
        return_protocol(t),
        "Open items you own, named so they are not inferred closed: A03 credential scope (D007 owns the answer; give your challenge) and A05 independent replay (yours; producer replay is not independent).",
        "Honest limits: promotion_gate.py is an executable MODEL of the rule; nothing proves the Worker runs it; native n8n and native Worker are NOT_RUN; productive cycles 0 of 2.", ""])

def sheet(docs):
    H = lambda k: sha(docs[k].encode("utf-8"))
    U = lambda k: "%s%s/%s/%s" % (RAW, KITBRANCH, KITDIR, k)
    rows = [("T1", "D007", "MSG_T1_D007_BUNDLE.txt", "SC-09 + Worker v5.9 combined bundle (4 parts)"),
            ("T2", "D007", "MSG_T2_D007_TASK277_V3.txt", "Task277 host script v3 review (no run authorised)"),
            ("T3", "D009", "MSG_T3_D009_KIT.txt", "SC-09 INBOX route-state evidence kit seq 4")]
    o = ["# Seat transfer sheet, 2026-12-19 (candidate, non-authorising)", "",
         "Status: **0 of 3 transfers verified.** A transfer counts as verified only when the seat's return file is read back by exact path and sha256 and `return_intake.py` prints MATCH. Nothing below claims D007 release or D009 assurance.", "",
         "| # | Seat | Paste into the seat | Return file the seat must produce | Where it should land |", "|---|---|---|---|---|"]
    for t, seat, k, d in rows:
        e = E[t]; rows_ = "| %s | %s | %s (%s) | `%s` | `%s` |" % (t, seat, k, d, e["return_name"], e["return_wm_path"]); o.append(rows_)
    o += ["", "Each message is self-contained: pinned commit, public raw URLs with bytes and sha256, exact commands with expected output, the return name, the packet header line, and the sha256 line format. No attachment and no Working Memory access are needed. The seat needs either a shell with internet, or (D009 only) the numbered paste parts.", ""]
    for t, seat, k, d in rows:
        e = E[t]
        o += ["## %s - %s (%s)" % (t, seat, d), "Copy-paste block A (seat can fetch URLs). Message sha256 `%s`:" % H(k), "```",
              "Fetch %s , confirm its sha256 is %s, then follow it exactly. Return one file as it specifies." % (U(k), H(k)), "```",
              "Copy-paste block B (seat cannot fetch): paste the whole file `%s/%s` (%d bytes)." % (KITDIR, k, len(docs[k].encode("utf-8")))]
        if t == "T3":
            o += ["For D009 without internet, after block B paste these parts in order, one message each:"]
            for p in sorted(x for x in docs if x.startswith("PASTE_T3_PART_")): o.append("- `%s` sha256 `%s` (%d bytes)" % (p, H(p), len(docs[p].encode("utf-8"))))
            o += ["Limit: the 231 KB original n8n export cannot be pasted, so A01 replay against it is NOT_RUN on this path."]
        o += ["", "When the seat answers, save its return as `%s` and run:" % e["return_name"], "```",
              "python3 -I handoff/seats/20261219/return_intake.py --transfer %s --file <path to return> --sha256 <sha256 the seat reported>" % t, "```", ""]
    o += ["Hash only (if the seat gave no hash): `python3 -I return_intake.py --hash-only --file <path>`. MATCH checks name, byte hash, first-line packet header, one verdict per required section. It does not judge the verdict.", "",
          "Not in the repo on purpose: synapsys_v20_cumulative_20261217.zip (sha256 ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411). The repo is public and the zip is SynapSys code; T2 regression replay by D007 is NOT_RUN unless D007 holds the zip. Your call whether to deliver it by another route."]
    return "\n".join(o) + "\n"

def main():
    os.makedirs(OUT, exist_ok=True)
    parts, files = paste_parts()
    docs = {"MSG_T1_D007_BUNDLE.txt": msg_t1(), "MSG_T2_D007_TASK277_V3.txt": msg_t2(), "MSG_T3_D009_KIT.txt": msg_t3(parts, files)}
    for i, p in enumerate(parts, 1): docs["PASTE_T3_PART_%d_OF_%d.txt" % (i, len(parts))] = p
    docs["extract.py"] = EXTRACT
    docs["TRANSFER_SHEET.md"] = sheet(docs)
    for k, v in docs.items():
        open(os.path.join(OUT, k), "w", encoding="utf-8", newline="\n").write(v)
    print("wrote", len(docs), "files;", len(parts), "paste parts;", [len(p) for p in parts])
if __name__ == "__main__": main()
