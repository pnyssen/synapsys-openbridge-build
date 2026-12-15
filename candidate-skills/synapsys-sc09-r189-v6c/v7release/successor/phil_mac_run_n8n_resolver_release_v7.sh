#!/bin/bash
# Run on Phil's Mac after the VPS says READY. Invokes the signed release through the restricted executor and saves the output.
set -u -o pipefail
# CANDIDATE: do not use without exact independent review and scoped release.
OUT=~/Downloads/n8n_resolver_release_output_$(date -u +%Y%m%dT%H%M%SZ).txt
ssh -i ~/.ssh/synapsys_executor d007exec@187.77.134.11 "RUN R189-N8N-RESOLVER-20261215-V7 ss_release_n8n_mcp_resolver_20261215_v7.sh 8c3737bd5ae6adcd9c3c2c22f7e181857d61c658f206b427910b87c6f46574e3" 2>&1 | tee "$OUT"
rc=${PIPESTATUS[0]}
echo "exit code: $rc  saved: $OUT"
exit "$rc"
