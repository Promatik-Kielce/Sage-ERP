# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, fields, models
from odoo.exceptions import UserError


class MaintenanceCalibrationReasonWizard(models.TransientModel):
    _name = 'maintenance.calibration.reason.wizard'
    _description = 'Reject, Revoke or Cancel Calibration Protocols'

    def _default_calibration_ids(self):
        if self.env.context.get('active_model') == 'maintenance.calibration':
            return self.env['maintenance.calibration'].browse(self.env.context.get('active_ids', []))
        return self.env['maintenance.calibration']

    calibration_ids = fields.Many2many(
        'maintenance.calibration', 'maintenance_calibration_reason_wizard_rel',
        string='Protocols', default=_default_calibration_ids, required=True)
    action = fields.Selection([
        ('reject', 'Return for Correction'),
        ('revoke', 'Revoke'),
        ('cancel', 'Cancel'),
    ], required=True, default='reject')
    reason = fields.Text()

    def action_apply(self):
        self.ensure_one()
        if self.action != 'cancel' and not self.reason:
            raise UserError(_("Give the reason: it is kept in the history of the protocol."))
        if self.action == 'reject':
            self.calibration_ids.action_reject(self.reason)
        elif self.action == 'cancel':
            self.calibration_ids.action_cancel(self.reason)
        else:
            new_drafts = self.calibration_ids.action_revoke(self.reason)
            if len(new_drafts) == 1:
                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'maintenance.calibration',
                    'res_id': new_drafts.id,
                    'views': [(False, 'form')],
                    'target': 'current',
                }
        return {'type': 'ir.actions.act_window_close'}
