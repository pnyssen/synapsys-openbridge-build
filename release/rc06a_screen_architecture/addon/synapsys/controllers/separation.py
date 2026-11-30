import ast

from odoo import http
from odoo.http import request
from odoo.addons.synapsys import scaffold_wire as sw
from odoo.addons.synapsys import screen_render as sr
from odoo.addons.synapsys import separation as sep


class SynapsysArchNoun(http.Controller):
    """Read-only design page for one noun under Architecture (Phil, 2026-11-30 15:04Z). Caller's own environment: no elevation, no writes.
    Same order as the bound-menu route: recognised role, binding, real read right on the native model, then the anchor (the noun's Architecture
    menu must open this client action naming this screen id), and only then the content. A refusal is a reason code only."""

    @http.route('/synapsys/arch/noun', type='jsonrpc', auth='user', methods=['POST'])
    def arch_noun(self, screen_id='', depth='enable'):
        env = request.env
        try:
            if depth not in ('enable', 'enhance', 'enrich'):
                return sw._refused('DEPTH_NOT_SUPPORTED')
            screen_id = str(screen_id)
            if screen_id not in sep.NOUNS:
                return sw._refused('UNKNOWN_SCREEN')
            if not sw.actor_from_env(env)['groups']:
                return sw._refused('NO_RECOGNISED_ROLE')
            rows, _by_action, _by_menu = sw.bindings()
            b = next((r for r in rows if r.get('screen_id') == screen_id), None)
            if not b or not sw._can_read(env, b['native']['model']):
                return sw._refused('NO_READ_RIGHT' if b else 'MENU_NOT_BOUND')
            menu = env.ref(sep.NOUNS[screen_id][0], raise_if_not_found=False)
            act = menu and menu.action
            if not act or act._name != 'ir.actions.client' or act.tag != sep.ARCH_TAG:
                return sw._refused('ANCHOR_MISMATCH')
            try:
                ctx = ast.literal_eval(act.context or '{}')
            except (ValueError, SyntaxError):
                return sw._refused('ANCHOR_MISMATCH')
            if not isinstance(ctx, dict) or ctx.get(sep.CTX_KEY) != screen_id:
                return sw._refused('ANCHOR_MISMATCH')
            decl = sw.declarations()[0][screen_id]
            out = sw._project(env, decl, depth, '', need_evidence=depth != 'enable' or bool(decl.get('peers')))
            if out.get('result') != 'OK' or out.get('screen') != screen_id:
                return sw._refused(out.get('reason', 'NOT_AVAILABLE'))
            html = sep.design_only(sr.render_menu_page(out, b['binding_status']), screen_id)
            if not html:
                return sw._refused('NOT_AVAILABLE')
            return {'result': 'OK', 'screen_id': screen_id, 'depth': out.get('depth_effective'), 'html': html, 'writes': 0}
        except Exception:  # noqa: BLE001 - fail closed
            return sw._refused('NOT_AVAILABLE')
