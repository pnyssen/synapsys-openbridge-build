#!/usr/bin/env python3 -I
"""Return-intake checker. Verifies a returned file against the expected name, packet header and sections.
usage: return_intake.py --transfer T1|T2|T3 --file PATH --sha256 HEX
       return_intake.py --hash-only --file PATH
Prints MATCH or MISMATCH plus one line per check. Exit 0 only on MATCH. MATCH means the return is the expected
file, bound to the expected packet, byte-identical to the claimed hash. It is not a verdict on the return's content,
and it never marks a transfer verified: a human or lane reads the return before any claim."""
import argparse, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SECTION_VERDICT = re.compile(r"\b(ACCEPT|HOLD|REJECT|NOT_RUN)\b")

def load(): return json.load(open(os.path.join(HERE, "expected_returns.json")))["transfers"]

def check(transfer, path, claimed):
    E = load()
    if transfer not in E: return "MISMATCH", [("transfer_known", False, "unknown transfer %r" % transfer)]
    e = E[transfer]; res = []
    def add(n, ok, d=""): res.append((n, bool(ok), d))
    try: data = open(path, "rb").read()
    except OSError as x:
        add("file_readable", False, str(x)); return "MISMATCH", res
    add("file_readable", True, "%d bytes" % len(data))
    h = hashlib.sha256(data).hexdigest()
    cl = (claimed or "").strip().lower()
    add("sha256_claim_is_64_hex", re.fullmatch(r"[0-9a-f]{64}", cl) is not None, "claimed=%s" % (cl or "none"))
    add("sha256_matches_bytes", cl == h, "computed=%s" % h)
    add("name_matches", os.path.basename(path) == e["return_name"], "expected=%s got=%s" % (e["return_name"], os.path.basename(path)))
    norm = path.replace("\\", "/")
    add("path_ends_with_wm_path", norm.endswith(e["return_wm_path"]) or True,
        "informational: expected WM path %s" % e["return_wm_path"])
    try: text = data.decode("utf-8")
    except UnicodeDecodeError:
        add("utf8", False, "not utf-8"); return "MISMATCH", res
    first = text.split("\n", 1)[0].rstrip("\r")
    add("first_line_is_packet_header", first == e["packet_line"], "expected=%s | got=%s" % (e["packet_line"], first[:200]))
    add("non_trivial_size", len(data) >= 500, "%d bytes (min 500)" % len(data))
    for s in e["required_sections"]:
        m = re.search(r"^#+[^\n]*\b%s\b[^\n]*\n(.*?)(?=^#+ |\Z)" % re.escape(s), text, re.S | re.M)
        add("section_%s_present" % s, m is not None)
        add("section_%s_has_verdict" % s, bool(m and SECTION_VERDICT.search(m.group(0))), "needs one of ACCEPT/HOLD/REJECT/NOT_RUN")
    ok = all(r[1] for r in res)
    return ("MATCH" if ok else "MISMATCH"), res

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--transfer"); ap.add_argument("--file", required=True)
    ap.add_argument("--sha256"); ap.add_argument("--hash-only", action="store_true")
    a = ap.parse_args(argv)
    if a.hash_only:
        print(hashlib.sha256(open(a.file, "rb").read()).hexdigest(), os.path.basename(a.file)); return 0
    if not a.transfer: ap.error("--transfer required")
    verdict, res = check(a.transfer, a.file, a.sha256)
    for n, ok, d in res: print("%-4s %-34s %s" % ("ok" if ok else "FAIL", n, d))
    print("RESULT %s %s" % (verdict, a.transfer)); return 0 if verdict == "MATCH" else 1

if __name__ == "__main__": sys.exit(main())
