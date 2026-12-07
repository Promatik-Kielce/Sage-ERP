# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models

SUPERVISION_CATEGORIES = [
    ('reference', 'Reference Standard'),
    ('controlled', 'Subject to Calibration'),
    ('indicator', 'Indicator Only'),
]
CALIBRATION_METHODS = [
    ('internal', 'Internal'),
    ('external', 'External'),
]


class MaintenanceEquipmentCategory(models.Model):
    _inherit = 'maintenance.equipment.category'

    metrology_managed = fields.Boolean(
        'Measuring Equipment', compute='_compute_metrology_managed', store=True, readonly=False, recursive=True,
        help="Equipment of this category and its subcategories is supervised under the measuring equipment "
             "procedure (ISO 9001 §7.1.5). Subcategories follow their parent.")
    default_supervision_category = fields.Selection(SUPERVISION_CATEGORIES, string='Default Supervision')
    default_calibration_method = fields.Selection(CALIBRATION_METHODS, string='Default Calibration Method')
    default_calibration_interval = fields.Integer('Default Interval (months)', default=12)
    calibration_instruction_id = fields.Many2one(
        'maintenance.calibration.instruction', string='Work Instruction', ondelete='restrict')

    @api.depends('parent_id.metrology_managed')
    def _compute_metrology_managed(self):
        for category in self:
            if category.parent_id:
                category.metrology_managed = category.parent_id.metrology_managed
            else:
                category.metrology_managed = category.metrology_managed
