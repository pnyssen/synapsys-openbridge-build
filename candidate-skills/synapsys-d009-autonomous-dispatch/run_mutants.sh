#!/bin/sh
# Mutation check: each sed breaks one control in a COPY; the suite must fail for every mutant.
set -u
cd "$(dirname "$0")" || exit 2
python3 -m pytest tests -q || { echo "BASELINE_FAILED"; exit 2; }
scratch=$(mktemp -d) || exit 2
trap 'rm -rf "$scratch"' EXIT
trap 'exit 2' HUP INT TERM
killed=0; total=0
m(){
  total=$((total+1))
  work="$scratch/$total"
  mkdir "$work" && cp -R . "$work/" || { echo "MUTATION_SETUP_FAILED $3"; exit 2; }
  (
    cd "$work" || exit 2
    cp "$1" original.source || exit 2
    sed -i "$2" "$1" || exit 2
    if cmp -s original.source "$1"; then echo "MUTATION_NOT_APPLIED $3"; exit 2; fi
    python3 -m pytest tests -q -x > result.log 2>&1
    status=$?
    case "$status" in
      1) if grep -q '^FAILED ' result.log; then exit 1; else cat result.log; exit 2; fi ;;
      0) exit 0 ;;
      *) cat result.log; exit 2 ;;
    esac
  )
  status=$?
  case "$status" in
    1) killed=$((killed+1)); echo "KILLED  $3" ;;
    0) echo "SURVIVED $3" ;;
    *) echo "MUTATION_RUN_INVALID $3"; exit 2 ;;
  esac
}
m d009_consume.py "s/why.append('NAME_MISMATCH')/pass/" name_check
m d009_consume.py "s/why.append('PRODUCER_IS_BUILDER')/pass/" builder_producer
m d009_consume.py "s/why.append('PACKET_BINDING_FAILED')/pass/" packet_binding
m d009_consume.py "s/why.append('SUBJECT_BINDING_FAILED')/pass/" subject_binding
m d009_consume.py "s/return 'COST_OVER_CAP'/return None/" cost_cap
m d009_consume.py "s/why.append('AUTHORITY_LEAKAGE')/pass/" leakage
m d009_consume.py "s/why.append('ALREADY_CONSUMED'); break/pass/" replay
m d009_consume.py "s/sig_state = 'SIGNATURE_VALID'/sig_state = 'SIGNATURE_VALID'; pass/;s/except (InvalidSignature, ValueError)/except ZeroDivisionError/" sigcheck_unreached
m d009_consume.py "s/elif sig_state == 'SIGNATURE_VALID': grade/elif True: grade/" unsigned_promoted
m d009_consume.py "s/key.get('role') != 'D009_ACCEPTOR'/False/" key_role
m d009_consume.py "s/key.get('revoked') or //" revoked
m d009_consume.py "s/why.append('STATUS_NOT_COMPLETE')/pass/" status
m d009_dispatch.py "s/if CONCLUSION.search(challenge_text): raise/if False: raise/" builder_conclusion
m d009_dispatch.py "s/if not (0 < cost_cap_usd <= COST_CEILING_USD): raise/if False: raise/" cost_cap_dispatch
m d009_dispatch.py "s/if builder\['lane'\] == 'D009': raise/if False: raise/" builder_is_d009
m d009_dispatch.py "s/if local_bytes is not None:/if local_bytes is not None and False:/" hash_check
m d009_state_binding.py "s/why.append('RETURNS_COLLAPSED')/pass/" returns_collapsed
m d009_state_binding.py "s/why.append('CONTROLLER_RETURN_MISSING')/pass/" controller_return_missing
m d009_state_binding.py "s/not in txt: why.append(nm)/not in txt: pass/" prompt_pin_consistency
m d009_state_binding.py "s/why.append('CONTROLLER_RETURN_NOT_ECHOED')/pass/" controller_not_echoed
m d009_state_binding.py "s/why.append('STATE_SHA_NOT_ECHOED')/pass/" state_sha_not_echoed
m d009_state_binding.py "s/why.append('ASSIGNMENT_RETURN_NAME_MISMATCH')/pass/" assignment_name
m d009_state_binding.py "s/if verification not in ATTEST: raise ValueError('PIN_UNVERIFIED')/pass/" pin_unverified
echo "mutants killed $killed of $total"; [ "$killed" = "$total" ]
