"""Builds the two first-target packets offline. Usage: python3 -I make_packets.py <outdir>. Writes packets only; sends nothing."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import d009_dispatch as D
H = os.path.dirname(os.path.abspath(__file__)); rd = lambda *p: open(os.path.join(H, *p), 'rb').read()
LP = 'MESH_QUEUE/KIT/LANES/'; WM = '05_AI_RETURNS_HASHED/'
prof_b = rd('fixtures', 'D009_LANE_PROFILE_v2.md'); brief_b = rd('fixtures', 'D009_CHALLENGE_BRIEF_CHG127_TASK265_NATIVE_INFRASTRUCTURE_20261212_v1.md')
prof = D.source_entry(LP + 'D009_LANE_PROFILE_v2.md', D.sha256_bytes(prof_b), local_bytes=prof_b)
core = D.source_entry(LP + 'CORE_D000_D001_D002_PROFILE_v1.md', 'edb383d21526419735b55979961bc51f06b8bf470039b0910c47cb036b3bf07a', attested_by='sp_read_bytes 2026-12-12')
v20 = D.source_entry(WM + '20261212_RET_GEN_claude-code-v20-27-verbs-x-signal-benefits-realisation_v0.1.md', '8c1e4e384baec643aba0b47d36aaac5269b6afab8f8756919aa93f984723c81e', attested_by='sp_read_bytes 2026-12-12')
brief = D.source_entry(WM + 'D009_CHALLENGE_BRIEF_CHG127_TASK265_NATIVE_INFRASTRUCTURE_20261212_v1.md', D.sha256_bytes(brief_b), local_bytes=brief_b)
B = {'lane': 'claude_code', 'provider': 'anthropic'}
jobs = [('PKT-20261212-D009-V20-27X3-001', 'D009 independent challenge of the V20 27 verbs x Signal/Benefits/Realisation candidate table', 'v20-27x3', 'V20_27X3_CHALLENGE_TEXT_v1.txt', v20, 'RETURN_D009_V20_27X3_CHALLENGE_20261212_v1.md'),
        ('PKT-20261212-D009-CHG127-BRIEF-001', 'D009 independent challenge of the CHG-2027-127 task265 native infrastructure brief', 'chg127-brief', 'CHG127_BRIEF_CHALLENGE_TEXT_v1.txt', brief, 'RETURN_D009_CHG127_TASK265_BRIEF_CHALLENGE_20261212_v1.md')]
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
for pid, goal, subj, tf, src, ret in jobs:
    pkt, raw, sha = D.build_packet(pid, goal, 'CTX-SS', subj, rd('challenges', tf).decode(), prof, core, [src], 'MESH_QUEUE/RETURNS/' + ret, B, 1.00, 8000, 'claude_code (dispatch only; not the verdict author)')
    ok, why = D.live_gate(raw); ok2, _ = D.live_gate(raw, lanes=('D001', 'D008', 'D009', 'D011'))
    open(os.path.join(out, pid + '.json'), 'w').write(raw)
    print(pid, 'sha256', sha, len(raw), 'B', '| live gate today:', ok, why, '| with D009 allowlisted:', ok2)
