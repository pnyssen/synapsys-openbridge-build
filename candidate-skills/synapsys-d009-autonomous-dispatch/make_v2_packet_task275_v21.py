"""Build the D009 v2 INBOX packet for task275 release v2.0. Offline; writes one file; sends and places nothing."""
import json, re, sys
W = "05_AI_RETURNS_HASHED/20261215_RET_GEN_claude-code-"
S = [("ss_v20_11_7_release_v2.1.sh", "24bf23ce54dceaacda4a5a407635262f3e73820cc185ade156b02095bcedf18f"),
     ("phil_mac_sign_v20_11_7_v2.1.sh", "802ee675966971701defb92c2180570543f03c886f1f046548720a743dd19713"),
     ("d009-assurance-engagement-manifest-task276-v2-1_v0.1.json", "e25743fc437dfacb241cfec4b08d0c21403bb2f643c2e9fa59d77b1d10a8a20b"),
     ("test_release_v2.1.sh.txt", "234e1ddf20e02986e8844791938081e20e7389826de051e4acfed72a1f41d1df"),
     ("test_h12_subset_v2.1.sh.txt", "205ad72acfbfa29d3b19a646280bfac6856b74ef6e5056f608f5863acffa38a8"),
     ("test_custody_v2.0.sh.txt", "0b7160e8d69f28581db63b662e0a76b9c6d12eae087706cad119c1d79ee5d064"),
     ("test_pg_digest_v2.0.sh.txt", "ece2b27e9200ec30b519b6beb6b8c04d740b8b23bff6d2c0e8664ab8e5beca7d"),
     ("test_pgvalidate_real_v2.0.sh.txt", "1bc924bf1b49edb94a3f378adf0859fba88ad939ad9b37ec8cbe00a23a01cfa1")]
pkt = {
 "id": "PKT-20261215-D009-TASK275-V21-SIGNING-ASSURANCE-001",
 "d009_route": "v2",
 "goal": "ASSURE: independent static review of task275 release script v2.1 (SUPERSEDES v2.0; v1.9 HOLD preserved); non-authorising",
 "context": "CTX-SS | WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001 (Architecture state56 sha256 d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269) | controller expected return ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767 is distinct and preserved | producer lanes: claude_code and the V20 deployment thread; reviewer is D009 on OpenAI | producer-reported results release 640, custody 70, PG digest 18, pgvalidate real 10, H12 23/23 are UNREPLAYED claims on modelled Docker | v2.1 SUPERSEDES v2.0 (f368a5ca...566ed7, not cleared; its completed-rollback defect B12 was found by the producer matrix) and keeps the v1.9 HOLD lineage | placer, runner, sitting bundle and run logs are pinned in the engagement manifest, not sources here (8-source limit) | a static source review cannot execute code and cannot clear signing | return slot is a PROPOSED name; D007 may assign a successor | the executed Codex/D009 route is the one that can clear signing",
 "expected_return": "MESH_QUEUE/RETURNS/RETURN_D009_TASK275_V21_SIGNING_ASSURANCE_20261215_v1.md",
 "sources": [{"path": (W if i else W) + n, "sha256": h} for i, (n, h) in enumerate(S)],
 "tests": [
  "B12 completed rollback: with a signed rollback of an already completed (rolled_back, verified) job, does any destructive effect (dropdb, createdb, pg_restore, volume clear/extract) repeat? Does a part-way rollback still resume exactly, is a different rollback job after a completed one refused, and is repeat install in install_started/install_done/install_failed/rolling_back refused with zero effect? Cite lines.",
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
