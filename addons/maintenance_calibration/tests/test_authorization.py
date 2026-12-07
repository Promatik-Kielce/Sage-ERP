# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestAuthorization(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.calipers_instruction = cls.env.ref('maintenance_calibration.instruction_is_mw_01')
        cls.micrometers_instruction = cls.env.ref('maintenance_calibration.instruction_is_mw_02')

    def _authorization(self, **values):
        return self.env['maintenance.calibration.authorization'].create(dict({
            'employee_id': self.technician.id,
            'trainer_id': self.manager.id,
            'training_date': date(2026, 11, 20),
            'valid_from': date(2026, 12, 1),
            'instruction_ids': [Command.set(self.calipers_instruction.ids)],
            'exam_result': 'positive',
        }, **values))

    def _authorized(self, instruction, on_date):
        return self.env['maintenance.calibration.authorization']._is_authorized(self.technician, instruction, on_date)

    def test_number_and_snapshot(self):
        self.technician.job_title = 'Operator CNC'
        authorization = self._authorization(training_date=date(2026, 11, 20))
        self.assertRegex(authorization.name, r'^UP/2026/\d{3}$')
        self.assertEqual(authorization.job_title, 'Operator CNC')

    def test_only_active_authorizations_count(self):
        authorization = self._authorization()
        self.assertFalse(self._authorized(self.calipers_instruction, date(2026, 12, 4)), "draft does not count")
        authorization.with_user(self.manager_user).action_approve()
        self.assertEqual(authorization.state, 'active')
        self.assertEqual(authorization.approved_by_id, self.manager_user)
        self.assertTrue(self._authorized(self.calipers_instruction, date(2026, 12, 4)))

    def test_scope_and_validity_window(self):
        self._authorization().action_approve()
        self.assertFalse(self._authorized(self.micrometers_instruction, date(2026, 12, 4)), "not in scope")
        self.assertFalse(self._authorized(self.calipers_instruction, date(2026, 11, 30)), "before valid_from")

    def test_revocation_applies_from_its_date(self):
        authorization = self._authorization()
        authorization.action_approve()
        authorization.write({'revoked_date': date(2027, 3, 1), 'revocation_reason': 'Change of position'})
        authorization.action_revoke()
        self.assertEqual(authorization.state, 'revoked')
        self.assertTrue(self._authorized(self.calipers_instruction, date(2027, 2, 28)), "protocols before revocation stay valid")
        self.assertFalse(self._authorized(self.calipers_instruction, date(2027, 3, 1)))

    def test_approval_needs_positive_exam_and_scope(self):
        with self.assertRaises(UserError):
            self._authorization(exam_result='negative').action_approve()
        with self.assertRaises(UserError):
            self._authorization(instruction_ids=[Command.clear()]).action_approve()

    def test_only_managers_approve(self):
        with self.assertRaises(UserError):
            self._authorization().with_user(self.technician_user).action_approve()
