# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'
    _rec_names_search = ['name', 'serial_no']

    root_category_id = fields.Many2one(
        related='category_id.root_id', string='Main Category', store=True, index='btree_not_null')
