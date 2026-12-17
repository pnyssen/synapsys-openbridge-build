"""Performance evidence over EXISTING V20 Work Run / Work Return fields only.

Native fields used: Run checked_out_at/checked_in_at/state/readback_ok/regression_ok/
regression_applicable; Return due_at/received_at/consumed_at/confirmed_at/state/
evidence_class/correction_ids. NOT native (named gaps, never invented):
actual cost, operator touches, rework hours. Rework is counted from corrections
and repeat runs only.
"""
from datetime import datetime

NATIVE_GAPS = ('actual_cost', 'operator_touches', 'rework_effort')


def _t(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def run_metrics(runs):
    secs, ok, n = [], 0, 0
    for r in runs:
        a, b = _t(r.get('checked_out_at')), _t(r.get('checked_in_at'))
        n += 1
        if a and b:
            secs.append((b - a).total_seconds())
        good = (r.get('readback_ok') is True
                and (r.get('regression_ok') is True or not r.get('regression_applicable', True)))
        ok += 1 if good else 0
    return {'runs': n, 'timed_runs': len(secs), 'elapsed_s': sum(secs) if secs else None,
            'reliability': (ok / n) if n else None}


def return_metrics(rets):
    n = len(rets)
    consumed = [r for r in rets if r.get('consumed_at')]
    # accepted only with an independent confirmation AND a non-unverified evidence class
    accepted = [r for r in rets if r.get('confirmed_at') and r.get('confirmed_by')
                and r.get('evidence_class') not in (None, 'typed_unverified')]
    late = [r for r in rets if r.get('due_at') and r.get('received_at') and _t(r['received_at']) > _t(r['due_at'])]
    corr = sum(len(r.get('correction_ids') or []) for r in rets)
    return {'returns': n, 'consumed': len(consumed), 'accepted': len(accepted),
            'late': len(late), 'corrections': corr}


def evidence(runs, rets, aud_cost=None, touches=None):
    rm, tm = run_metrics(runs), return_metrics(rets)
    gaps = []
    if aud_cost is None:
        gaps.append('actual_cost')
    if touches is None:
        gaps.append('operator_touches')
    gaps.append('rework_effort')  # never native
    per_cost = (tm['accepted'] / aud_cost) if aud_cost else None
    # rule: report ratios only at n>=3 accepted (standing measurement rule)
    ratio_ok = tm['accepted'] >= 3
    return {**rm, **tm, 'operator_touches': touches, 'accepted_per_aud': per_cost if ratio_ok else None,
            'ratio_suppressed_n_lt_3': not ratio_ok, 'gaps': gaps}
