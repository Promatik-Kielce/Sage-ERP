# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import TransactionCase


class CatalogCase(TransactionCase):
    """ A small tree with equipment on several levels:

        Tools Test / Hand Test / Screwdrivers Test
        IT Test
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Category = cls.env['maintenance.equipment.category']
        cls.tools = Category.create({'name': 'Tools Test'})
        cls.hand = Category.create({'name': 'Hand Test', 'parent_id': cls.tools.id})
        cls.screwdrivers = Category.create({'name': 'Screwdrivers Test', 'parent_id': cls.hand.id})
        cls.it = Category.create({'name': 'IT Test'})
        Equipment = cls.env['maintenance.equipment']
        cls.eq_hand = Equipment.create({'name': 'Hammer', 'category_id': cls.hand.id})
        cls.eq_screw = Equipment.create({'name': 'Screwdriver', 'category_id': cls.screwdrivers.id})
        cls.eq_it = Equipment.create({'name': 'Laptop', 'category_id': cls.it.id})
