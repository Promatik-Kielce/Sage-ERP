# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.fields import Domain

ASSIGNED = Domain('employee_id', '!=', False) | Domain('department_id', '!=', False)


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'
    _rec_names_search = ['name', 'serial_no']

    root_category_id = fields.Many2one(
        related='category_id.root_id', string='Main Category', store=True, index='btree_not_null')

    # ------------------------------------------------------------
    # Overview dashboard
    # ------------------------------------------------------------

    @api.model
    def _get_overview_domain(self):
        # The dashboard shows everything the user may see; tests narrow it down.
        return Domain(self.env.context.get('overview_domain') or [])

    @api.model
    def get_overview_data(self):
        """ Figures of the Equipment Overview: one tile per main category, the
        departments and people holding the most items, and the totals. Modules
        add their own keys (see ``maintenance_calibration``). """
        domain = self._get_overview_domain()
        totals = dict(self._read_group(domain, ['root_category_id'], ['__count']))
        assigned = dict(self._read_group(domain & ASSIGNED, ['root_category_id'], ['__count']))
        Category = self.env['maintenance.equipment.category']
        tiles = []
        for root in Category.search([('parent_id', '=', False)]):
            tiles.append(self._get_overview_tile(root.id, root.name, root.icon, totals.get(root, 0), assigned.get(root, 0)))
        if totals.get(Category):
            tiles.append(self._get_overview_tile(
                False, _("Uncategorized"), 'fa-question-circle-o', totals[Category], assigned.get(Category, 0)))
        total = sum(totals.values())
        total_assigned = sum(assigned.values())
        return {
            'tiles': tiles,
            'departments': self._get_overview_holders(domain, 'department_id'),
            'employees': self._get_overview_holders(domain, 'employee_id'),
            'totals': {'equipment': total, 'assigned': total_assigned, 'unassigned': total - total_assigned},
        }

    @api.model
    def _get_overview_tile(self, category_id, name, icon, total, assigned):
        return {'id': category_id, 'name': name, 'icon': icon or 'fa-cube', 'total': total,
                'assigned': assigned, 'unassigned': total - assigned}

    @api.model
    def _get_overview_holders(self, domain, field_name, limit=10):
        groups = self._read_group(domain & Domain(field_name, '!=', False), [field_name], ['__count'],
                                  order='__count desc', limit=limit)
        # sudo: only the names are shown; most users cannot read the HR records
        return [{'id': holder.id, 'name': holder.sudo().name, 'count': count} for holder, count in groups]

    @api.model
    def get_overview_action(self, kind, res_id=False):
        """ Action opening the standard equipment views for a dashboard element. """
        action = self.env['ir.actions.act_window']._for_xml_id('maintenance.hr_equipment_action')
        domain, context = [], {}
        if kind == 'category':
            context['searchpanel_default_category_id'] = res_id
            action['name'] = self.env['maintenance.equipment.category'].browse(res_id).display_name
        elif kind == 'uncategorized':
            domain = [('category_id', '=', False)]
            action['name'] = _("Uncategorized Equipment")
        elif kind == 'department':
            domain = [('department_id', '=', res_id)]
            action['name'] = self.env['hr.department'].sudo().browse(res_id).name
        elif kind == 'employee':
            domain = [('employee_id', '=', res_id)]
            action['name'] = self.env['hr.employee'].sudo().browse(res_id).name
        elif kind == 'equipment':
            return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': res_id,
                    'views': [(False, 'form')], 'target': 'current'}
        action.update(domain=domain, context=context)
        return action

    @api.model
    def search_overview(self, term, limit=8):
        """ Items (by name, serial or registration number) and holders matching ``term``. """
        domain = self._get_overview_domain()
        items = self.search(domain & Domain('display_name', 'ilike', term), limit=limit)
        return {
            'equipment': [{
                'id': item.id,
                'name': item.display_name,
                'category': item.category_id.display_name or '',
                'holder': item.sudo().employee_id.name or item.sudo().department_id.name or '',
            } for item in items],
            'employees': self._get_overview_holders(domain & Domain('employee_id.name', 'ilike', term), 'employee_id', limit=5),
        }
