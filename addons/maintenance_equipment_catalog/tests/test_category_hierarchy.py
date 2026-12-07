# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CatalogCase


@tagged('post_install', '-at_install', 'maintenance_equipment_catalog')
class TestCategoryHierarchy(CatalogCase):

    def test_complete_name_and_display_name(self):
        self.assertEqual(self.screwdrivers.complete_name, 'Tools Test / Hand Test / Screwdrivers Test')
        self.assertEqual(self.screwdrivers.display_name, 'Tools Test / Hand Test / Screwdrivers Test')
        self.assertEqual(
            self.screwdrivers.with_context(hierarchical_naming=False).display_name, 'Screwdrivers Test')

    def test_root_follows_reparenting(self):
        self.assertEqual(self.screwdrivers.root_id, self.tools)
        self.assertEqual(self.tools.root_id, self.tools)
        self.assertEqual(self.eq_screw.root_category_id, self.tools)
        self.hand.parent_id = self.it
        self.assertEqual(self.screwdrivers.root_id, self.it)
        self.assertEqual(self.eq_screw.root_category_id, self.it)

    def test_cycle_is_rejected(self):
        # the parent store refuses it before the constraint runs; both raise a UserError
        with self.assertRaises(UserError):
            self.tools.parent_id = self.screwdrivers

    def test_child_of_search_and_total_count(self):
        Equipment = self.env['maintenance.equipment']
        self.assertEqual(
            Equipment.search([('category_id', 'child_of', self.tools.id)]), self.eq_hand | self.eq_screw)
        self.assertEqual(self.tools.equipment_count_total, 2)
        self.assertEqual(self.hand.equipment_count_total, 2)
        self.assertEqual(self.screwdrivers.equipment_count_total, 1)
        self.assertEqual(self.it.equipment_count_total, 1)

    def test_parent_with_children_cannot_be_deleted(self):
        empty_parent = self.env['maintenance.equipment.category'].create({'name': 'Empty Parent'})
        self.env['maintenance.equipment.category'].create({'name': 'Empty Child', 'parent_id': empty_parent.id})
        with self.assertRaises(UserError):
            empty_parent.unlink()

    def test_parent_and_children_can_be_deleted_together(self):
        empty_parent = self.env['maintenance.equipment.category'].create({'name': 'Empty Parent'})
        child = self.env['maintenance.equipment.category'].create({'name': 'Empty Child', 'parent_id': empty_parent.id})
        (empty_parent | child).unlink()
        self.assertFalse(empty_parent.exists())

    def test_search_by_parent_name(self):
        found = self.env['maintenance.equipment.category'].search([('display_name', 'ilike', 'Hand Test')])
        self.assertIn(self.hand, found)
        self.assertIn(self.screwdrivers, found)
        self.assertNotIn(self.it, found)
        self.assertEqual(
            self.env['maintenance.equipment.category'].search([('display_name', 'ilike', 'Hand Test / Screw')]),
            self.screwdrivers)

    def test_name_create(self):
        _category_id, display_name = self.env['maintenance.equipment.category'].name_create('Quick Test')
        self.assertEqual(display_name, 'Quick Test')
