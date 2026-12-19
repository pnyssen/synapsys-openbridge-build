"""Text bundle for Working Memory filing (sp_write is text-only). `python3 bundle.py pack OUT` / `unpack IN DIR`.
Each file: header line with relpath, bytes, sha256; unpack verifies every file."""
import sys, os, hashlib
FILES = ["README.md","build_data.py","bundle.py","wm_retrieval/__init__.py","wm_retrieval/__main__.py","wm_retrieval/paths.py","wm_retrieval/failures.py",
 "wm_retrieval/events.py","wm_retrieval/resolver.py","wm_retrieval/measures.py","wm_retrieval/closure.py","wm_retrieval/closedloop_binding.py","tests/test_closedloop_binding.py","tests/vendor/closedloop.py","data/CATALOGUE_BINDING_PATCH_CANDIDATE_20261219.json","tests/test_wm_retrieval.py","tests/mutation_check.py",
 "data/events_20261219.jsonl","data/failure_register_20261219.json","data/propagation_20261219.json","data/measures_20261219.json","wm_retrieval/catalogue.py","tests/test_catalogue.py","data/catalogue_snapshot_20261219.json","data/CATALOGUE_INHERITANCE_PATCH_CANDIDATE_20261219_v2.json","data/coverage_matrix_20261219.json","data/coverage_summary_20261219.json","wm_retrieval/execution_gate.py","tests/test_execution_gate.py","tests/mutation_gate.py","data/EXECUTION_GATE_CLAUSE_v1.txt","data/EXECUTION_GATE_PATCH_CANDIDATE_20261219_v1.json","wm_retrieval/inheritance_verify.py","tests/test_inheritance_verify.py","tests/mutation_inherit.py"]
H = "=====FILE "
def pack(out):
    root = os.path.dirname(os.path.abspath(__file__)); parts = []
    for f in FILES:
        b = open(os.path.join(root, f), "rb").read()
        parts.append(f"{H}{f} {len(b)} {hashlib.sha256(b).hexdigest()}=====\n".encode() + b + b"\n=====END=====\n")
    open(out, "wb").write(b"".join(parts))
def unpack(inp, d):
    raw = open(inp, "rb").read(); i = 0; n = 0
    while i < len(raw):
        j = raw.index(b"\n", i); hdr = raw[i:j].decode(); assert hdr.startswith(H) and hdr.endswith("====="), hdr
        rel, size, sha = hdr[len(H):-5].split(" "); size = int(size)
        body = raw[j+1:j+1+size]; assert hashlib.sha256(body).hexdigest() == sha and len(body) == size, f"MISMATCH {rel}"
        assert raw[j+1+size:j+1+size+15] == b"\n=====END=====\n"; i = j+1+size+15
        p = os.path.join(d, rel); os.makedirs(os.path.dirname(p) or d, exist_ok=True); open(p, "wb").write(body); n += 1
    print("unpacked", n, "files verified")
if __name__ == "__main__":
    pack(sys.argv[2]) if sys.argv[1] == "pack" else unpack(sys.argv[2], sys.argv[3])
