"""Offline dispatch population map (read-only, no writes).

Classes follow the H1 oracle: MATCHED, IDENTITY_AMBIGUOUS, NO_MATCHING_RETURN,
PARTIAL_ROUTING_RECORD_ONLY. A row is MATCHED only when exactly one candidate
return exists AND it carries a closing verdict that is not HOLD/PARTIAL.
Mapping never implies the dispatch row is 'returned': that is a Worker write.
"""
import re

CLOSING = re.compile(r'^\s*(?:#+\s*)?(?:final[ _]position|final\s+verdict|verdict|status)\s*[:=]\s*(\w+)', re.I | re.M)


def verdict(text):
    m = CLOSING.findall(text or '')
    return m[-1].upper() if m else None


def classify(row, candidates, texts=None):
    """row: {id,status,x_return_ref}; candidates: list of return paths for that row."""
    texts = texts or {}
    if row.get('x_return_ref'):
        return 'ALREADY_LINKED', None
    if row.get('status') != 'routed':
        return 'NOT_ROUTED', None
    if not candidates:
        return 'NO_MATCHING_RETURN', None
    if len(candidates) > 1:
        return 'IDENTITY_AMBIGUOUS', None
    v = verdict(texts.get(candidates[0]))
    if v not in ('PASS', 'ACCEPT', 'ACCEPTED'):
        return 'PARTIAL_ROUTING_RECORD_ONLY', v
    return 'MATCHED', v


def population_map(rows, cand_by_id, texts=None):
    out = []
    for r in rows:
        cls, v = classify(r, cand_by_id.get(r['id'], []), texts)
        out.append({'id': r['id'], 'class': cls, 'verdict': v,
                    'candidates': list(cand_by_id.get(r['id'], []))})
    return out


def successor(pmap):
    """Successor selection: lowest id needing a human/owner action, never a write."""
    order = ['IDENTITY_AMBIGUOUS', 'PARTIAL_ROUTING_RECORD_ONLY', 'NO_MATCHING_RETURN', 'MATCHED']
    for cls in order:
        ids = sorted(p['id'] for p in pmap if p['class'] == cls)
        if ids:
            return cls, ids[0]
    return None, None
