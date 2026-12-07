# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestPlanWizard(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        Equipment = cls.env['maintenance.equipment']
        cls.caliper = Equipment.create({
            'name': 'Suwmiarka', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id,
            'range_min': 0, 'range_max': 150, 'resolution': 0.01})
        cls.ring = Equipment.create({
            'name': 'Pierścień', 'category_id': ref('maintenance_calibration.equipment_category_master_rings').id})
        cls.tape = Equipment.create({
            'name': 'Miara', 'category_id': ref('maintenance_calibration.equipment_category_workshop').id})
        cls._register(cls.caliper | cls.ring | cls.tape)

    def _plan(self, equipment, **values):
        return self.env['maintenance.calibration.plan.wizard'].with_user(self.technician_user).with_context(
            active_model='maintenance.equipment', active_ids=equipment.ids).create(values)

    def test_session_creates_one_draft_per_item(self):
        wizard = self._plan(self.caliper | self.ring | self.tape, date=date(2026, 12, 10))
        self.assertEqual(wizard.performer_id, self.technician)
        self.assertTrue(wizard.batch_ref)
        action = wizard.action_plan()
        protocols = self.env['maintenance.calibration'].search(action['domain'])
        self.assertEqual(len(protocols), 3)
        self.assertEqual(set(protocols.mapped('batch_ref')), {wizard.batch_ref})
        self.assertEqual(set(protocols.mapped('date')), {date(2026, 12, 10)})
        by_equipment = {protocol.equipment_id: protocol for protocol in protocols}
        self.assertEqual(by_equipment[self.caliper].calibration_type, 'internal')
        self.assertTrue(by_equipment[self.caliper].line_ids)
        self.assertEqual(by_equipment[self.ring].calibration_type, 'external')
        self.assertEqual(by_equipment[self.tape].calibration_type, 'check')

    def test_unregistered_items_are_refused(self):
        loose = self.env['maintenance.equipment'].create({
            'name': 'Nowa suwmiarka', 'category_id': self.env.ref('maintenance_calibration.equipment_category_calipers').id})
        with self.assertRaises(UserError):
            self._plan(self.caliper | loose).action_plan()

    def test_items_with_an_open_protocol_are_skipped(self):
        existing = self.env['maintenance.calibration'].create({'equipment_id': self.caliper.id})
        action = self._plan(self.caliper | self.tape).action_plan()
        protocols = self.env['maintenance.calibration'].search(action['domain'])
        self.assertEqual(protocols.equipment_id, self.caliper | self.tape)
        self.assertIn(existing, protocols, "the open draft is reused rather than duplicated")
