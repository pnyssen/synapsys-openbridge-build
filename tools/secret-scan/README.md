# Secret scan: exact allowances, integrity check, pre-push gate

`secret-scan.yml` (gitleaks 8.21.2, every push and PR, whole history) is
unchanged and remains the mandatory scan. This folder only makes the narrow
false-positive allowances provable and stops rebases from breaking them silently.

## Why
`generic-api-key` fires on lines like
`"ir_access_csv_sha256": "<64-hex>"` (the word "access" plus a high-entropy
value). Those values are public SHA-256 pins of `security/ir.access.csv`, not
credentials. `.gitleaksignore` suppresses them by exact fingerprint
(`commit:path:rule:line`). A rebase gives the same line a new commit id, so the
old fingerprint no longer matches and CI fails (Actions runs 46501884521,
46501709916, 46501393150 on 2026-11-30).

## Rules
- Allow only exact fingerprints. Never add path, rule, key or 64-hex patterns.
- Every fingerprint in `.gitleaksignore` must have an entry in
  `integrity_allowances.json`, and vice versa.
- `verify_allowances.py` re-reads the raw bytes at that same commit and fails
  closed unless: the commit exists and itself adds the line; file and source
  blobs match; rule is `generic-api-key`; the line is exactly `"key": "<pin>"`;
  JSON has no duplicate keys; and `sha256(source at that commit) == pin`.
- `--scan` also requires the raw gitleaks findings (ignore file removed, repo
  `.gitleaks.toml` kept) to equal the allowance set exactly. Any other finding fails.

## Writer procedure (before every push, and always after a rebase)
1. Once per clone: `git config core.hooksPath tools/secret-scan/hooks`
   (needs gitleaks 8.21.2 on PATH or `GITLEAKS=/path/to/gitleaks`).
2. The `pre-push` hook runs the verifier with `--scan` on each pushed commit,
   using that commit's own `.gitleaksignore`, registry and `.gitleaks.toml`.
3. If it blocks after a rebase: run
   `python3 tools/secret-scan/verify_allowances.py --scan`, take the new
   fingerprint it reports, confirm the line is the same content pin, add an
   entry (commit, line, blobs, pin) to the registry and the fingerprint to
   `.gitleaksignore`, and re-run until PASS. Never edit `secret-scan.yml` or
   widen `.gitleaks.toml` to get green.
4. `python3 -I tools/secret-scan/test_secret_scan.py` runs the regression suite
   (planted fake credentials must be caught; integrity mismatches must fail).
