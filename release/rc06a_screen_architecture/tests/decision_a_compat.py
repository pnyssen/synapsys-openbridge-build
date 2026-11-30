"""Steward decisions A and C (2026-11-30), expressed so the earlier tests keep pinning their own golden files byte for byte (same pattern as
rc06h_compat). The renderer now (1) labels presentation depth Summary / Detail / Evidence instead of Enable / Enhance / Enrich, (2) says
"Not yet evidenced" where a part has no source instead of "None recorded", and (3) puts an evidence-derived P/B/V letter before each claim in the
Evidence trust table, with a one-line legend under the table. The model adds depth_label and depth_default, and ppv / ppv_words per Evidence row. The Kinematic stage keeps its
Enable / Enhance / Enrich names. undo_a() reverses exactly these and nothing else; any other difference still fails the golden comparison.
Record-screen stage clamping is NOT reversible here: a test that pinned a stage clamp is rewritten, not wrapped."""
import re

OLD_NOTE = {'enable': 'Enable: what this is, and what to do next. Switch Depth to Enhance for what it is made of and connects to, Enrich for trust and what is open.',
            'enhance': 'Enhance: what it is made of, and what it connects to.',
            'enrich': 'Enrich: why to trust it, and what is still open.'}
NEW_NOTE = {'enable': 'Summary: what this is, and what to do next. Switch Depth to Detail for what it is made of and connects to, Evidence for trust and what is open.',
            'enhance': 'Detail: what it is made of, and what it connects to.',
            'enrich': 'Evidence: why to trust it, and what is still open.'}
LABELS = (("Summary", "Enable"), ("Detail", "Enhance"), ("Evidence", "Enrich"))
PPV_DIV = re.compile(r'<span class="tg" data-ppv="[PBV]" title="[^"]*">[PBV]</span> ')
PPV_LEGEND = re.compile(r'<p class="sb" data-slot-note="ppv">[^<]*</p>')
# Decision C, cycle 2: a registered status word is drawn as its register icon (status_register.py). The span carries the word in data-status,
# so the plain pill it replaced is rebuilt exactly: class, then the escaped word.
STATUS_ICON = re.compile(r'<span class="tg st((?: [a-z]+)?)" data-status="([^"]*)"[^>]*><span class="material-symbols-outlined" aria-hidden="true">[a-z_]+</span>(?: [^<]*)?</span>')


def undo_status(h):
    return STATUS_ICON.sub(lambda mo: '<span class="tg%s">%s</span>' % (mo.group(1), mo.group(2)), h)


def undo_a(h):
    h = undo_status(PPV_LEGEND.sub('', PPV_DIV.sub('', h)))
    for d in OLD_NOTE:
        h = h.replace(NEW_NOTE[d], OLD_NOTE[d])
    for new, old in LABELS:
        h = h.replace('Depth: %s<' % new, 'Depth: %s<' % old)
        h = h.replace('>%s</button>' % new, '>%s</button>' % old)
        h = h.replace('Your role limits the depth to %s.' % new, 'Your role limits the depth to %s.' % old)
    return h.replace('Not yet evidenced', 'None recorded')


def undo_a_model(o):
    """A copy of the screen model without the keys decisions A and C added."""
    if not isinstance(o, dict):
        return o
    o = dict(o)
    o.pop('depth_label', None)
    o.pop('depth_default', None)
    if isinstance(o.get('enrich'), dict):
        en = dict(o['enrich'])
        en['rows'] = [{k: v for k, v in r.items() if k not in ('ppv', 'ppv_words')} for r in en.get('rows') or []]
        o['enrich'] = en
    return o
