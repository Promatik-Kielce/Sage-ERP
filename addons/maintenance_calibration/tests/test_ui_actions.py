# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestUiActions(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.caliper = cls.env['maintenance.equipment'].create({
            'name': 'Suwmiarka', 'category_id': cls.env.ref('maintenance_calibration.equipment_category_calipers').id,
            'range_min': 0, 'range_max': 150, 'resolution': 0.01})
        cls._register(cls.caliper)

    def test_calibrate_opens_the_open_draft_or_creates_one(self):
        action = self.caliper.with_user(self.technician_user).action_calibrate()
        protocol = self.env['maintenance.calibration'].browse(action['res_id'])
        self.assertEqual(protocol.equipment_id, self.caliper)
        self.assertEqual(protocol.state, 'draft')
        again = self.caliper.with_user(self.technician_user).action_calibrate()
        self.assertEqual(again['res_id'], protocol.id)

    def test_smart_buttons(self):
        self.env['maintenance.calibration'].create({'equipment_id': self.caliper.id})
        self.assertEqual(self.caliper.calibration_count, 1)
        action = self.caliper.action_open_calibrations()
        self.assertEqual(self.env['maintenance.calibration'].search(action['domain']).equipment_id, self.caliper)

    def test_reason_wizard_rejects_and_revokes(self):
        protocol = self._approved_protocol(self.caliper, date(2026, 12, 1))
        wizard = self.env['maintenance.calibration.reason.wizard'].with_user(self.manager_user).with_context(
            active_model='maintenance.calibration', active_ids=protocol.ids).create({
                'action': 'revoke', 'reason': 'Wrong standard'})
        action = wizard.action_apply()
        self.assertEqual(protocol.state, 'revoked')
        new_draft = self.env['maintenance.calibration'].browse(action['res_id'])
        self.assertEqual((new_draft.equipment_id, new_draft.state), (self.caliper, 'draft'))
        self.assertIn('Wrong standard', protocol.message_ids[0].body)

    def test_settings_write_the_company(self):
        settings = self.env['res.config.settings'].create({
            'calibration_lead_days_internal': 21, 'calibration_default_place': 'Laboratorium',
        })
        settings.execute()
        self.assertEqual(self.company.calibration_lead_days_internal, 21)
        self.assertEqual(self.company.calibration_default_place, 'Laboratorium')

    def test_views_load(self):
        for model, view_types in [
            ('maintenance.equipment', ['form', 'list', 'kanban', 'search', 'calendar']),
            ('maintenance.calibration', ['form', 'list', 'search']),
            ('maintenance.calibration.instruction', ['form', 'list']),
            ('maintenance.calibration.authorization', ['form', 'list', 'search']),
            ('maintenance.calibration.impact', ['form', 'list', 'search']),
        ]:
            self.env[model].get_views([(False, view_type) for view_type in view_types])
        register = self.env.ref('maintenance_calibration.action_metrology_register')
        self.assertIn('calendar', register.view_mode)
        search_arch = self.env['maintenance.equipment'].get_views(
            [(register.search_view_id.id, 'search')])['views']['search']['arch']
        self.assertIn('metrology_status', search_arch)
