# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain


class MaintenanceEquipmentCategory(models.Model):
    _inherit = 'maintenance.equipment.category'
    # ``name`` is translatable, so the full path is computed on the fly instead
    # of being stored: a stored path would be frozen in a single language.
    _rec_name = 'complete_name'
    _parent_store = True
    _order = 'sequence, name'

    complete_name = fields.Char('Full Name', compute='_compute_complete_name', recursive=True)
    parent_id = fields.Many2one(
        'maintenance.equipment.category', string='Parent Category', index=True, ondelete='restrict')
    child_ids = fields.One2many('maintenance.equipment.category', 'parent_id', string='Subcategories')
    parent_path = fields.Char(index=True)
    root_id = fields.Many2one(
        'maintenance.equipment.category', string='Main Category',
        compute='_compute_root_id', recursive=True, store=True, index=True)
    sequence = fields.Integer(default=10)
    icon = fields.Char(help="Font Awesome icon class shown on the overview, e.g. fa-wrench.")
    equipment_count_total = fields.Integer(
        'Equipment (incl. subcategories)', compute='_compute_equipment_count_total')

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name(self):
        for category in self:
            if category.parent_id:
                category.complete_name = '%s / %s' % (category.parent_id.complete_name, category.name)
            else:
                category.complete_name = category.name

    @api.depends('parent_id.root_id')
    def _compute_root_id(self):
        for category in self:
            category.root_id = category.parent_id.root_id or category

    @api.model
    def _search_display_name(self, operator, value):
        # Match the full path, so that searching a parent's name also finds its
        # subcategories. Categories are few, so filtering in Python is cheap.
        if operator in ('ilike', 'not ilike') and isinstance(value, str) and value:
            needle = value.casefold()
            matching = self.search_fetch([], ['name', 'parent_id']).filtered(
                lambda category: needle in category.complete_name.casefold())
            return Domain('id', 'in' if operator == 'ilike' else 'not in', matching.ids)
        return super()._search_display_name(operator, value)

    @api.depends_context('hierarchical_naming')
    def _compute_display_name(self):
        # The search panel asks for plain names: it draws the tree itself.
        if not self.env.context.get('hierarchical_naming', True):
            for category in self:
                category.display_name = category.name
            return
        super()._compute_display_name()

    def _compute_equipment_count_total(self):
        counts = self.env['maintenance.equipment']._read_group(
            [('category_id', 'child_of', self.ids)], ['category_id'], ['__count'])
        for category in self:
            prefix = category.parent_path
            category.equipment_count_total = prefix and sum(
                count for counted_category, count in counts
                if counted_category.parent_path.startswith(prefix))

    @api.constrains('parent_id')
    def _check_category_recursion(self):
        if self._has_cycle():
            raise ValidationError(_("A category cannot be placed inside one of its own subcategories."))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_has_subcategories(self):
        if self.child_ids - self:
            raise UserError(_("Move or delete the subcategories first."))

    @api.model
    def name_create(self, name):
        # The default implementation writes ``_rec_name``, which is computed here.
        category = self.create({'name': name})
        return category.id, category.display_name
