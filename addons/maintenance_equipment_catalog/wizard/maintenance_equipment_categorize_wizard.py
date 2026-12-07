# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain


class MaintenanceEquipmentCategorizeWizard(models.TransientModel):
    _name = 'maintenance.equipment.categorize.wizard'
    _description = 'Auto-categorize Equipment'

    def _default_equipment_ids(self):
        if self.env.context.get('active_model') == 'maintenance.equipment':
            return self.env['maintenance.equipment'].browse(self.env.context.get('active_ids', []))
        return self.env['maintenance.equipment']

    equipment_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_equipment_categorize_wizard_equipment_rel',
        string='Selected Equipment', default=_default_equipment_ids)
    equipment_count = fields.Integer(compute='_compute_equipment_count')
    source_category_ids = fields.Many2many(
        'maintenance.equipment.category', 'maintenance_equipment_categorize_wizard_category_rel',
        string='From Categories',
        help="Equipment in these categories and their subcategories is checked against the rules.")
    include_uncategorized = fields.Boolean('Include Equipment Without Category')
    state = fields.Selection([('scope', 'Scope'), ('preview', 'Preview')], default='scope', required=True)
    line_ids = fields.One2many(
        'maintenance.equipment.categorize.wizard.line', 'wizard_id', string='Proposed Changes')
    unmatched_equipment_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_equipment_categorize_wizard_unmatched_rel',
        string='Not Matched by Any Rule')
    properties_warning = fields.Boolean(compute='_compute_properties_warning')

    @api.depends('equipment_ids')
    def _compute_equipment_count(self):
        for wizard in self:
            wizard.equipment_count = len(wizard.equipment_ids)

    @api.depends('line_ids.apply', 'line_ids.has_properties')
    def _compute_properties_warning(self):
        for wizard in self:
            wizard.properties_warning = any(line.apply and line.has_properties for line in wizard.line_ids)

    def _get_scope_equipment(self):
        self.ensure_one()
        if self.equipment_ids:
            return self.equipment_ids
        domain = Domain.FALSE
        if self.source_category_ids:
            domain |= Domain('category_id', 'child_of', self.source_category_ids.ids)
        if self.include_uncategorized:
            domain |= Domain('category_id', '=', False)
        return self.env['maintenance.equipment'].search(domain)

    def action_preview(self):
        self.ensure_one()
        equipment = self._get_scope_equipment()
        if not equipment:
            raise UserError(_("There is no equipment to check: select equipment, source categories, "
                              "or include the equipment without category."))
        match = self.env['maintenance.equipment.category.rule'].search([])._get_matcher()
        line_commands = []
        unmatched = self.env['maintenance.equipment']
        for item in equipment:
            rule = match(item)
            if not rule:
                unmatched |= item
            elif rule.target_category_id != item.category_id:
                line_commands.append(Command.create({
                    'equipment_id': item.id,
                    'rule_id': rule.id,
                    'proposed_category_id': rule.target_category_id.id,
                }))
        self.write({
            'line_ids': [Command.clear(), *line_commands],
            'unmatched_equipment_ids': [Command.set(unmatched.ids)],
            'state': 'preview',
        })
        return self._reopen()

    def action_back(self):
        self.write({
            'line_ids': [Command.clear()],
            'unmatched_equipment_ids': [Command.clear()],
            'state': 'scope',
        })
        return self._reopen()

    def action_apply(self):
        self.ensure_one()
        lines = self.line_ids.filtered('apply')
        for category, category_lines in lines.grouped('proposed_category_id').items():
            category_lines.equipment_id.write({'category_id': category.id})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("%(count)s items were moved to their new category.", count=len(lines)),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _("Auto-categorize Equipment"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


class MaintenanceEquipmentCategorizeWizardLine(models.TransientModel):
    _name = 'maintenance.equipment.categorize.wizard.line'
    _description = 'Auto-categorize Equipment Line'

    wizard_id = fields.Many2one('maintenance.equipment.categorize.wizard', required=True, ondelete='cascade')
    apply = fields.Boolean(default=True)
    equipment_id = fields.Many2one('maintenance.equipment', required=True, ondelete='cascade')
    current_category_id = fields.Many2one(related='equipment_id.category_id', string='Current Category')
    proposed_category_id = fields.Many2one(
        'maintenance.equipment.category', string='New Category', required=True, ondelete='cascade')
    rule_id = fields.Many2one('maintenance.equipment.category.rule', string='Matched Rule', ondelete='cascade')
    has_properties = fields.Boolean(
        compute='_compute_has_properties',
        help="The item has property values; those its new category does not define are lost when it moves.")

    @api.depends('equipment_id')
    def _compute_has_properties(self):
        for line in self:
            line.has_properties = any(line.equipment_id.equipment_properties.values())
