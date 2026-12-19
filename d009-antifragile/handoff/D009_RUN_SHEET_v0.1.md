# D009 independent run sheet (CANDIDATE). Nothing here installs or releases anything.
Purpose: independently execute the transport candidate and the original-incident regression in D009's own environment. Do not run the producer harness as a substitute.
Obtain (any route that preserves bytes; verify before use):
- Candidate source: repo pnyssen/synapsys-openbridge-build, branch claude/project-thread-u0cmkp, directory d009-antifragile (pin the commit named in the filed return).
- Pinned input files A, B, C, E (sizes and SHA-256 in brief_addendum_E_20261217.md and the filed return 4e5900e9...).
Run, from outside the extracted directory, in an empty working directory:
1. python3 -I d009-antifragile/tests/test_contract_binding.py
2. python3 -I d009-antifragile/tests/test_wiring.py
3. python3 -I d009-antifragile/tests/test_incident_regression.py   (needs network + authenticated gh; or LIVE=0 FETCHED=<dir of A,B,C,E verified copies>)
4. python3 -I d009-antifragile/measure.py                          (live only)
5. sh d009-antifragile/rollback_rehearsal.sh <local clone> ac24786 <last candidate commit>
Expected: 11/11 wiring pass, 7 or more contract-binding pass, 8/8 regression, ROLLBACK_OK. Record raw output, not a summary.
Independent challenges to attempt (report each result): (a) mutate sha check, atomic rename, auth skip, run cap in a copy and confirm tests fail; (b) feed a packet with a lying sources[].sha256; (c) corrupt a materialised file mid-run; (d) deny the first route and confirm no Steward transfer is requested; (e) confirm no write outside the throwaway directories.
Return: RETURN_D009_TRANSPORT_CANDIDATE_<date>_v1.md to MESH_QUEUE/RETURNS (or 05_AI_RETURNS_HASHED) with verdict PASS / FAIL / HOLD per challenge, commit and file hashes, and what you could not retrieve. If a file cannot be retrieved, try the next route before reporting a hold.
