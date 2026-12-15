"""Build the D009 v2 INBOX packet for task275 release v2.0. Offline; writes one file; sends and places nothing."""
import json, re, sys
W = "05_AI_RETURNS_HASHED/20261215_RET_GEN_claude-code-"
S = [("ss_v20_11_7_release_v2.0.sh", "f368a5caa010321440a1672e98840639557ce5a2c18b744d7092e47110566ed7"),
     ("phil_mac_sign_v20_11_7_v2.0.sh", "ac25cf8f7105cace8b943f6fdb09a96cbd600791bd1ac3073c864b0cea5bfc65"),
     ("d007_console_place_v20_11_7_v2.0.sh", "b95fabf91e5242283df4bd61aeb7fd8eab7255155e5691fc177e354ced2e8f16"),
     ("d009-assurance-engagement-manifest-task276-v2-0_v0.1.json", "28c1901a6e4e665b9ff063e3bf3a62027db5c107ad8fc1e8286e1059ed5a38ba"),
     ("test_release_v2.0.sh.txt", "af783a997a133ea2e25f2417e5c505221037c05020a9a7e3314787f910619c61"),
     ("test_custody_v2.0.sh.txt", "0b7160e8d69f28581db63b662e0a76b9c6d12eae087706cad119c1d79ee5d064"),
     ("test_pg_digest_v2.0.sh.txt", "ece2b27e9200ec30b519b6beb6b8c04d740b8b23bff6d2c0e8664ab8e5beca7d"),
     ("test_pgvalidate_real_v2.0.sh.txt", "1bc924bf1b49edb94a3f378adf0859fba88ad939ad9b37ec8cbe00a23a01cfa1")]
pkt = {
 "id": "PKT-20261215-D009-TASK275-V20-SIGNING-ASSURANCE-001",
 "d009_route": "v2",
 "goal": "ASSURE: independent static review of task275 release script v2.0 (successor to the v1.9 HOLD); non-authorising",
 "context": "CTX-SS | WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001 (Architecture state56 sha256 d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269) | controller expected return ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767 is distinct and preserved | producer lanes: claude_code and the V20 deployment thread; reviewer is D009 on OpenAI | producer-reported results release 617, custody 70, PG digest 18, pgvalidate real 10, mutation 8 are UNREPLAYED claims on modelled Docker | a static source review cannot execute code and cannot clear signing | return slot is a PROPOSED name; D007 may assign a successor | the executed Codex/D009 route is the one that can clear signing",
 "expected_return": "MESH_QUEUE/RETURNS/RETURN_D009_TASK275_V20_SIGNING_ASSURANCE_20261215_v1.md",
 "sources": [{"path": (W if i else W) + n, "sha256": h} for i, (n, h) in enumerate(S)],
 "tests": [
  "V19-1 scratch cleanup: when the scratch database drop fails (restore fails plus drop fails, digest query fails plus drop fails, clean restore but drop fails) does the message say the scratch is RETAINED and name it, keep the primary failure, leave target data unchanged and never claim nothing changed? Is a repeat refused while the scratch exists, and is a foreign or pre-existing ss_rv_* scratch never dropped? Is a retained-scratch refusal enough after a kill during restore or digest? Cite lines.",
  "V19-2 digest coverage: do varchar widen and shrink, CHECK add, UNIQUE add and default or nullability change all change the schema digest, and does a revert restore it? Does the v1.9 digest logic fail the same cases (negative control)?",
  "Database-unavailable containment: do rollback and review_open refuse before any effect when the database cannot start or answer, and does review_close complete without it?",
  "Inherited checks: do D007's 8 original cases, H1 to H10, both anchors (receipt and backup) and the custody order (rollback and review_open signed after install, 4th argument) still hold on the evidence in the test scripts? What can host root plus the Steward key still forge?",
  "Limits: state what this review cannot establish (no execution, modelled Docker, no native Odoo, non-public schemas, roles, extensions and large objects uncovered). Report executed test counts as zero unless you actually ran something; no signing clearance can rest on a static review."],
 "authority": "NON_AUTHORISING_ASSURANCE_ONLY",
 "protected_effect": False}
pkt["sources"] = [{"path": W + n, "sha256": h} for n, h in S]
assert pkt["d009_route"] == "v2" and re.fullmatch(r"MESH_QUEUE/RETURNS/RETURN_D009_[A-Z0-9_]+(_v\d+)?\.md", pkt["expected_return"])
assert re.fullmatch(r"PKT-\d{8}-(.*-)?D009-.*", pkt["id"]) and 1 <= len(pkt["sources"]) <= 8
for s in pkt["sources"]:
    assert re.fullmatch(r"[A-Za-z0-9_/.\-]+", s["path"]) and ".." not in s["path"] and re.fullmatch(r"[0-9a-f]{64}", s["sha256"])
raw = json.dumps(pkt, indent=1)
assert raw.isascii()
open(sys.argv[1], "w", newline="").write(raw)
print(len(raw.encode()))
