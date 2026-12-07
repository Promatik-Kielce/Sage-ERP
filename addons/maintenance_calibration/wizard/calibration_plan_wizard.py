# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date


class MaintenanceCalibrationPlanWizard(models.TransientModel):
    _name = 'maintenance.calibration.plan.wizard'
    _description = 'Plan a Calibration Session'

    def _default_equipment_ids(self):
        if self.env.context.get('active_model') == 'maintenance.equipment':
            return self.env['maintenance.equipment'].browse(self.env.context.get('active_ids', []))
        return self.env['maintenance.equipment']

    def _default_batch_ref(self):
        return _("Session %s", format_date(self.env, fields.Date.context_today(self)))

    equipment_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_calibration_plan_wizard_rel',
        string='Equipment', default=_default_equipment_ids, required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    performer_id = fields.Many2one('hr.employee', string='Performed By', default=lambda self: self.env.user.employee_id)
    batch_ref = fields.Char('Session', required=True, default=_default_batch_ref)

    def action_plan(self):
        """ One draft protocol per item, prefilled with its measuring points. Items that
        already have an open protocol keep it. """
        self.ensure_one()
        unregistered = self.equipment_ids.filtered(
            lambda equipment: not equipment.metrology_managed or not equipment.registration_number)
        if unregistered:
            raise UserError(_("Register these items first: %(items)s",
                              items=', '.join(unregistered.mapped('display_name'))))
        Calibration = self.env['maintenance.calibration']
        open_protocols = Calibration.search([
            ('equipment_id', 'in', self.equipment_ids.ids), ('state', 'in', ('draft', 'at_lab', 'confirmed')),
        ])
        to_plan = self.equipment_ids - open_protocols.equipment_id
        planned = Calibration.create([{
            'equipment_id': equipment.id,
            'date': self.date,
            'performer_id': self.performer_id.id,
            'batch_ref': self.batch_ref,
        } for equipment in to_plan])
        open_protocols.filtered(lambda protocol: protocol.state == 'draft').write({'batch_ref': self.batch_ref})
        return {
            'type': 'ir.actions.act_window',
            'name': self.batch_ref,
            'res_model': 'maintenance.calibration',
            'view_mode': 'list,form',
            'domain': [('id', 'in', (planned | open_protocols).ids)],
            'context': {'search_default_group_by_type': 1},
        }
