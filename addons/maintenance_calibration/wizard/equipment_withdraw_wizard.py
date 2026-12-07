# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, fields, models

from ..models.maintenance_calibration_impact import IMPACT_REASONS


class MaintenanceEquipmentWithdrawWizard(models.TransientModel):
    _name = 'maintenance.equipment.withdraw.wizard'
    _description = 'Withdraw Measuring Equipment from Use'

    def _default_equipment_ids(self):
        if self.env.context.get('active_model') == 'maintenance.equipment':
            return self.env['maintenance.equipment'].browse(self.env.context.get('active_ids', []))
        return self.env['maintenance.equipment']

    equipment_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_equipment_withdraw_wizard_rel',
        string='Equipment', default=_default_equipment_ids, required=True)
    reason = fields.Selection([reason for reason in IMPACT_REASONS if reason[0] != 'failed'], required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    description = fields.Text('What Happened')

    def action_withdraw(self):
        """ Withdraw the equipment (red label) and open the impact assessments (P-07-01 §6). """
        self.ensure_one()
        reason_label = dict(self._fields['reason']._description_selection(self.env))[self.reason]
        for equipment in self.equipment_ids:
            equipment.write({'fitness_state': 'unfit', 'withdrawal_date': self.date, 'restriction_note': False})
            equipment.message_post(body=_(
                "Withdrawn from use: %(reason)s. %(description)s", reason=reason_label, description=self.description or ''))
            equipment._open_impact_assessment(self.reason, detected_date=self.date, description=self.description)
        return {'type': 'ir.actions.act_window_close'}
