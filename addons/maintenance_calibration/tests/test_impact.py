# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestImpact(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        Equipment = cls.env['maintenance.equipment']
        cls.caliper = Equipment.create({
            'name': 'Suwmiarka', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id,
            'range_min': 0, 'range_max': 150, 'resolution': 0.01, 'employee_id': cls.holder.id,
        })
        cls.gauge_blocks = Equipment.create({
            'name': 'Płytki wzorcowe', 'category_id': ref('maintenance_calibration.equipment_category_gauge_blocks').id,
        })
        cls.tape = Equipment.create({
            'name': 'Miara', 'category_id': ref('maintenance_calibration.equipment_category_workshop').id,
        })
        cls._register(cls.caliper | cls.tape)
        cls._register(cls.gauge_blocks, supervision_category='reference')

    def _withdraw(self, equipment, reason='dropped', on_date=None):
        wizard = self.env['maintenance.equipment.withdraw.wizard'].with_user(self.technician_user).with_context(
            active_model='maintenance.equipment', active_ids=equipment.ids).create({
                'reason': reason, 'date': on_date or date(2026, 12, 5), 'description': 'Fell from the bench',
            })
        wizard.action_withdraw()

    def test_withdrawal_opens_an_impact_assessment(self):
        self._approved_protocol(self.caliper, date(2026, 6, 1))
        self._withdraw(self.caliper)
        self.assertEqual(self.caliper.fitness_state, 'unfit')
        self.assertEqual(self.caliper.metrology_status, 'withdrawn')
        self.assertEqual(self.caliper.withdrawal_date, date(2026, 12, 5))
        impact = self.caliper.impact_ids
        self.assertEqual(len(impact), 1)
        self.assertRegex(impact.name, r'^NZ/2026/\d{3}$')
        self.assertEqual((impact.reason, impact.state), ('dropped', 'open'))
        self.assertEqual((impact.period_start, impact.period_end), (date(2026, 6, 1), date(2026, 12, 5)))
        self.assertEqual(impact.holder_snapshot, 'Michał Holder')
        self.assertIn('Fell from the bench', impact.description)

    def test_failed_calibration_opens_an_impact_assessment(self):
        self._approved_protocol(self.caliper, date(2025, 12, 4))
        failed = self._approved_protocol(self.caliper, date(2026, 12, 4), result='unfit')
        failed._open_impact_assessment()
        impact = self.caliper.impact_ids
        self.assertEqual((impact.reason, impact.calibration_id), ('failed', failed))
        self.assertEqual(impact.period_start, date(2025, 12, 4))

    def test_failed_standard_lists_the_protocols_that_used_it(self):
        self._approved_protocol(self.gauge_blocks, date(2026, 1, 15))
        before = self._approved_protocol(self.caliper, date(2026, 1, 10), standards=self.gauge_blocks)
        used_1 = self._approved_protocol(self.caliper, date(2026, 3, 1), standards=self.gauge_blocks)
        used_2 = self._approved_protocol(self.caliper, date(2026, 9, 1), standards=self.gauge_blocks)
        self._withdraw(self.gauge_blocks, reason='damaged')
        impact = self.gauge_blocks.impact_ids
        self.assertEqual(impact.affected_calibration_ids, used_1 | used_2)
        self.assertNotIn(before, impact.affected_calibration_ids)

    def test_indicator_tools_have_no_impact_assessment(self):
        self._withdraw(self.tape)
        self.assertEqual(self.tape.fitness_state, 'unfit')
        self.assertFalse(self.tape.impact_ids)

    def test_impact_assessment_workflow(self):
        self._withdraw(self.caliper)
        impact = self.caliper.impact_ids.with_user(self.manager_user)
        with self.assertRaises(UserError):
            impact.action_assess()
        impact.write({'risk': 'low', 'decision': 'reinspection', 'affected_products': 'Orders 1201-1210'})
        impact.action_assess()
        self.assertEqual(impact.state, 'assessed')
        with self.assertRaises(UserError):
            impact.action_close()  # the re-inspection must be described
        impact.corrective_action = 'Batch 1205 re-measured with WW-02: conforming'
        impact.action_close()
        self.assertEqual(impact.state, 'closed')

    def test_recalibration_after_withdrawal_restores_the_equipment(self):
        self._approved_protocol(self.caliper, date(2026, 6, 1))
        self._withdraw(self.caliper, on_date=date(2026, 11, 1))
        self._approved_protocol(self.caliper, date(2026, 11, 20))
        self.assertEqual(self.caliper.fitness_state, 'fit')
        self.assertFalse(self.caliper.withdrawal_date)
