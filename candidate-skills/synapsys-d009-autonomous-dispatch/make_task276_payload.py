"""Builds the state-bound D009 dispatch payload for the V20.11.7 v1.5 pin (offline; sends nothing). Pins are connector-attested 2026-12-14."""
import json, sys, os, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import d009_state_binding as B
WO = '05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/'
FA, RB = 'CONNECTOR_ATTESTED:sp_finalize_upload', 'CONNECTOR_ATTESTED:sp_read_bytes'
CAND = '134adb64c480a143bdc0c3bd69eea3852805a510e77f449de218ab34e86f7369'
EVID = '4c19b83e65a120e1d6ccf69b70b86b732195edfaa2066d99ca6a129d28d3cb98'
PROMPT = ('Independent task276 assurance of the V20.11.7 isolated deployment successor v1.5. Exact candidate: '
          '05_AI_RETURNS_HASHED/20261214_RET_GEN_claude-code-ss_v20_11_7_release_v1.5.sh, 36660 bytes, SHA-256 ' + CAND + '. '
          'Read the successor return at the evidence path (SHA-256 ' + EVID + '), which lists all 11 files with hashes. '
          'Consume your own V4 verdict (defects H6 and H7). Independently retest H6 (same-job verified replay) and H7 (job journal validity), '
          'the earlier H1 to H5 and the seven original findings, rerunning your own fixtures on this exact pin where you can; the producer reports '
          'your setholder-verified fixture will now be refused as contradictory evidence, so state what you observe. '
          'Return a verdict whose first lines carry FINAL_POSITION, SIGNING_CLEARANCE and RELEASE_SCRIPT_SHA256 for this exact pin, and echo '
          'controller_expected_return and state_sha256 as separate lines. Signing clearance for the bounded first native run is distinct from native acceptance. '
          'Non-authorising; no host action, signing, credential or state mutation.')
p = B.build(work_object_id='WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001', context='CTX-SS', state_revision=56,
    state_pin=B.pin(WO + 'STATE_CONTROL/STATE_v56.json', 16545, 'd2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269', FA),
    assignment_id='PKT-20261213-ARCH-D009-FOUNDATION-ASSURANCE-DELIVERY-001', odoo_task=276,
    assignment_manifest_pin=B.pin(WO + 'RETURNS/RETURN_NAVIGATOR_PARALLEL_OUTCOME_DELIVERY_MANIFEST_20261213_v1.json', 11098,
        'd7ba5471509f65bed3a5aeed26a848d6318c62bfb19f6999f0e1795671a49040', RB),
    controller_expected_return='ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767',
    assignment_expected_return='RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261213_v1.md',
    candidate_pin=B.pin('05_AI_RETURNS_HASHED/20261214_RET_GEN_claude-code-ss_v20_11_7_release_v1.5.sh', 36660, CAND, FA),
    evidence_pin=B.pin('05_AI_RETURNS_HASHED/20261214_RET_GEN_claude-code-task275-v1-5-h6-h7-successor-return_v1.0.md', 4895, EVID, RB),
    prompt=PROMPT, builder_lane='claude_code', builder_provider='anthropic')
p['_note'] = ('Non-authorising dispatch body, not sent. Supersedes the v1.4 payload 73078ae0... (candidate 62406972..., third return name). '
              'Odoo task 276, assignment id and CHG-2026-767 are Steward-relayed, not re-read by claude_code. Sending needs the D007 webhook inbound header auth (claude_code lane holds none).')
out = json.dumps(p, indent=2, ensure_ascii=True) + '\n'
open(sys.argv[1], 'w').write(out)
print(len(out.encode()), hashlib.sha256(out.encode()).hexdigest(), B.validate({k: v for k, v in p.items() if k != '_note'}))
