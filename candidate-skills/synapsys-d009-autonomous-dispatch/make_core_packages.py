"""Build the two core-shaped D009 packages (task276 v1.6, V6C). Writes JSON to argv[1] dir. No send, no secrets."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from d009_core_package import build, dumps

A = "WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001"
P = "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"
R = "05_AI_RETURNS_HASHED/"


def task276(index_sha):
    return build(A, R + A + "/STATE_CONTROL/STATE_v56.json", 56,
                 "d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269",
                 R + A + "/RETURNS/RETURN_CLAUDE_CODE_TASK276_V16_D009_EVIDENCE_INDEX_20261214_v1.md", index_sha,
                 "RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261214_V5",
                 "ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767",
                 ["Retest H6/H7, H1-H5 and the seven original findings on release v1.6 (333e83be6baf11aacf8053dce6084f571a51b4e7afc9ef3edafa82454399cf57), listed in the evidence index.",
                  "Challenge duplicate JSON keys, job-ID grammar versus manifest grammar, and empty or metadata-only backup evidence.",
                  "Signing clearance is separate from isolated native acceptance."])


def v6c():
    return build(P, R + P + "/STATE_CONTROL/STATE_v149.json", 149,
                 "8794b80fdbf9ace133b7a561dddc1f4954db875753c8a1817d450d7d4a661ec4",
                 R + P + "/CANDIDATES/RETURN_CLAUDE_CODE_R189_V6C_ISSUABILITY_CLOSURE_20261214_v1.md",
                 "6fcb3c64079864836dab241a544c1c764b79688313417e363404115ee5abbad0",
                 "RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261214_V3",
                 "RETURN_PORTAL_ACCURACY_INVARIANT_V1",
                 ["Rebuild the pinned V6C baseline independently; verify target f17a8cc20e4409d1bf54564e957fee106b4fc8ef626bf0a2c6c652357255756d and step d20750c811679211a952227f50dff4828916b91a86a89a71098fee1c21c7cd6c.",
                  "Replay the 204 new and 103 legacy checks and the original four authority failures; report executed, pass, fail, skip.",
                  "Assess continuation: worker_webhook is removed; assure self_wait or hold only the unsupported continuation scope.",
                  "Check executor, lock, claim, no-provider isolation, rollback, expiry and recovery."])


def task276_v18():
    return build(A, R + A + "/STATE_CONTROL/STATE_v56.json", 56,
                 "d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269",
                 R + A + "/RETURNS/RETURN_CLAUDE_CODE_TASK275_V18_EVIDENCE_INDEX_20261214_v1.md",
                 "3208436d76a1ec251df50d1c6c91d5181185f6e8ab32a382cb0010727d3d34ea",
                 "RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261214_V5",
                 "ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767",
                 ["Rebuild release v1.8 (d46feb841434d59e6a2d4b08ed313bf142f58ee61601178ba00090d68c9c44c9, 43453 B) from the pins in the evidence index and manifest e23b29a592978ab8e9f5b2dd664fd340ddae0f961080d3af48b0f25fbbc5b30f; run release 404, custody 59 and PG digest 12 independently and never concurrently.",
                  "Retest the eight D007 original-receipt-bound replay cases on v1.8 with v1.7 as negative control, and D009 findings H6/H7, H7a-c, F-A and F-B.",
                  "Attack receipt binding, floor lowering, duplicate keys, foreign release replay and rollback independence; state whether root-local receipt custody is acceptable.",
                  "Signing clearance is separate from native acceptance; native Docker, pg_restore and signature re-verification are not claimed by the producer."])


def release_v6():
    rel = R + P + "/CANDIDATES/ss_release_n8n_mcp_resolver_20261215_v6.sh"
    return build(P, R + P + "/STATE_CONTROL/STATE_v149.json", 149,
                 "8794b80fdbf9ace133b7a561dddc1f4954db875753c8a1817d450d7d4a661ec4",
                 rel, "2f80d0f5cbb1a7e94343e007eae828521d075121d42648ec967c0ff0b0195a97",
                 "RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261215_V1",
                 "RETURN_PORTAL_ACCURACY_INVARIANT_V1",
                 ["The evidence package is the composed release script itself (32803 B). The standalone signer, standalone rollback and place successors are NOT yet filed, and the file has had NO behavioural test. Producer claims nothing about execution.",
                  "Review the script source at the pinned hash. Execute whatever offline regression you can build independently, and report executed, pass, fail and skip counts honestly, including zero if nothing could be run.",
                  "Check signer expiry and timestamp validation, both rollback paths, prestate and release binding, expiry, recovery, no-provider isolation and any secret exposure.",
                  "Signing clearance is separate from native acceptance. Clear nothing that depends on the unfiled signer, rollback or place files; list them as missing evidence."])


def task275_v20():
    # Return slot is PROPOSED (the V20 prompt's stated default); D007 may assign a successor name.
    # The core needs an evidence path inside the work-object folder, so the index (which pins the root-level release) is the evidence package.
    rel = R + A + "/RETURNS/RETURN_CLAUDE_CODE_TASK275_V20_EVIDENCE_INDEX_20261215_v1.md"
    return build(A, R + A + "/STATE_CONTROL/STATE_v56.json", 56,
                 "d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269",
                 rel, "26d6cb024ee61b6e6535a733331980241f31bb948364fc7b1173703ba1f7599c",
                 "RETURN_D009_TASK275_V20_SIGNING_ASSURANCE_20261215_V1",
                 "ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767",
                 ["Rebuild release v2.0 (f368a5caa010321440a1672e98840639557ce5a2c18b744d7092e47110566ed7, 47525 B) from the pins in manifest 28c1901a6e4e665b9ff063e3bf3a62027db5c107ad8fc1e8286e1059ed5a38ba; run release 617, custody 70, PG digest 18 and real pgvalidate 10 independently, never custody and release concurrently.",
                  "Retest V19-1 (failed scratch drop must name the retained scratch, keep the primary failure, never say nothing changed, never drop a foreign ss_rv_* scratch, refuse a repeat) and V19-2 (digest must change on varchar widen/shrink, CHECK, UNIQUE, default and nullability, and revert); the v1.9 script is the negative control.",
                  "Check database-unavailable containment (rollback and review_open refuse before any effect; review_close completes) and keep H1-H10, D007's 8 original cases, both anchors and custody order.",
                  "Signing clearance is separate from native acceptance; native Docker/Odoo is not claimed. Report executed, pass, fail and skip counts honestly, including zero."])


def task275_v21():
    # v2.1 supersedes v2.0 (filed, not cleared); v1.9 HOLD preserved. Evidence index exists in the WO folder (filed by the V20 lane, 2319 B).
    rel = R + A + "/RETURNS/RETURN_CLAUDE_CODE_TASK275_V21_EVIDENCE_INDEX_20261215_v1.md"
    return build(A, R + A + "/STATE_CONTROL/STATE_v56.json", 56,
                 "d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269",
                 rel, "f449bb5048a00b120b7cdb94ddf39feec271fd1ab90aab0ac646375745af073e",
                 "RETURN_D009_TASK275_V21_SIGNING_ASSURANCE_20261215_V1",
                 "ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767",
                 ["Rebuild release v2.1 (24bf23ce54dceaacda4a5a407635262f3e73820cc185ade156b02095bcedf18f, 47771 B) from the pins in manifest e25743fc437dfacb241cfec4b08d0c21403bb2f643c2e9fa59d77b1d10a8a20b; v2.1 SUPERSEDES v2.0 (f368a5ca...566ed7) and differs only in the completed-rollback NOOP guard. Run release 640, custody 70, PG digest 18 and real pgvalidate 10 independently, never custody and release concurrently.",
                  "B12: a signed rollback of an already completed (rolled_back, verified) job must repeat no destructive effect (dropdb, createdb, pg_restore, volume clear/extract); a part-way rollback (rolling_back) must still resume and restore exactly; a different rollback job after a completed one must be refused; repeat install in install_started/install_done/install_failed/rolling_back must be refused with zero effect.",
                  "Keep V19-1 (retained scratch named, primary failure kept, foreign ss_rv_* never dropped, repeat refused), V19-2 (digest changes on varchar widen/shrink, CHECK, UNIQUE, default, nullability, and reverts), database-unavailable containment, H1-H10, D007's 8 original cases, both anchors and custody order; the v1.9 script is the negative control.",
                  "Signing clearance is separate from native acceptance; native Docker/Odoo is not claimed. Report executed, pass, fail and skip counts honestly, including zero."])


def release_v7():
    # Return name is PROPOSED (distinct from the unconsumed v6 name); D007 may assign a successor.
    rel = R + P + "/CANDIDATES/ss_release_n8n_mcp_resolver_20261215_v7.sh"
    return build(P, R + P + "/STATE_CONTROL/STATE_v149.json", 149,
                 "8794b80fdbf9ace133b7a561dddc1f4954db875753c8a1817d450d7d4a661ec4",
                 rel, "8c3737bd5ae6adcd9c3c2c22f7e181857d61c658f206b427910b87c6f46574e3",
                 "RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261215_V7",
                 "RETURN_PORTAL_ACCURACY_INVARIANT_V1",
                 ["Release R189-N8N-RESOLVER-20261215-V7 (33517 B) replaces everything the v6 verdicts covered; no v6 verdict carries over. Review only the changed effects: adapter v2 (bb1d61c1f2036377a5e0ccdc99d5b5e69b3c2b4b5d71fa61a65f22b7ec8f55dd) response contract, the interrupted-recovery tail and the recovery signer, and the re-pins in the placer, run script and release signer.",
                  "Retest the three Codex v6 defects: shared-budget double settlement after release and re-reserve, resolver response consistency (HELD, production_write, hold_reason), and interrupted restore_all recovery. Rebuild and replay independently; the producer figures (signer 73/73 and 71/71, recovery 40/40, adapter 17/17, admission 61/23/54/101, pytest 140/140) are unreplayed.",
                  "Check that the standalone recovery needs a separate Steward-signed, one-use, nonce-bound manifest of at most 2 hours, that the journal resumes to prestate, and that no key is created or used outside temporary test keys. Host allowed_signers must permit namespace d007-recovery.",
                  "Signing clearance is separate from native acceptance and needs the custodian VPS prestate receipt. Report executed, pass, fail and skip counts honestly, including zero."])


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "CORE_PACKAGE_TASK276_V16.json"), "w").write(dumps(task276(sys.argv[2])))
    open(os.path.join(out, "CORE_PACKAGE_TASK276_V18.json"), "w").write(dumps(task276_v18()))
    open(os.path.join(out, "CORE_PACKAGE_RELEASE_V6.json"), "w").write(dumps(release_v6()))
    open(os.path.join(out, "CORE_PACKAGE_V6C.json"), "w").write(dumps(v6c()))
    open(os.path.join(out, "CORE_PACKAGE_TASK275_V20.json"), "w").write(dumps(task275_v20()))
    open(os.path.join(out, "CORE_PACKAGE_RELEASE_V7.json"), "w").write(dumps(release_v7()))
    open(os.path.join(out, "CORE_PACKAGE_TASK275_V21.json"), "w").write(dumps(task275_v21()))
