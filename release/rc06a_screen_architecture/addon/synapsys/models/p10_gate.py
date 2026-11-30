"""RC05 v2 CANDIDATE (not installed). Method gate on the Work Object, the Method and the Service.

Steward rulings 2026-11-30 (R2, R4): switched-off Methods keep their loaded lifecycle (Method 24 D002-SOPA stays 'registered';
20/26/28/29/32 stay 'draft'; loader map unchanged) and the gate blocks every Method whose lifecycle is not 'active'.
Odoo never executes a Method (synapsys.method defines no methods). The Odoo-side point where a Method is put to work is a
Work Object going live: status 'open' (gate approved) or 'at_gate' (action_request_gate).

v2 closes D009 closure return R4 (run 456687) N-a, N-b, N-c:
  N-a  a Method moved off 'active' while a live Work Object uses it        -> the lifecycle write is refused
  N-b  a Service rebound to a non-active (or no) Method while a live WO
       uses that Service without its own override                          -> the Service write is refused
  N-c  a live WO with no effective Method                                  -> refused unless its Service is declared
       Method-optional. Hub applicability rule (PKT-20261130-ARCH-RC05-CLOSURE-DELTA-001): missing/unknown REQUIRED Method
       holds execution; optional absence is allowed. V20 has no field that declares a Service Method-optional, so the
       requirement is unknown for every Service and the gate fails closed. method_requirement() is the one place a future
       ruled Service-contract field plugs in.
Refusal, not auto-hold: the gate never writes another record. To switch a Method off, hold its live Work Objects first.
N-d (dispatch recheck in n8n, B2) is a separate release and is not covered here.
"""
from odoo import api, models
from odoo.exceptions import ValidationError

LIVE_STATUSES = ('open', 'at_gate')          # installed work.py WO_STATUS / _compute_eligible
REQUIRED, OPTIONAL = 'required', 'optional'


# ---------------------------------------------------------------- pure rules (no ORM; the offline stub tests these directly)
def method_invocable(lifecycle):
    return lifecycle == 'active'              # draft, registered, empty, unknown: refused (fail closed)


def method_requirement(service):
    """REQUIRED unless the Service contract declares the Method optional. No V20 field declares that today, so this is
    REQUIRED for every Service, and for a Work Object with no Service (unknown contract counts as required)."""
    return REQUIRED


def live_refusal(status, method, service):
    """Reason text if a Work Object in this state may not be live, else None. method is the effective Method or None."""
    if status not in LIVE_STATUSES:
        return None
    if method:
        if not method_invocable(method.lifecycle):
            return 'Method %s is not active (lifecycle %s)' % (method.code, method.lifecycle or 'empty')
        return None
    if method_requirement(service) == REQUIRED:
        return 'no Method is set, and the Service contract does not declare the Method optional'
    return None


def _say(wos, why):
    names = ', '.join(str(w.code or w.id) for w in wos[:10]) + (' and %d more' % (len(wos) - 10) if len(wos) > 10 else '')
    return ValidationError('%s. Live Work Object(s) affected: %s. Hold them first, or choose an active Method.' % (why, names))


# ---------------------------------------------------------------- Odoo bindings
class SynapsysWorkObjectMethodGate(models.Model):
    _inherit = 'synapsys.work.object'

    def _effective_method(self):
        self.ensure_one()
        return self.method_id or self.service_id.method_id

    @api.constrains('method_id', 'service_id', 'status')
    def _check_method_invocable(self):
        for wo in self:
            why = live_refusal(wo.status, wo._effective_method(), wo.service_id)
            if why:
                raise ValidationError('%s. Work Object %s cannot go live; choose an active Method or keep it in draft or held.'
                                      % (why[:1].upper() + why[1:], wo.code or wo.id))


class SynapsysMethodGate(models.Model):
    _inherit = 'synapsys.method'

    @api.constrains('lifecycle')
    def _check_no_live_work_on_switch_off(self):                       # N-a
        WO = self.env['synapsys.work.object'].sudo()                   # read-only search; sees every live WO whatever the writer's rights
        for m in self:
            if method_invocable(m.lifecycle):
                continue
            live = WO.search([('status', 'in', LIVE_STATUSES), '|', ('method_id', '=', m.id),
                              '&', ('method_id', '=', False), ('service_id.method_id', '=', m.id)])
            if live:
                raise _say(live, 'Method %s cannot leave active (new lifecycle %s) while live work uses it' % (m.code, m.lifecycle or 'empty'))


class SynapsysServiceMethodGate(models.Model):
    _inherit = 'synapsys.service'

    @api.constrains('method_id')
    def _check_rebind_keeps_live_work_valid(self):                    # N-b (and N-c when unbound)
        WO = self.env['synapsys.work.object'].sudo()
        for svc in self:
            live = WO.search([('status', 'in', LIVE_STATUSES), ('service_id', '=', svc.id), ('method_id', '=', False)])
            if not live:
                continue
            why = live_refusal(live[0].status, svc.method_id, svc)
            if why:
                raise _say(live, 'Service %s cannot be bound this way: %s' % (svc.code or svc.id, why))
