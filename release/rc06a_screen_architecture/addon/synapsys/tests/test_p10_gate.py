"""RC05 v2 CANDIDATE Odoo tests (U9). Not run here (no Odoo). Run on the restored Hostinger copy only (ruling R1).
The 9 v1 methods are kept unchanged; v2 adds tests for D009 run 456687 R4 N-a, N-b, N-c and the explicit cases it listed.
v2.1: test_no_invoke_entry_point_on_method excludes framework-provided names (S1c U9 found action_archive/action_unarchive)."""
from odoo import models
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install', 'p10')
class TestMethodGate(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        M = cls.env['synapsys.method']
        cls.draft = M.create({'code': 'T-GATE-DRAFT', 'name': 'd', 'lifecycle': 'draft', 'v19_id': 9020})
        cls.reg = M.create({'code': 'T-GATE-REG', 'name': 'r', 'lifecycle': 'registered', 'v19_id': 9024})
        cls.on = M.create({'code': 'T-GATE-ON', 'name': 'a', 'lifecycle': 'active', 'v19_id': 9001})
        cls.svc_off = cls.env['synapsys.service'].create({'code': 'T-SVC-OFF', 'name': 's', 'method_id': cls.draft.id})
        cls.WO = cls.env['synapsys.work.object']

    def test_catalogue_link_still_allowed(self):
        self.assertEqual(self.svc_off.method_id, self.draft)

    def test_draft_wo_may_hold_non_active_method(self):
        self.assertTrue(self.WO.create({'name': 'd', 'method_id': self.reg.id}))

    def test_wo_override_draft_refused(self):
        with self.assertRaises(ValidationError):
            self.WO.create({'name': 'o', 'status': 'open', 'method_id': self.draft.id})

    def test_wo_override_registered_refused(self):           # Method 24 case: stays registered, still blocked
        with self.assertRaises(ValidationError):
            self.WO.create({'name': 'r', 'status': 'open', 'method_id': self.reg.id})

    def test_selector_via_service_refused(self):
        with self.assertRaises(ValidationError):
            self.WO.create({'name': 's', 'status': 'open', 'service_id': self.svc_off.id})

    def test_active_override_wins(self):
        wo = self.WO.create({'name': 'a', 'status': 'open', 'service_id': self.svc_off.id, 'method_id': self.on.id})
        self.assertEqual(wo.status, 'open')

    def test_request_gate_transition_refused(self):
        wo = self.WO.create({'name': 'g', 'method_id': self.reg.id})
        with self.assertRaises(ValidationError):
            wo.action_request_gate()

    def test_rpc_write_refused(self):
        wo = self.WO.create({'name': 'w', 'method_id': self.on.id, 'status': 'open'})
        with self.assertRaises(ValidationError):
            wo.write({'method_id': self.draft.id})

    def test_no_invoke_entry_point_on_method(self):          # inventory: no SynapSys code adds a Method execution path
        # v2.1 (S1c U9, 2026-11-30): Odoo 20 BaseModel gives every model generic names such as action_archive / action_unarchive.
        # Those are framework record actions, not Method execution; only names the framework does not already provide count.
        framework = set(dir(models.BaseModel)) | set(dir(type(self.env['base'])))
        names = [n for n in dir(type(self.env['synapsys.method']))
                 if n.startswith(('action_', 'run', 'invoke', 'execute')) and n not in framework]
        self.assertEqual(names, [], 'a Method entry point appeared; route it through method_invocable')


    # ---------------------------------------------------------------- v2 additions (D009 run 456687, R4)
    _n = [9100]

    def _active(self, code):
        self._n[0] += 1                                               # distinct v19_id per fixture Method
        return self.env['synapsys.method'].create({'code': code, 'name': code, 'lifecycle': 'active', 'v19_id': self._n[0]})

    def test_na_switch_off_method_used_by_live_override_refused(self):
        m = self._active('T-NA-1')
        self.WO.create({'name': 'na1', 'status': 'open', 'method_id': m.id})
        for lc in ('draft', 'registered'):
            with self.assertRaises(ValidationError):
                m.write({'lifecycle': lc})
        self.assertEqual(m.lifecycle, 'active')

    def test_na_switch_off_method_used_via_service_refused(self):
        m = self._active('T-NA-22')
        svc = self.env['synapsys.service'].create({'code': 'T-SVC-NA', 'name': 's', 'method_id': m.id})
        self.WO.create({'name': 'na2', 'status': 'at_gate', 'service_id': svc.id})
        with self.assertRaises(ValidationError):
            m.write({'lifecycle': 'draft'})

    def test_na_switch_off_allowed_once_live_work_is_held(self):
        m = self._active('T-NA-333')
        wo = self.WO.create({'name': 'na3', 'status': 'open', 'method_id': m.id})
        wo.write({'status': 'held'})
        m.write({'lifecycle': 'draft'})
        self.assertEqual(m.lifecycle, 'draft')

    def test_na_override_elsewhere_does_not_block_switch_off(self):   # WO uses its own active override, not the Service Method
        m, other = self._active('T-NA-4444'), self._active('T-NA-55555')
        svc = self.env['synapsys.service'].create({'code': 'T-SVC-NA4', 'name': 's', 'method_id': m.id})
        self.WO.create({'name': 'na4', 'status': 'open', 'service_id': svc.id, 'method_id': other.id})
        m.write({'lifecycle': 'draft'})
        self.assertEqual(m.lifecycle, 'draft')

    def test_nb_rebind_service_to_non_active_method_refused(self):
        m = self._active('T-NB-1')
        svc = self.env['synapsys.service'].create({'code': 'T-SVC-NB', 'name': 's', 'method_id': m.id})
        self.WO.create({'name': 'nb1', 'status': 'open', 'service_id': svc.id})
        for target in (self.draft, self.reg):
            with self.assertRaises(ValidationError):
                svc.write({'method_id': target.id})
        self.assertEqual(svc.method_id, m)

    def test_nb_unbind_service_method_refused(self):                  # becomes a missing required Method (N-c)
        m = self._active('T-NB-22')
        svc = self.env['synapsys.service'].create({'code': 'T-SVC-NB2', 'name': 's', 'method_id': m.id})
        self.WO.create({'name': 'nb2', 'status': 'open', 'service_id': svc.id})
        with self.assertRaises(ValidationError):
            svc.write({'method_id': False})

    def test_nb_rebind_to_active_allowed_and_override_shields(self):
        m, m2 = self._active('T-NB-333'), self._active('T-NB-4444')
        svc = self.env['synapsys.service'].create({'code': 'T-SVC-NB3', 'name': 's', 'method_id': m.id})
        self.WO.create({'name': 'nb3', 'status': 'open', 'service_id': svc.id})
        svc.write({'method_id': m2.id})
        self.assertEqual(svc.method_id, m2)
        svc2 = self.env['synapsys.service'].create({'code': 'T-SVC-NB4', 'name': 's', 'method_id': m.id})
        self.WO.create({'name': 'nb4', 'status': 'open', 'service_id': svc2.id, 'method_id': m2.id})
        svc2.write({'method_id': self.draft.id})                      # only WOs without their own override depend on the binding
        self.assertEqual(svc2.method_id, self.draft)

    def test_nc_live_wo_without_any_method_refused(self):
        bare = self.env['synapsys.service'].create({'code': 'T-SVC-NC', 'name': 's'})
        with self.assertRaises(ValidationError):
            self.WO.create({'name': 'nc1', 'status': 'open', 'service_id': bare.id})
        with self.assertRaises(ValidationError):
            self.WO.create({'name': 'nc2', 'status': 'at_gate'})
        self.assertTrue(self.WO.create({'name': 'nc3', 'service_id': bare.id}))   # draft may stay without a Method

    def test_nc_sb02_shape_is_not_executable(self):                   # SB-02 id 5 shape: no Method, no Context, not plug-in ready
        sb = self.env['synapsys.service'].create({'code': 'T-SVC-SB02', 'name': 's', 'plug_in_ready': False})
        self.assertFalse(sb.method_id); self.assertFalse(sb.context_id)
        wo = self.WO.create({'name': 'sb02', 'service_id': sb.id})
        with self.assertRaises(ValidationError):
            wo.action_request_gate()

    def test_held_and_done_may_hold_any_method(self):
        for st in ('held', 'done'):
            self.assertTrue(self.WO.create({'name': st, 'status': st, 'method_id': self.reg.id}))
