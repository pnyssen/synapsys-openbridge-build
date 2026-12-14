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


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "CORE_PACKAGE_TASK276_V16.json"), "w").write(dumps(task276(sys.argv[2])))
    open(os.path.join(out, "CORE_PACKAGE_V6C.json"), "w").write(dumps(v6c()))
