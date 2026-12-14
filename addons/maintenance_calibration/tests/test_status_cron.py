# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import freeze_time

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestStatusCron(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        Equipment = cls.env['maintenance.equipment']
        cls.caliper = Equipment.create({
            'name': 'Suwmiarka', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id,
            'range_min': 0, 'range_max': 150, 'resolution': 0.01, 'technician_user_id': cls.technician_user.id,
        })
        cls.ring = Equipment.create({
            'name': 'Pierścień', 'category_id': ref('maintenance_calibration.equipment_category_master_rings').id,
            'technician_user_id': cls.technician_user.id,
        })
        cls._register(cls.caliper | cls.ring)
        (cls.caliper | cls.ring).write({
            'last_calibration_date': date(2026, 1, 10),
            'next_calibration_date': date(2027, 1, 10),
            'fitness_state': 'fit',
        })
        cls.activity_type = ref('maintenance_calibration.mail_act_calibration_due')

    def _cron(self):
        self.env['maintenance.equipment']._cron_calibration_reminders()

    def _due_activities(self, equipment):
        return self.env['mail.activity'].search([
            ('res_model', '=', 'maintenance.equipment'), ('res_id', '=', equipment.id),
            ('activity_type_id', '=', self.activity_type.id),
        ])

    def test_status_follows_the_calendar(self):
        with freeze_time('2026-11-01'):
            self._cron()
            self.assertEqual(self.caliper.metrology_status, 'valid')
        with freeze_time('2026-12-15'):
            self._cron()
            self.assertEqual(self.caliper.metrology_status, 'due_soon')
        with freeze_time('2027-01-11'):
            self._cron()
            self.assertEqual(self.caliper.metrology_status, 'overdue')

    def test_external_calibration_is_announced_earlier(self):
        with freeze_time('2026-11-20'):  # 51 days before the due date
            self._cron()
            self.assertEqual(self.caliper.metrology_status, 'valid')
            self.assertEqual(self.ring.metrology_status, 'due_soon')

    def test_overdue_is_posted_once(self):
        with freeze_time('2027-01-11'):
            self._cron()
            self._cron()
        posts = self.caliper.message_ids.filtered(lambda message: 'P-07-01' in (message.body or ''))
        self.assertEqual(len(posts), 1)

    def test_one_activity_for_the_responsible_person(self):
        with freeze_time('2026-12-15'):
            self._cron()
            self._cron()
        activity = self._due_activities(self.caliper)
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.technician_user)
        self.assertEqual(activity.date_deadline, date(2027, 1, 10))
        self.assertIn(self.caliper.registration_number, activity.summary)
        self.caliper.next_calibration_date = date(2027, 1, 5)
        with freeze_time('2026-12-16'):
            self._cron()
        self.assertEqual(self._due_activities(self.caliper).date_deadline, date(2027, 1, 5))

    def test_company_responsible_receives_unassigned_reminders(self):
        self.caliper.technician_user_id = False
        self.company.calibration_responsible_id = self.manager_user
        with freeze_time('2026-12-15'):
            self._cron()
        self.assertEqual(self._due_activities(self.caliper).user_id, self.manager_user)

    def test_approval_closes_the_due_activity(self):
        with freeze_time('2026-12-15'):
            self._cron()
        self.assertTrue(self._due_activities(self.caliper))
        instruction = self.env.ref('maintenance_calibration.instruction_is_mw_01')
        self.env['maintenance.calibration.authorization'].create({
            'employee_id': self.technician.id, 'valid_from': date(2026, 1, 1), 'exam_result': 'positive',
            'instruction_ids': [Command.set(instruction.ids)],
        }).action_approve()
        standard = self.ring
        protocol = self.env['maintenance.calibration'].with_user(self.technician_user).create({
            'equipment_id': self.caliper.id, 'date': date(2026, 12, 4), 'temperature': 20.2,
            'standard_ids': [Command.set(standard.ids)],
        })
        for line in protocol.line_ids:
            if line.line_type == 'visual':
                line.visual_ok = 'ok'
            elif line.line_type == 'measure':
                line.r1 = str(line.reference_value)
        protocol.result = 'fit'
        protocol.action_confirm()
        protocol.with_user(self.manager_user).action_approve()
        self.assertFalse(self._due_activities(self.caliper))

    def test_lead_time_setting_applies_immediately(self):
        with freeze_time('2026-11-01'):  # 70 days before the due date
            self._cron()  # the stored status was computed on the real date
            self.assertEqual(self.caliper.metrology_status, 'valid')
            self.company.calibration_lead_days_internal = 90
            self.assertEqual(self.caliper.metrology_status, 'due_soon')
