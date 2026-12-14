# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestCalibrationFlow(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.lab = cls.env['res.partner'].create({'name': 'Laboratorium Oberon'})
        Equipment = cls.env['maintenance.equipment']
        ref = cls.env.ref
        # Reference standard with a valid external certificate (as imported from the paper register).
        cls.gauge_blocks = Equipment.create({
            'name': 'Zestaw płytek wzorcowych kl. 0', 'category_id': ref('maintenance_calibration.equipment_category_gauge_blocks').id,
        })
        cls._register(cls.gauge_blocks, supervision_category='reference', calibration_method='external', calibration_interval=24)
        cls.gauge_blocks.write({
            'last_calibration_date': cls.today - relativedelta(months=3),
            'next_calibration_date': cls.today + relativedelta(months=21),
            'last_certificate_ref': 'WS/1216/2026/12',
            'fitness_state': 'fit',
        })
        cls.calipers_instruction = ref('maintenance_calibration.instruction_is_mw_01')
        cls.calipers_instruction.standard_ids = cls.gauge_blocks
        cls.caliper = Equipment.create({
            'name': 'Suwmiarka cyfrowa', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id,
            'range_min': 0, 'range_max': 150, 'resolution': 0.01, 'employee_id': cls.holder.id,
        })
        cls._register(cls.caliper)
        cls.ring = Equipment.create({
            'name': 'Pierścień wzorcowy 20', 'category_id': ref('maintenance_calibration.equipment_category_master_rings').id,
            'nominal_size': 20, 'external_lab_id': cls.lab.id,
        })
        cls._register(cls.ring)
        cls.authorization = cls.env['maintenance.calibration.authorization'].create({
            'employee_id': cls.technician.id,
            'valid_from': cls.today - relativedelta(years=1),
            'instruction_ids': [Command.set(cls.calipers_instruction.ids)],
            'exam_result': 'positive',
        })
        cls.authorization.action_approve()

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------

    def _filled_protocol(self, equipment=None, user=None, **values):
        """ Protocol created by ``user`` with every reading within limits. """
        user = user or self.technician_user
        protocol = self.env['maintenance.calibration'].with_user(user).create(dict({
            'equipment_id': (equipment or self.caliper).id,
            'date': self.today - relativedelta(days=3),
            'temperature': 20.4,
        }, **values))
        for line in protocol.line_ids:
            if line.line_type == 'visual':
                line.visual_ok = 'ok'
            elif line.line_type == 'measure':
                line.r1 = ('%.3f' % (line.reference_value + 0.005)).replace('.', ',')
        protocol.result = protocol.suggested_result
        return protocol

    def _approve(self, protocol, user=None):
        protocol.with_user(user or self.manager_user).action_approve()

    # ------------------------------------------------------------
    # Confirm
    # ------------------------------------------------------------

    def test_confirm_numbers_protocol_and_keeps_snapshots(self):
        protocol = self._filled_protocol(date=date(2026, 12, 4))
        self.assertEqual(protocol.performer_id, self.technician)
        protocol.action_confirm()
        self.assertEqual(protocol.state, 'confirmed')
        self.assertRegex(protocol.name, r'^WW \d{2}/26$')
        self.assertEqual((protocol.instruction_code, protocol.instruction_revision), ('IS-MW-01', '1'))
        self.assertEqual(protocol.authorization_id, self.authorization)
        self.assertIn('WS/1216/2026/12', protocol.standards_snapshot)
        self.assertIn(self.gauge_blocks.registration_number, protocol.standards_snapshot)

    def test_protocol_numbers_restart_every_year(self):
        december = self._filled_protocol(date=date(2026, 12, 31))
        january = self._filled_protocol(date=date(2027, 1, 2))
        self.gauge_blocks.write({'last_calibration_date': date(2026, 9, 15), 'next_calibration_date': date(2028, 9, 15)})
        december.action_confirm()
        january.action_confirm()
        self.assertTrue(december.name.endswith('/26'))
        self.assertEqual(january.name, 'WW 01/27')

    def test_confirm_requires_authorization(self):
        protocol = self._filled_protocol(performer_id=self.holder.id)
        with self.assertRaisesRegex(UserError, 'F-07-02'):
            protocol.action_confirm()

    def test_confirm_requires_valid_standards(self):
        protocol = self._filled_protocol()
        self.gauge_blocks.next_calibration_date = protocol.date - relativedelta(days=1)
        with self.assertRaisesRegex(UserError, self.gauge_blocks.registration_number):
            protocol.action_confirm()
        self.gauge_blocks.write({'next_calibration_date': self.today + relativedelta(months=6), 'fitness_state': 'unfit'})
        with self.assertRaises(UserError):
            protocol.action_confirm()

    def test_confirm_requires_complete_lines(self):
        protocol = self._filled_protocol()
        protocol.line_ids.filtered(lambda line: line.line_type == 'measure')[0].r1 = False
        with self.assertRaises(UserError):
            protocol.action_confirm()

    def test_confirm_requires_result_and_restriction_note(self):
        protocol = self._filled_protocol()
        protocol.result = False
        with self.assertRaises(UserError):
            protocol.action_confirm()
        protocol.result = 'restricted'
        with self.assertRaises(UserError):
            protocol.action_confirm()
        protocol.restriction_note = 'Only up to 100 mm'
        protocol.action_confirm()
        self.assertEqual(protocol.state, 'confirmed')

    def test_fit_result_cannot_contradict_failed_points(self):
        protocol = self._filled_protocol()
        protocol.line_ids.filtered(lambda line: line.line_type == 'measure')[-1].r1 = '150,05'
        self.assertEqual(protocol.suggested_result, 'unfit')
        protocol.result = 'fit'
        with self.assertRaises(UserError):
            protocol.action_confirm()
        protocol.result = 'unfit'
        protocol.action_confirm()

    def test_confirm_checks_environment(self):
        protocol = self._filled_protocol(temperature=23.0)
        with self.assertRaisesRegex(UserError, '20'):
            protocol.action_confirm()
        protocol.temperature = 0.0
        with self.assertRaises(UserError):
            protocol.action_confirm()

    # ------------------------------------------------------------
    # Approve, reject, revoke, cancel
    # ------------------------------------------------------------

    def test_manager_approves_and_equipment_is_updated(self):
        protocol = self._filled_protocol()
        protocol.action_confirm()
        self._approve(protocol)
        self.assertEqual(protocol.state, 'approved')
        self.assertEqual(protocol.approver_id, self.manager_user)
        self.assertEqual(self.caliper.last_calibration_date, protocol.date)
        self.assertEqual(self.caliper.next_calibration_date, protocol.date + relativedelta(months=12))
        self.assertEqual(self.caliper.last_certificate_ref, protocol.name)
        self.assertEqual(self.caliper.fitness_state, 'fit')
        self.assertEqual(self.caliper.metrology_status, 'valid')

    def test_technician_cannot_approve(self):
        protocol = self._filled_protocol()
        protocol.action_confirm()
        with self.assertRaises(UserError):
            self._approve(protocol, self.technician_user)

    def test_performer_cannot_approve_own_protocol(self):
        self.authorization.copy({'employee_id': self.manager.id}).action_approve()
        protocol = self._filled_protocol(user=self.manager_user)
        protocol.action_confirm()
        with self.assertRaises(UserError):
            self._approve(protocol)
        self.company.calibration_allow_self_approval = True
        self._approve(protocol)
        self.assertTrue(protocol.self_approved)

    def test_approved_protocol_is_locked(self):
        protocol = self._filled_protocol()
        protocol.action_confirm()
        with self.assertRaises(UserError):
            protocol.line_ids[0].visual_ok = 'nok'
        self._approve(protocol)
        with self.assertRaises(UserError):
            protocol.temperature = 21.0
        with self.assertRaises(UserError):
            protocol.unlink()

    def test_reject_returns_to_draft_and_keeps_number(self):
        protocol = self._filled_protocol()
        protocol.action_confirm()
        number = protocol.name
        protocol.with_user(self.manager_user).action_reject('Temperature not stabilized')
        self.assertEqual(protocol.state, 'draft')
        protocol.temperature = 20.1
        protocol.action_confirm()
        self.assertEqual(protocol.name, number)

    def test_revoke_restores_previous_protocol_and_opens_new_draft(self):
        first = self._filled_protocol(date=self.today - relativedelta(days=40))
        first.action_confirm()
        self._approve(first)
        second = self._filled_protocol(date=self.today - relativedelta(days=2))
        second.action_confirm()
        self._approve(second)
        self.assertEqual(self.caliper.last_calibration_date, second.date)
        new_draft = second.with_user(self.manager_user).action_revoke('Wrong gauge block used')
        self.assertEqual(second.state, 'revoked')
        self.assertEqual(self.caliper.last_calibration_date, first.date)
        self.assertEqual(new_draft.state, 'draft')
        self.assertEqual(new_draft.equipment_id, self.caliper)
        self.assertTrue(new_draft.line_ids)

    def test_unfit_approval_withdraws_equipment(self):
        protocol = self._filled_protocol()
        protocol.line_ids.filtered(lambda line: line.line_type == 'measure')[-1].r1 = '150,05'
        protocol.result = 'unfit'
        protocol.action_confirm()
        self._approve(protocol)
        self.assertEqual(self.caliper.fitness_state, 'unfit')
        self.assertEqual(self.caliper.metrology_status, 'withdrawn')

    def test_delete_rules(self):
        draft = self._filled_protocol()
        draft.unlink()
        protocol = self._filled_protocol()
        protocol.action_confirm()
        protocol.with_user(self.manager_user).action_reject('typo')
        with self.assertRaises(UserError):
            protocol.unlink()  # numbered: keep it, cancel it instead
        protocol.action_cancel()
        self.assertEqual(protocol.state, 'cancelled')
        with self.assertRaises(UserError):
            self.caliper.unlink()

    # ------------------------------------------------------------
    # External calibration and indicator check
    # ------------------------------------------------------------

    def test_external_calibration_flow(self):
        protocol = self.env['maintenance.calibration'].with_user(self.technician_user).create({'equipment_id': self.ring.id})
        self.assertEqual(protocol.calibration_type, 'external')
        self.assertEqual(protocol.lab_partner_id, self.lab)
        protocol.action_send_to_lab()
        self.assertEqual(protocol.state, 'at_lab')
        self.assertEqual(self.ring.metrology_status, 'at_lab')
        protocol.result = 'fit'
        with self.assertRaises(UserError):
            protocol.action_confirm()  # no certificate yet
        protocol.write({
            'date': self.today - relativedelta(days=1),
            'certificate_number': 'WS/1216/2026/9',
            'certificate_file': base64.b64encode(b'%PDF-1.4 certificate'),
            'certificate_filename': 'certificate.pdf',
            'certified_value': 19.993,
        })
        protocol.action_confirm()
        self.assertEqual(protocol.name, 'WS/1216/2026/9')
        with self.assertRaises(UserError):
            self._approve(protocol)  # certificate not reviewed
        protocol.with_user(self.manager_user).certificate_accepted = True
        self._approve(protocol)
        self.assertAlmostEqual(self.ring.certified_value, 19.993)
        self.assertEqual(self.ring.next_calibration_date, protocol.date + relativedelta(months=24))
        self.assertEqual(self.ring.metrology_status, 'valid')

    def test_standard_at_the_lab_cannot_be_used(self):
        self.ring.write({
            'last_calibration_date': self.today - relativedelta(months=3),
            'next_calibration_date': self.today + relativedelta(months=21), 'fitness_state': 'fit',
        })
        self.env['maintenance.calibration'].create({'equipment_id': self.ring.id}).action_send_to_lab()
        protocol = self._filled_protocol(standard_ids=[Command.set((self.gauge_blocks | self.ring).ids)])
        with self.assertRaisesRegex(UserError, self.ring.registration_number):
            protocol.action_confirm()

    def test_indicator_check_is_single_step(self):
        tape = self.env['maintenance.equipment'].create({
            'name': 'Miara 3 m', 'category_id': self.env.ref('maintenance_calibration.equipment_category_workshop').id})
        self._register(tape)
        protocol = self._filled_protocol(equipment=tape, temperature=0.0)
        self.assertEqual(protocol.calibration_type, 'check')
        protocol.action_confirm()
        self.assertEqual(protocol.state, 'approved')
        self.assertRegex(protocol.name, r'^WS \d{2}/\d{2}$')
        self.assertEqual(tape.metrology_status, 'valid')

    # ------------------------------------------------------------
    # Paper protocol
    # ------------------------------------------------------------

    SCAN = base64.b64encode(b'%PDF-1.4 scanned paper protocol')

    def _paper_protocol(self, **values):
        """ Protocol filled in by hand and uploaded as a scan: no readings, no conditions typed. """
        return self.env['maintenance.calibration'].with_user(self.technician_user).create(dict({
            'equipment_id': self.caliper.id,
            'date': self.today - relativedelta(days=2),
            'paper_protocol': True,
            'paper_file': self.SCAN,
            'paper_filename': 'skan.pdf',
            'paper_verdict': 'approved',
        }, **values))

    def _scan_attachment(self, protocol):
        return self.env['ir.attachment'].search([
            ('res_model', '=', 'maintenance.calibration'), ('res_id', '=', protocol.id), ('res_field', '=', 'paper_file')])

    def test_paper_verdict_sets_the_result(self):
        protocol = self._paper_protocol()
        self.assertEqual(protocol.result, 'fit')
        protocol.paper_verdict = 'not_approved'
        self.assertEqual(protocol.result, 'unfit')
        protocol.result = 'fit'
        self.assertEqual(protocol.paper_verdict, 'approved')
        protocol.result = 'restricted'
        self.assertFalse(protocol.paper_verdict)

    def test_paper_verdict_does_not_change_a_typed_protocol(self):
        protocol = self._filled_protocol()
        protocol.write({'result': 'restricted', 'restriction_note': 'Only up to 100 mm', 'paper_verdict': False})
        self.assertEqual(protocol.result, 'restricted')

    def test_paper_protocol_needs_the_scan_and_a_verdict(self):
        protocol = self._paper_protocol(paper_file=False, paper_verdict=False)
        with self.assertRaisesRegex(UserError, 'scan'):
            protocol.action_confirm()
        protocol.paper_file = self.SCAN
        with self.assertRaises(UserError):
            protocol.action_confirm()  # no verdict yet
        protocol.result = 'restricted'
        protocol.restriction_note = 'Only up to 100 mm'
        with self.assertRaises(UserError):
            protocol.action_confirm()  # a paper protocol is approved or not, never restricted
        protocol.paper_verdict = 'approved'
        protocol.action_confirm()
        self.assertEqual(protocol.state, 'confirmed')

    def test_approved_paper_protocol_updates_the_register(self):
        protocol = self._paper_protocol()
        self.assertTrue(protocol.line_ids)
        self.assertEqual(protocol.suggested_result, 'incomplete')
        self.assertFalse(protocol.temperature)
        protocol.action_confirm()
        self.assertRegex(protocol.name, r'^WW \d{2}/\d{2}$')
        self.assertEqual(protocol.authorization_id, self.authorization)
        self._approve(protocol)
        self.assertEqual(protocol.state, 'approved')
        self.assertEqual(self.caliper.last_calibration_date, protocol.date)
        self.assertEqual(self.caliper.next_calibration_date, protocol.date + relativedelta(months=12))
        self.assertEqual(self.caliper.fitness_state, 'fit')

    def test_not_approved_paper_protocol_withdraws_equipment(self):
        protocol = self._paper_protocol(paper_verdict='not_approved')
        protocol.action_confirm()
        self._approve(protocol)
        self.assertEqual(protocol.result, 'unfit')
        self.assertEqual(self.caliper.metrology_status, 'withdrawn')
        self.assertTrue(protocol.impact_id)

    def test_paper_protocol_still_needs_authorization_and_valid_standards(self):
        with self.assertRaisesRegex(UserError, 'F-07-02'):
            self._paper_protocol(performer_id=self.holder.id).action_confirm()
        protocol = self._paper_protocol()
        self.gauge_blocks.next_calibration_date = protocol.date - relativedelta(days=1)
        with self.assertRaisesRegex(UserError, self.gauge_blocks.registration_number):
            protocol.action_confirm()

    def test_paper_scan_is_kept_once_confirmed(self):
        draft = self._paper_protocol()
        self._scan_attachment(draft).unlink()  # a draft can still change its scan
        protocol = self._paper_protocol()
        protocol.action_confirm()
        with self.assertRaises(UserError):
            protocol.paper_file = base64.b64encode(b'another scan')
        with self.assertRaises(UserError):
            self._scan_attachment(protocol).unlink()
        protocol.with_user(self.manager_user).action_reject('wrong page scanned')
        protocol.paper_file = base64.b64encode(b'the right page')

    def test_external_calibration_cannot_be_a_paper_protocol(self):
        with self.assertRaises(ValidationError):
            self.env['maintenance.calibration'].create({'equipment_id': self.ring.id, 'paper_protocol': True})
