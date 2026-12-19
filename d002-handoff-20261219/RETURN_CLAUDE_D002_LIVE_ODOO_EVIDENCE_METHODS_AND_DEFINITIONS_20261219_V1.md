# RETURN_CLAUDE_D002_LIVE_ODOO_EVIDENCE_METHODS_AND_DEFINITIONS_20261219_V1 (CANDIDATE, evidence only, non-authorising)
Date 2026-12-19 ~02:10Z. Lane: Claude Code. Evidence for D002; NO rulings. The earlier R1-R14 packet (116269e7...4426) "proposal" column is a working hypothesis only. Odoo writes: none.
Access: odoo20 MCP, read-only identity, backend synapsys_v20, queried this session. Counts: synapsys.method 19, synapsys.service 49, synapsys.canon 81, synapsys.pattern 88, synapsys.verb 27, synapsys.mode 6, synapsys.mesh.registry 1.

## 1. The four unbound Services (synapsys.service, method_id false on all four)
| Service | id | lifecycle | domain | pattern_codes (v19 ids) | V20 pattern_ids | canon_ids | context_id |
|---|---|---|---|---|---|---|---|
| PPP-DI-001 | 34 | active | D001 | 90,98,112,114,117 | empty | empty | empty |
| SC-08 | 38 | active | D002 | 77,78,82,90,92,95,96,99,103,104,105,114 | empty | empty | empty |
| SM-02 | 41 | active | D010 | 114 | empty | empty | empty |
| SM-03 | 45 | active | D004 | none | empty | empty | empty |
Query: synapsys.service search_read domain [["code","in",[...four...]]] fields code,name,lifecycle,method_id,canon_ids,pattern_ids,pattern_codes,context_id,v19_id,client_outcome,verb_source,owner_name,domain_id,requires_ids,gap_count.

## 2. Live Method register (synapsys.method, all 19 records; no active-flag field exists, field is lifecycle)
active 12: D002-PTF(1), AQG(2), CCR(3), MFD(4), OHS(5), SNM(6), XOT(7), QSA(8), RULE(9), SFA(10), WRB(11), CGE(13). registered 1: SOPA(14). draft 6: NVAG(12), EAI(15), EVC(16), VCC(17), MND(18), MLA(19).
No Method record links to ids 34, 38, 41 or 45 (service_ids of every Method checked; none contains them). The Methods that have service_ids: PTF [8,12,13,14,6,1,2], AQG [7], CCR [48], MFD [4], OHS [5,44], SNM [9], XOT [33,10], QSA [11], RULE [49,37,40,42,36], SFA [39], WRB [32,3], CGE [35].
Query: synapsys.method search_read fields code,name,lifecycle,v19_id,service_ids,context_id,canon_id limit 200.

## 3. Classification per Service (a not implemented, b not registered, c not accessible, d does not exist)
Observed for all four: the Service-side Method anchor is empty and no registered Method points to the Service. That fits (b) "no Method registered AGAINST this Service". It does not distinguish (a), (d) or (c) for the underlying methodology:
- (d) cannot be asserted. I did not search the V19 source or the wider canonical library by topic for these four, and the register holds drafts (VCC value-chain completeness id 17, MLA module library id 19, NVAG id 12) whose subject overlap with PPP-DI-001/SC-08 is possible but unevidenced.
- (c) applies to Method CONTENT: synapsys.method exposes only code, name, lifecycle, relations (canon_id, supporting canon, patterns, related methods); no definition text field. Method definitions are therefore not readable for any Method through this connector. synapsys.kinematic returns HTTP 403 (no group allows it).
- Per Service: PPP-DI-001 (b observed; a/d unknown); SC-08 (b observed; a/d unknown); SM-02 (b observed; a/d unknown); SM-03 (b observed; a/d unknown; also no patterns, no client_outcome). SC-08 and SM-03 have client_outcome empty.
- Canon/Method links: only D002-RULE (canon 23), D002-SFA (canon 32), D002-WRB (canon 31) carry canon_id; other Methods canon_id false.

## 4. Definitions searched (name/label ilike; Service text only in adaptability_envelope and description)
- FPV: no record named FPV in canon, lexicon, architecture, pattern, intelligence, learning, or mesh.entry label. FPV is NAMED inside GV-GOV-004 (service id 35, lifecycle active, Method D002-CGE id 13 active): description says it "resolves separately inspectable Canonical, Intelligence and FPV outputs"; adaptability_envelope [UCGEC-1.1] says "FPV/adaptability applies at both cluster and sub-gate level... may vary route, sequencing, concurrency, question depth, provider/runtime, topology and aperture only inside current Goal Anchor, evidence, authority and authorised blast radius". That is a behavioural boundary, not a definition of what FPV observes, records or accepts.
- KDX: no hit in any of the same searches (adaptability_envelope text searched for KDX, mesh.entry label, canon/lexicon/architecture/pattern/intelligence/learning names).
- Sparsity: no hit (same scope). Eligibility: no named definition; structural eligibility exists in data: synapsys.service.eligible_verb_ids ("ruled kind") and context_kind, and synapsys.mode.verb_ids below.
- Limits: ilike on names/labels and two Service text fields only; not a full-text search of every field or of canon body text (synapsys.canon was name-searched; body text not read).

## 5. R15 / kinematic modes (synapsys.mode, 6 records, created 2026-11-22 by OdooBot)
K-1 Purpose [1]; K-3 Strategy [6,7,15]; K-4 Asset [6,7,15,25]; K-6 Offering [1,4,6,7,9,15]; K-8 Collaboration [1,4,6,7,9,15,25,26]; K-12 Platform [1,3,4,6,7,9,12,15,20,21,25,26]. Verb ids: derive=4, evidences=12, validates=25, challenge=26 (synapsys.verb, 27 records).
So live data places derive in K-6 and above and evidences in K-12 only. Whether this differs from the repo's fractal.KINEMATIC mapping is from my earlier notes (derive K-6, evidences K-12 vs repo 8 and 6); I did not re-run that comparison in this pass.
Registry: synapsys.mesh.registry count 1; synapsys.mesh.entry has no 'name' field (fields code, mx, cls, label, attrs); label search found no FPV/KDX/sparsity/eligibility.

## 6. Where the connector is the limit
synapsys.kinematic 403; Method definition text not exposed; no canon body text read; V19 source not re-queried; queries are read-only and name/label based. Any (d) "does not exist" finding needs D002/D007 export or canon body search.
