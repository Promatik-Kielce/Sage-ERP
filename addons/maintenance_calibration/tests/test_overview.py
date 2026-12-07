# Part of Odoo. See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestCalibrationOverview(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        ref = cls.env.ref
        Equipment = cls.env['maintenance.equipment']
        cls.caliper = Equipment.create({'name': 'Suwmiarka', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id})
        cls.ring = Equipment.create({'name': 'Pierścień', 'category_id': ref('maintenance_calibration.equipment_category_master_rings').id})
        cls.tape = Equipment.create({'name': 'Miara', 'category_id': ref('maintenance_calibration.equipment_category_workshop').id,
                                     'employee_id': cls.holder.id})
        cls.loose = Equipment.create({'name': 'Nowa suwmiarka', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id})
        cls._register(cls.caliper | cls.ring | cls.tape)
        cls.caliper.write({'last_calibration_date': today - relativedelta(days=30), 'next_calibration_date': today + relativedelta(days=300), 'fitness_state': 'fit'})
        cls.ring.write({'last_calibration_date': today - relativedelta(days=700), 'next_calibration_date': today + relativedelta(days=10), 'fitness_state': 'fit'})
        cls.tape.write({'last_calibration_date': today - relativedelta(days=370), 'next_calibration_date': today - relativedelta(days=5), 'fitness_state': 'fit'})
        cls.scope = cls.caliper | cls.ring | cls.tape | cls.loose
        protocol = cls.env['maintenance.calibration'].create({'equipment_id': cls.caliper.id})
        protocol._write_unlocked({'state': 'confirmed', 'name': 'WW 99/26'})
        cls.caliper._open_impact_assessment('dropped')

    def _data(self, user):
        return self.env['maintenance.equipment'].with_user(user).with_context(
            overview_domain=[('id', 'in', self.scope.ids)]).get_overview_data()

    def test_calibration_block_for_calibration_users(self):
        calibration = self._data(self.reader_user)['calibration']
        statuses = {status['key']: status['count'] for status in calibration['statuses']}
        self.assertEqual(statuses['valid'], 1)
        self.assertEqual(statuses['due_soon'], 1)
        self.assertEqual(statuses['overdue'], 1)
        self.assertEqual(statuses['unregistered'], 1)
        self.assertEqual(calibration['total'], 4)
        self.assertEqual([item['id'] for item in calibration['due']], [self.tape.id, self.ring.id], "most urgent first")
        self.assertEqual(calibration['due'][0]['holder'], 'Michał Holder')
        self.assertEqual(calibration['to_approve'], 1)
        self.assertEqual(calibration['open_impacts'], 1)

    def test_no_calibration_block_without_calibration_group(self):
        user = self.env['res.users'].create({
            'name': 'IT User', 'login': 'it_overview', 'group_ids': [Command.set([self.env.ref('base.group_user').id])]})
        self.assertNotIn('calibration', self._data(user))

    def test_status_opens_the_register(self):
        Equipment = self.env['maintenance.equipment']
        action = Equipment.get_overview_action('metrology_status', 'overdue')
        self.assertEqual(action['res_model'], 'maintenance.equipment')
        self.assertEqual(Equipment.search(action['domain']) & self.scope, self.tape)

    def test_protocol_and_impact_shortcuts(self):
        Equipment = self.env['maintenance.equipment']
        self.assertEqual(Equipment.get_overview_action('calibration_to_approve')['context'], {'search_default_to_approve': 1})
        self.assertEqual(Equipment.get_overview_action('calibration_impacts')['res_model'], 'maintenance.calibration.impact')
