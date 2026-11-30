"""One shared status register (Steward decision C, 2026-11-30; screen review decisions 17 and 18, SCREEN_REVIEW_DECISIONS_20261130_v5.md).

Decision 17 (approved, "Proceed" 10:33): status is shown as an ICON that is the same at every level of Odoo and the data model. Colour is
never the only cue. At the Summary depth the icon stands alone (colour as a second cue; the status word is the accessible name and the
hover/tap title). At Detail and Evidence the icon is followed by the word.
Decision 18 (DRAFT, no row-level approval): the icon and colour of each row below. The rows are data, not code: change them here only.
Icon names are Material Symbols ligatures, checked against Odoo's master icon list, NOT against the Hostinger V20 build (UNVERIFIED live).
A status word that is not in the register is shown as its word, unchanged: nothing is guessed. P/B/V evidence letters are separate
(ruled 2026-11-30) and never pass through this register.
"""

REGISTER_STATE = "DRAFT"  # decision 18 rows have no row-level approval
COLOURS = {"grey": "#52606d", "amber": "#a15c07", "green": "#1e7b34", "red": "#b42318", "dark blue": "#1d3a6e", "blue": "#2563c9"}

# status word (as written, any case) -> (Material Symbols icon, colour name). Decision 18, row for row.
REGISTER = {
    "draft": ("edit", "grey"),
    "pending review": ("schedule", "amber"),
    "active": ("check_circle", "green"),
    "established": ("verified", "green"),
    "suspended": ("pause_circle", "red"),
    "hold": ("block", "red"),
    "ruled": ("lock", "dark blue"),
    "candidate": ("radio_button_unchecked", "grey"),
    "proposal": ("flag", "blue"),
    "unsourced": ("help", "amber"),
    "not yet evidenced": ("hourglass_empty", "grey"),
}
NOT_IN_BUNDLE = ("pending", "task_alt", "adjust", "edit_note")  # decision 18: absent from Odoo's bundled set; never used here


def key(word):
    return " ".join(str(word or "").replace("_", " ").split()).lower()


def lookup(word):
    """(icon, colour hex, display word) for a registered status word, else None."""
    hit = REGISTER.get(key(word))
    if not hit:
        return None
    icon, colour = hit
    return icon, COLOURS[colour], str(word).strip()


def check_register():
    """Problems with the register itself (empty list when sound). Used by the offline tests."""
    out = []
    icons = [i for i, _ in REGISTER.values()]
    if len(set(icons)) != len(icons):
        out.append("two statuses share one icon shape")
    for w, (i, c) in REGISTER.items():
        if c not in COLOURS:
            out.append("%s: unknown colour %s" % (w, c))
        if i in NOT_IN_BUNDLE:
            out.append("%s: icon %s is not in the bundled set" % (w, i))
        if c == "red" and w not in ("suspended", "hold"):
            out.append("%s: red is reserved for stopped states" % w)
    return out
