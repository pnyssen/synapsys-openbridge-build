"""Build the D009 v2 INBOX packet for resolver release v7. Offline; writes one file; sends and places nothing."""
import json, re, sys
C = "05_AI_RETURNS_HASHED/WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001/CANDIDATES/"
S = [("RETURN_CLAUDE_CODE_R189_V7_SUCCESSOR_RELEASE_COMPOSITION_20261215_v1.md", "e5ef2c0b432be109c3615ac4d4d171170359b97e43f76c912fac5f274508e78d"),
     ("ss_release_n8n_mcp_resolver_20261215_v7.sh", "8c3737bd5ae6adcd9c3c2c22f7e181857d61c658f206b427910b87c6f46574e3"),
     ("ss_rollback_n8n_mcp_resolver_20261215_v7_recovery_v1.sh", "45e68c450b1ad2ece23d1395f18283a8fab9f62b84f380d460c4b5d133ac5baa"),
     ("d007_console_place_n8n_resolver_v7_createonly_v1.sh", "64c2ccc80898cfca04a18d1f7f7a1d8e764b8c1d8d8473a5827940724850fb36"),
     ("phil_mac_run_n8n_resolver_release_v7.sh", "4f93e80449b23c657fe4f4740dd3f4e357da9749cfce8f3cc56cba8c31e1f749"),
     ("PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_v7.sh", "0ea56791f47f01e7daf406f30d463bb31747b3b522334a195ca606e850c0e48e"),
     ("PHIL_MAC_SIGN_N8N_RESOLVER_RECOVERY_20261215_v7.sh", "6426dd5eb15605ca38c3079bc0d3f4dfad03b6ddf11989298cb8b8ac64f10907"),
     ("RETURN_CLAUDE_CODE_D007_RESIDUAL_CLOSURE_20261215_v1.md", "d1bd9bbc932f3c8b72fec542cf66278ac1d3898022b9452b6ea17beca521f1b3")]
pkt = {
 "id": "PKT-20261215-D009-RESOLVER-V7-CHANGED-EFFECTS-001",
 "d009_route": "v2",
 "goal": "ASSURE: independent static review of the changed effects in resolver release R189-N8N-RESOLVER-20261215-V7; non-authorising",
 "context": "CTX-SS | WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001 (Navigator state149 sha256 8794b80fdbf9ace133b7a561dddc1f4954db875753c8a1817d450d7d4a661ec4) | controller expected return RETURN_PORTAL_ACCURACY_INVARIANT_V1 is distinct and preserved | producer lane: runtime ports (claude_code), reviewer is D009 on OpenAI | producer-reported offline results (signer 73/73 and 71/71, recovery 40/40, adapter 17/17, admission 61/23/54/101, pytest 140/140) are UNREPLAYED | no v6 verdict carries over | a static source review cannot execute code and cannot clear signing | custodian VPS prestate receipt not yet supplied | return slot is a PROPOSED name; D007 may assign a successor | the executed Codex/D009 route is the one that can clear signing",
 "expected_return": "MESH_QUEUE/RETURNS/RETURN_D009_RESOLVER_V7_CHANGED_EFFECTS_20261215_v1.md",
 "sources": [{"path": C + n, "sha256": h} for n, h in S],
 "tests": [
  "Defect 1 shared budget: after a release and a late commit or re-reserve, can the same reservation settle twice? Does the sealed generation (RELEASED) refuse claim, reserve and commit? Cite lines in the release source, and say which of the Codex v6 reproduction steps cannot be judged without running.",
  "Defect 2 resolver response consistency: does adapter v2 (embedded in the release, hash bb1d61c1f2036377a5e0ccdc99d5b5e69b3c2b4b5d71fa61a65f22b7ec8f55dd) reject a non read_only effect_class, require READY_FOR_COMMON_GATE with a null hold_reason for EXECUTION_PROFILE_RESOLVED, and require a hold_reason for SERVICE_CONTEXT_GATE_HOLD? Is the embedded adapter the one the release pins?",
  "Defect 3 interrupted recovery: does the recovery tail need a separate Steward-signed, one-use, nonce-bound manifest of at most 7200 seconds bound to recovery_id, release id, rollback sha, backup dir, original manifest sha, host and nonce? Does the journal resume to prestate after interruption at each copy, does a failed restore exit 30 and stay resumable, and is a tampered or out-of-root backup refused with nothing written?",
  "Re-pins: do the placer, run script and release signer pin exactly the v7 release, rollback, placer and run hashes, and does the recovery signer refuse unsafe paths, never overwrite and create no keys? Is the d007-recovery namespace requirement stated for the host allowed_signers?",
  "Limits: state what this review cannot establish (no execution, no host, no native evidence, host root plus the Steward key). Report executed test counts as zero unless you actually ran something; no signing clearance can rest on a static review, and none is possible without the custodian prestate receipt."],
 "authority": "NON_AUTHORISING_ASSURANCE_ONLY",
 "protected_effect": False}
assert pkt["d009_route"] == "v2" and re.fullmatch(r"MESH_QUEUE/RETURNS/RETURN_D009_[A-Z0-9_]+(_v\d+)?\.md", pkt["expected_return"])
assert re.fullmatch(r"PKT-\d{8}-(.*-)?D009-.*", pkt["id"]) and 1 <= len(pkt["sources"]) <= 8
for s in pkt["sources"]:
    assert re.fullmatch(r"[A-Za-z0-9_/.\-]+", s["path"]) and ".." not in s["path"] and re.fullmatch(r"[0-9a-f]{64}", s["sha256"])
raw = json.dumps(pkt, indent=1)
assert raw.isascii()
open(sys.argv[1], "w", newline="").write(raw)
print(len(raw.encode()))
