CAS-RECOVERY-TX-002 independent check (offline, writes nothing to Working Memory, holds no credentials).
No state data is stored here. Download these exact files from Working Memory into one folder:
  STATE_CONTROL/CURRENT_STATE.json  (the rev 56 pointer, 1025 B, sha256 049eda7c...)
  STATE_CONTROL/STATE_v57.json      (16054 B, sha256 03c4ac52...)
  STATE_CONTROL/STATE_v56.json      (16545 B, sha256 d2de2edb...)
Run:  python3 run_tx002.py /that/folder      (needs python3 and pytest; node optional)
The last output line is OUTPUT_SHA256 over all earlier lines. Release interface: build/pointer_only_release.py (forward only, no rollback).
