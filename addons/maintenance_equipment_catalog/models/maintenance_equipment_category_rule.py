# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .categorization import matches, normalize, parse_keywords


class MaintenanceEquipmentCategoryRule(models.Model):
    _name = 'maintenance.equipment.category.rule'
    _description = 'Equipment Categorization Rule'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    keywords = fields.Char(
        help="Comma-separated word beginnings, matched against the equipment name and model "
             "regardless of case and Polish accents: 'klucz' matches 'Klucze', but 'miar' does "
             "not match 'Suwmiarka'. Leave empty to move everything from the source categories.")
    source_category_ids = fields.Many2many(
        'maintenance.equipment.category', 'maintenance_equipment_category_rule_source_rel',
        'rule_id', 'category_id', string='Only From Categories',
        help="Apply the rule only to equipment in these categories or their subcategories. "
             "Leave empty to apply it everywhere.")
    target_category_id = fields.Many2one(
        'maintenance.equipment.category', string='Move To', required=True, ondelete='cascade')

    @api.depends('keywords', 'source_category_ids', 'target_category_id')
    def _compute_display_name(self):
        for rule in self:
            condition = rule.keywords or ', '.join(rule.source_category_ids.mapped('display_name'))
            rule.display_name = '%s → %s' % (condition, rule.target_category_id.display_name or '')

    @api.constrains('keywords', 'source_category_ids')
    def _check_has_condition(self):
        for rule in self:
            if not parse_keywords(rule.keywords) and not rule.source_category_ids:
                raise ValidationError(_("A rule needs keywords, source categories, or both."))

    def _get_matcher(self):
        """ Return a function giving, for an equipment record, the first rule of
        ``self`` (in order) that applies to it, or an empty recordset. """
        prepared = [
            (rule, parse_keywords(rule.keywords), [path for path in rule.source_category_ids.mapped('parent_path') if path])
            for rule in self
        ]

        def match(equipment):
            text = normalize('%s %s' % (equipment.name or '', equipment.model or ''))
            category_path = equipment.category_id.parent_path or ''
            for rule, stems, source_paths in prepared:
                if source_paths and not any(category_path.startswith(path) for path in source_paths):
                    continue
                if stems and not matches(text, stems):
                    continue
                return rule
            return self.browse()

        return match
