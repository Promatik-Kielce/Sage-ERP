# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.maintenance_equipment_category import (
    CALIBRATION_METHODS,
    SUPERVISION_CATEGORIES,
)


class MaintenanceMetrologyRegisterWizard(models.TransientModel):
    _name = 'maintenance.metrology.register.wizard'
    _description = 'Register Measuring Equipment'

    def _default_equipment_ids(self):
        if self.env.context.get('active_model') == 'maintenance.equipment':
            return self.env['maintenance.equipment'].browse(self.env.context.get('active_ids', []))
        return self.env['maintenance.equipment']

    equipment_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_metrology_register_wizard_equipment_rel',
        string='Equipment', default=_default_equipment_ids, required=True)
    supervision_category = fields.Selection(
        SUPERVISION_CATEGORIES, help="Leave empty to use the category default (or keep the current one).")
    calibration_method = fields.Selection(
        CALIBRATION_METHODS, help="Leave empty to use the category default (or keep the current one).")
    calibration_instruction_id = fields.Many2one('maintenance.calibration.instruction', string='Work Instruction')
    calibration_interval = fields.Integer('Interval (months)', help="Leave at 0 to use the category default.")
    external_lab_id = fields.Many2one('res.partner', string='Calibration Laboratory')

    def action_register(self):
        """ Register new equipment in F-07-01 or change the supervision of registered equipment.
        Equipment gets a new number only when its numbering series changes. """
        self.ensure_one()
        not_measuring = self.equipment_ids.filtered(lambda equipment: not equipment.metrology_managed)
        if not_measuring:
            raise UserError(_(
                "These items are not in a measuring equipment category: %(items)s",
                items=', '.join(not_measuring.mapped('display_name'))))
        for equipment in self.equipment_ids:
            values = self._get_register_values(equipment)
            kind = equipment._registration_kind(values['supervision_category'], values['calibration_method'])
            if not equipment.registration_number or equipment._registration_kind() != kind:
                values['registration_number'] = equipment._next_registration_number(kind)
            equipment.write(values)
        return {'type': 'ir.actions.act_window_close'}

    def _get_register_values(self, equipment):
        # Registered equipment keeps its settings unless they are overridden here;
        # new equipment takes the defaults of its category.
        current = bool(equipment.registration_number)
        category = equipment.category_id

        def choose(override, current_value, default):
            return override or (current_value if current else default) or current_value

        supervision = choose(self.supervision_category, equipment.supervision_category,
                             category.default_supervision_category) or 'controlled'
        method = False
        if supervision != 'indicator':
            method = choose(self.calibration_method, equipment.calibration_method,
                            category.default_calibration_method) or 'internal'
            if supervision == 'reference' and not self.calibration_method:
                method = 'external'
        return {
            'supervision_category': supervision,
            'calibration_method': method,
            'calibration_instruction_id': choose(
                self.calibration_instruction_id, equipment.calibration_instruction_id,
                category.calibration_instruction_id).id,
            'calibration_interval': choose(
                self.calibration_interval, equipment.calibration_interval,
                category.default_calibration_interval) or 12,
            'external_lab_id': (self.external_lab_id or equipment.external_lab_id).id,
        }
