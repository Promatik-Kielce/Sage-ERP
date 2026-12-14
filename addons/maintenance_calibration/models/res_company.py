# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    calibration_lead_days_internal = fields.Integer(
        'Reminder Before Internal Calibration (days)', default=30)
    calibration_lead_days_external = fields.Integer(
        'Reminder Before External Calibration (days)', default=60,
        help="External calibrations need the round trip to the laboratory, so they are announced earlier.")
    calibration_default_place = fields.Char('Default Calibration Place', default='Izba Pomiarowa')
    calibration_allow_self_approval = fields.Boolean(
        'Allow Self-Approval',
        help="Let a manager approve a protocol they performed themselves. Every such approval is logged.")
    calibration_label_width = fields.Float(
        'Label Width (mm)', default=48.5, help="Size of one label on the A4 sticker sheet.")
    calibration_label_height = fields.Float('Label Height (mm)', default=25.4)
    calibration_responsible_id = fields.Many2one(
        'res.users', string='Calibration Responsible',
        help="Receives the calibration reminders of equipment without a technician.")

    def _get_calibration_report_lang(self):
        """ Language of every printed calibration document: the QMS forms (F-07-01..03, labels) are
        Polish documents, so they print in Polish whoever prints them; the company's language is only
        a fallback for a database without Polish. """
        return self.env['res.lang']._get_code('pl_PL') or self.partner_id.lang or self.env.lang
