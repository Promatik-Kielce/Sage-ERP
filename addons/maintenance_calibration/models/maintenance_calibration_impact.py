# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

IMPACT_REASONS = [
    ('failed', 'Failed Calibration'),
    ('damaged', 'Damaged'),
    ('dropped', 'Dropped'),
    ('overdue', 'Used After Due Date'),
    ('lost', 'Lost'),
    ('other', 'Other'),
]


class MaintenanceCalibrationImpact(models.Model):
    """ Assessment of the products measured with equipment found out of tolerance or damaged
    (P-07-01 §6, ISO 9001 §7.1.5.2). """
    _name = 'maintenance.calibration.impact'
    _description = 'Measuring Equipment Impact Assessment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'detected_date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Number', default='/', readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    state = fields.Selection(
        [('open', 'Open'), ('assessed', 'Assessed'), ('closed', 'Closed')],
        default='open', required=True, tracking=True)
    equipment_id = fields.Many2one('maintenance.equipment', required=True, index=True, check_company=True)
    registration_number = fields.Char(related='equipment_id.registration_number')
    calibration_id = fields.Many2one('maintenance.calibration', string='Protocol', check_company=True)
    reason = fields.Selection(IMPACT_REASONS, required=True, tracking=True)
    detected_date = fields.Date('Detected On', required=True, default=fields.Date.context_today)
    period_start = fields.Date(
        'Since', help="Date of the last calibration that found the equipment fit: products measured since then "
                      "may be affected.")
    period_end = fields.Date('Until')
    holder_snapshot = fields.Char('Holder')
    description = fields.Text('What Was Found')
    affected_calibration_ids = fields.Many2many(
        'maintenance.calibration', 'maintenance_calibration_impact_affected_rel', 'impact_id', 'calibration_id',
        string='Protocols Using It as Standard',
        help="Calibrations made with this equipment as a standard during the period: the equipment they "
             "calibrated must be reviewed as well.")
    affected_products = fields.Text('Products / Batches Concerned')
    risk = fields.Selection(
        [('none', 'No Risk'), ('low', 'Low'), ('high', 'High')], string='Risk of Released Nonconforming Product',
        tracking=True)
    decision = fields.Selection([
        ('no_impact', 'No Impact'),
        ('reinspection', 'Re-inspection of Products'),
        ('corrective_action', 'Corrective Action'),
    ], tracking=True)
    corrective_action = fields.Text('Actions Taken')
    assessor_ids = fields.Many2many(
        'res.users', 'maintenance_calibration_impact_assessor_rel', 'impact_id', 'user_id', string='Assessed By')
    deadline = fields.Date()

    @api.model_create_multi
    def create(self, vals_list):
        impacts = super().create(vals_list)
        for impact in impacts.filtered(lambda impact: impact.name == '/'):
            impact.name = self.env['ir.sequence'].sudo().next_by_code(
                'maintenance.calibration.impact', sequence_date=impact.detected_date)
        return impacts

    def action_assess(self):
        for impact in self:
            if not impact.risk or not impact.decision:
                raise UserError(_("%(name)s: state the risk and the decision first.", name=impact.name))
        self.write({'state': 'assessed', 'assessor_ids': [fields.Command.link(self.env.user.id)]})

    def action_close(self):
        for impact in self:
            if impact.state != 'assessed':
                raise UserError(_("%(name)s must be assessed before it is closed.", name=impact.name))
            if impact.decision != 'no_impact' and not impact.corrective_action:
                raise UserError(_("%(name)s: describe the re-inspection or the corrective action taken.",
                                  name=impact.name))
        self.write({'state': 'closed'})

    @api.model
    def _get_affected_calibrations(self, standard, date_from, date_to):
        """ Approved protocols that used ``standard`` between the two dates. """
        domain = (
            Domain('state', '=', 'approved')
            & Domain('equipment_id', '!=', standard.id)
            & (Domain('standard_ids', 'in', standard.ids) | Domain('line_ids.standard_id', '=', standard.id))
            & Domain('date', '<=', date_to)
        )
        if date_from:
            domain &= Domain('date', '>=', date_from)
        return self.env['maintenance.calibration'].search(domain)
