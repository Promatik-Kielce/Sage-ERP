# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
from datetime import date
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestReports(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        today = fields.Date.today()
        Equipment = cls.env['maintenance.equipment']
        cls.gauge_blocks = Equipment.create({
            'name': 'Zestaw płytek wzorcowych', 'category_id': ref('maintenance_calibration.equipment_category_gauge_blocks').id})
        cls._register(cls.gauge_blocks, supervision_category='reference')
        cls.gauge_blocks.write({
            'last_calibration_date': today - relativedelta(months=2), 'next_calibration_date': today + relativedelta(months=22),
            'last_certificate_ref': 'WS/1216/2026/12', 'fitness_state': 'fit',
        })
        cls.caliper = Equipment.create({
            'name': 'Suwmiarka cyfrowa', 'category_id': ref('maintenance_calibration.equipment_category_calipers').id,
            'manufacturer': 'INSIZE', 'model': '1108-150', 'serial_no': 'SN-RPT-1',
            'range_min': 0, 'range_max': 150, 'resolution': 0.01, 'employee_id': cls.holder.id,
        })
        cls._register(cls.caliper)
        instruction = ref('maintenance_calibration.instruction_is_mw_01')
        instruction.standard_ids = cls.gauge_blocks
        cls.authorization = cls.env['maintenance.calibration.authorization'].create({
            'employee_id': cls.technician.id, 'trainer_id': cls.manager.id, 'valid_from': today - relativedelta(years=1),
            'instruction_ids': [Command.set(instruction.ids)], 'exam_result': 'positive',
        })
        cls.authorization.action_approve()
        cls.protocol = cls.env['maintenance.calibration'].with_user(cls.technician_user).create({
            'equipment_id': cls.caliper.id, 'date': today - relativedelta(days=1), 'temperature': 20.3,
        })
        for line in cls.protocol.line_ids:
            if line.line_type == 'visual':
                line.visual_ok = 'ok'
            elif line.line_type == 'measure':
                line.r1 = ('%.3f' % (line.reference_value + 0.004)).replace('.', ',')
        cls.protocol.result = 'fit'
        cls.protocol.action_confirm()
        cls.protocol.with_user(cls.manager_user).action_approve()

    def _html(self, report_xmlid, records):
        html, _format = self.env['ir.actions.report']._render_qweb_html(report_xmlid, records.ids)
        return html.decode()

    def _label(self, model, field, value):
        """ A selection label as printed: in the language of the calibration documents. """
        records = self.env[model].with_context(lang=self.company._get_calibration_report_lang())
        return dict(records._fields[field]._description_selection(records.env))[value]

    def test_protocol(self):
        html = self._html('maintenance_calibration.action_report_calibration_protocol', self.protocol)
        for expected in (self.protocol.name, self.caliper.registration_number, 'SN-RPT-1', 'IS-MW-01',
                         self.gauge_blocks.registration_number, 'WS/1216/2026/12', 'Michał Holder',
                         'Daniel Calibrator', 'Calib Manager', '150,004', 'F-07-03'):
            self.assertIn(expected, html)
        self.assertIn('o_calibration_verdict_selected', html)

    def test_protocol_prints_results_table(self):
        self.assertIn('o_calibration_results', self._html('maintenance_calibration.action_report_calibration_protocol', self.protocol))

    def test_paper_protocol_points_to_its_scan(self):
        protocol = self.env['maintenance.calibration'].with_user(self.technician_user).create({
            'equipment_id': self.caliper.id, 'paper_protocol': True, 'paper_verdict': 'approved',
            'paper_file': base64.b64encode(b'%PDF-1.4 scan'), 'paper_filename': 'skan-suwmiarki.pdf',
        })
        protocol.action_confirm()
        html = self._html('maintenance_calibration.action_report_calibration_protocol', protocol)
        self.assertIn('o_calibration_paper_note', html)
        self.assertIn('skan-suwmiarki.pdf', html)
        self.assertNotIn('o_calibration_results', html)
        self.assertIn('o_calibration_verdict_selected', html)
        # The worksheet of the same protocol is still the blank form to fill in by hand.
        worksheet = self._html('maintenance_calibration.action_report_calibration_worksheet', protocol)
        self.assertIn('o_calibration_reading_blank', worksheet)
        self.assertNotIn('o_calibration_paper_note', worksheet)

    def test_worksheet_lists_points_without_readings(self):
        draft = self.env['maintenance.calibration'].create({'equipment_id': self.caliper.id})
        html = self._html('maintenance_calibration.action_report_calibration_worksheet', draft)
        self.assertIn(self.caliper.registration_number, html)
        self.assertIn('o_calibration_reading_blank', html)
        self.assertNotIn('150,004', html)

    def test_attachment_name_only_for_approved_protocols(self):
        draft = self.env['maintenance.calibration'].create({'equipment_id': self.caliper.id})
        self.assertFalse(draft._protocol_attachment_name())
        self.assertEqual(self.protocol._protocol_attachment_name(), 'F-07-03 %s.pdf' % self.protocol.name.replace('/', '-'))

    def test_approval_archives_the_pdf_once(self):
        report_class = type(self.env['ir.actions.report'])
        with patch.object(report_class, '_render_qweb_pdf', return_value=(b'%PDF-1.4 protocol', 'pdf')):
            self.env['maintenance.calibration']._cron_archive_protocol_pdfs()
            self.env['maintenance.calibration']._cron_archive_protocol_pdfs()
        attachment = self.protocol.protocol_attachment_id
        self.assertEqual(attachment.raw, b'%PDF-1.4 protocol')
        self.assertEqual(attachment.name, self.protocol._protocol_attachment_name())
        self.assertEqual((attachment.res_model, attachment.res_id), ('maintenance.calibration', self.protocol.id))
        self.assertEqual(self.env['ir.attachment'].search_count([
            ('res_model', '=', 'maintenance.calibration'), ('res_id', '=', self.protocol.id)]), 1)

    def test_archived_pdf_cannot_be_deleted(self):
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf', return_value=(b'%PDF-1.4', 'pdf')):
            self.env['maintenance.calibration']._cron_archive_protocol_pdfs()
        with self.assertRaises(UserError):
            self.protocol.protocol_attachment_id.unlink()

    def test_register(self):
        html = self._html('maintenance_calibration.action_report_metrology_register', self.caliper | self.gauge_blocks)
        for expected in ('F-07-01', self.caliper.registration_number, self.gauge_blocks.registration_number,
                         'INSIZE', 'WS/1216/2026/12', 'Michał Holder',
                         self._label('maintenance.equipment', 'supervision_category', 'reference'),
                         self._label('maintenance.equipment', 'supervision_category', 'controlled')):
            self.assertIn(expected, html)

    def test_register_rows_keep_all_columns_when_values_are_empty(self):
        bare = self.env['maintenance.equipment'].create({
            'name': 'Miara', 'category_id': self.env.ref('maintenance_calibration.equipment_category_workshop').id})
        self._register(bare)
        html = self._html('maintenance_calibration.action_report_metrology_register', bare)
        header, row = html.split('<tbody>')[0], html.split('<tbody>')[1].split('</tr>')[0]
        self.assertEqual(row.count('<td'), header.count('<th>'))

    def test_labels(self):
        tape = self.env['maintenance.equipment'].create({
            'name': 'Miara', 'category_id': self.env.ref('maintenance_calibration.equipment_category_workshop').id})
        self._register(tape)
        broken = self.env['maintenance.equipment'].create({
            'name': 'Mikrometr', 'category_id': self.env.ref('maintenance_calibration.equipment_category_micrometers_external').id})
        self._register(broken)
        broken.write({'fitness_state': 'unfit', 'withdrawal_date': date(2026, 12, 1)})
        for report in ('action_report_calibration_labels', 'action_report_calibration_labels_sheet'):
            html = self._html('maintenance_calibration.' + report, self.caliper | tape | broken)
            self.assertIn('o_calibration_label_valid', html)
            self.assertIn('o_calibration_label_indicator', html)
            self.assertIn('o_calibration_label_unfit', html)
            self.assertIn(self.caliper.registration_number, html)
            self.assertIn('INDICATOR', html.upper())

    def test_authorization_card(self):
        html = self._html('maintenance_calibration.action_report_calibration_authorization', self.authorization)
        for expected in (self.authorization.name, 'Daniel Calibrator', 'F-07-02', 'IS-MW-01', 'IS-MW-09'):
            self.assertIn(expected, html)
        self.assertEqual(html.count('o_calibration_checkbox_checked'), 1)

    def test_collection_list_groups_by_holder(self):
        html = self._html('maintenance_calibration.action_report_calibration_collection', self.caliper | self.gauge_blocks)
        self.assertIn('Michał Holder', html)
        self.assertIn(self.caliper.registration_number, html)

    def test_impact_assessment(self):
        impact = self.caliper._open_impact_assessment('dropped', description='Fell from the bench')
        html = self._html('maintenance_calibration.action_report_calibration_impact', impact)
        self.assertIn(impact.name, html)
        self.assertIn('Fell from the bench', html)


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestReportsPolish(TestReports):
    """ The same documents with Polish installed: every one of them prints in Polish, also for a user
    working in English. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('pl_PL')
        cls.env['ir.module.module']._load_module_terms(['maintenance_equipment_catalog', 'maintenance_calibration'], ['pl_PL'])

    def test_documents_print_in_polish_for_an_english_user(self):
        self.assertEqual(self.company._get_calibration_report_lang(), 'pl_PL')
        tape = self.env['maintenance.equipment'].create({
            'name': 'Miara', 'category_id': self.env.ref('maintenance_calibration.equipment_category_workshop').id})
        self._register(tape)
        Report = self.env['ir.actions.report'].with_context(lang='en_US')
        impact = self.caliper._open_impact_assessment('dropped', description='Upadek ze stołu')
        expected = {
            'action_report_calibration_protocol': (self.protocol, ['PROTOKÓŁ WEWNĘTRZNEGO WZORCOWANIA', 'Wyniki wzorcowania']),
            'action_report_calibration_worksheet': (self.protocol, ['PROTOKÓŁ WEWNĘTRZNEGO WZORCOWANIA']),
            'action_report_metrology_register': (self.caliper | self.gauge_blocks, ['REJESTR WYPOSAŻENIA', 'Wzorzec odniesienia']),
            'action_report_calibration_labels': (self.caliper, ['Ważne do']),
            'action_report_calibration_labels_sheet': (self.caliper | tape, ['Ważne do']),
            'action_report_calibration_collection': (self.caliper, ['WYKAZ PRZYRZĄDÓW DO ODEBRANIA']),
            'action_report_calibration_impact': (impact, ['OCENA WPŁYWU']),
        }
        for report, (records, markers) in expected.items():
            with self.subTest(report=report):
                html = Report._render_qweb_html('maintenance_calibration.' + report, records.ids)[0].decode()
                for marker in markers:
                    self.assertIn(marker, html)
                self.assertNotIn('Valid until', html)

    def test_point_titles_use_a_decimal_comma(self):
        draft = self.env['maintenance.calibration'].create({'equipment_id': self.caliper.id})
        line = draft.line_ids.filtered(lambda line: line.line_type == 'measure')[:1]
        line.write({'label': False, 'nominal': 0.5})
        self.assertIn('0,5 mm', line.with_context(lang='pl_PL')._get_title())
        self.assertIn('0.5 mm', line.with_context(lang='en_US')._get_title())
