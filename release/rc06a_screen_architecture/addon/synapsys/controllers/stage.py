from odoo import http
from odoo.http import request
from odoo.addons.synapsys import scaffold_wire as sw
from odoo.addons.synapsys import stage_pages as sp

STEWARD = 'synapsys.group_synapsys_steward'


class SynapsysStage(http.Controller):
    """Read-only Form / Flow / Evolve stage pages. Caller's own environment: no sudo, no writes. Fail closed."""

    @http.route('/synapsys/stage/page', type='jsonrpc', auth='user', methods=['POST'])
    def stage_page(self, stage='form', depth='enable', view='operate'):
        env = request.env
        try:
            if not sw.actor_from_env(env)['groups']:
                return sp.render({'result': 'REFUSED', 'reason': 'NO_RECOGNISED_ROLE'})

            def can_read(model):
                return sw._can_read(env, model)

            count = None
            if env.user.has_group(STEWARD):
                # Steward only until Collaborator row scope is complete (F-5): a Collaborator never receives a cross-Context total.
                def count(model, domain):
                    try:
                        return env[model].search_count(domain)
                    except Exception:  # noqa: BLE001 - a refused or failed count shows no number, never a trace
                        return None
            return sp.render(sp.page_model(str(stage), str(depth), can_read, count, str(view)))
        except Exception:  # noqa: BLE001 - fail closed with a reason code, never a server trace to the client
            return sp.render({'result': 'REFUSED', 'reason': 'NOT_AVAILABLE'})
