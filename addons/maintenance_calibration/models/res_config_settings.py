# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    calibration_lead_days_internal = fields.Integer(
        related='company_id.calibration_lead_days_internal', readonly=False)
    calibration_lead_days_external = fields.Integer(
        related='company_id.calibration_lead_days_external', readonly=False)
    calibration_default_place = fields.Char(related='company_id.calibration_default_place', readonly=False)
    calibration_allow_self_approval = fields.Boolean(
        related='company_id.calibration_allow_self_approval', readonly=False)
    calibration_responsible_id = fields.Many2one(related='company_id.calibration_responsible_id', readonly=False)
    calibration_label_width = fields.Float(related='company_id.calibration_label_width', readonly=False)
    calibration_label_height = fields.Float(related='company_id.calibration_label_height', readonly=False)
