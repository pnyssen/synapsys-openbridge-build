from odoo import http
from odoo.http import request
from odoo.addons.synapsys import stage_pages as sp


class SynapsysStage(http.Controller):
    """Read-only Form / Flow / Evolve stage pages. Uses the caller's own environment: no sudo, no writes."""

    @http.route('/synapsys/stage/page', type='jsonrpc', auth='user')
    def stage_page(self, stage='form', depth='enable'):
        env = request.env

        def can_read(model):
            try:
                return env[model].has_access('read')
            except KeyError:
                return False
        return sp.render(sp.page_model(str(stage), str(depth), can_read))
