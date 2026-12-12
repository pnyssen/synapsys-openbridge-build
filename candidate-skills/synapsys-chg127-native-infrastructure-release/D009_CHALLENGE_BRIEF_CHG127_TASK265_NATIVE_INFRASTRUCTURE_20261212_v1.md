# D009 independent challenge brief — CHG-2027-127 / task265 native infrastructure release (CANDIDATE)
2026-12-12 | CTX-SS | Author lane: Claude Code (builder, not assurer). Not a verdict, not a release, no authority conferred.
Scope under challenge: D007_CHG127_TASK265_ZERO_SPEND_INFRASTRUCTURE_RELEASE_SCOPE_20261212_v1.md, SHA-256 ec05a6e9b4267ac83bdc1f2f8fb3dd0b983c74ddd2a3cca2f52b87e6fe285e3f (7898 B, byte-verified 2026-12-12).
Candidate artefacts: repo pnyssen/synapsys-openbridge-build, branch claude/project-thread-j4l7el, folder candidate-skills/synapsys-chg127-native-infrastructure-release (release_binding.json, check_binding.py, compose.isolated.yml, check_compose.py, tests). Native engine under it: PR78 head 3dbe9f3b694f42a11305d20626082b8450302d57 (unchanged, tests not repeated).
## Challenge these, independently
1. Does the binding checker (check_binding.py) wrongly allow signing? Try: fields with value set but state PROPOSED/CITED; null with state OBSERVED.
2. Does check_compose.py miss an isolation escape (extra_hosts, devices, pid/ipc host, sysctls, cap_add, tmpfs mounting host paths, named volume that is a bind via driver_opts, external networks/volumes)?
3. Are the proposed specimen caps and abort thresholds (binding fields specimen_caps_proposed, abort_thresholds_proposed) safe against the observed 7-day host envelope: CPU hourly max 21.4%, mem used max 3.874 GiB of 8, disk used max 48.8 GiB of 100, no throttling (Hostinger metrics, VPS 1536619)? Swap and prod latency are NOT observed.
4. Does the scope's A/B/C sequence allow any production write, restart, credential change or provider call? Check R2/R3 second-reader independence and that CR1452's 24 Nov approval (design/build only) plus GPC-6 is actually resolved by D007 before signing.
5. Are single-flight, M3 lease, writer exclusion and independent watchdog genuinely testable on the target as stated?
## Evidence to request from D007 before your verdict
Installed gate/release/credential IDs on host; unused project name; image digests; exact backup/restore/load script bytes+hashes; fence prestate; swap and prod latency baseline; window/expiry.
## Verdict format
PASS / PASS_WITH_CONDITIONS / FAIL with per-item findings, and the SHA-256 of your own return. D009 holds the acceptance key (Steward ruling 2026-12-12).
