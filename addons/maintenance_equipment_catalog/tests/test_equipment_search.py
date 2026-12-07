# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged

from .common import CatalogCase


@tagged('post_install', '-at_install', 'maintenance_equipment_catalog')
class TestEquipmentSearch(CatalogCase):

    def test_search_panel_counts_include_subcategories(self):
        result = self.env['maintenance.equipment'].search_panel_select_range(
            'category_id', enable_counters=True,
            search_domain=[('id', 'in', (self.eq_hand | self.eq_screw | self.eq_it).ids)])
        values = {value['id']: value for value in result['values']}
        self.assertEqual(result['parent_field'], 'parent_id')
        self.assertEqual(values[self.tools.id]['__count'], 2)
        self.assertEqual(values[self.hand.id]['__count'], 2)
        self.assertEqual(values[self.screwdrivers.id]['__count'], 1)
        # the panel draws the tree itself, so it gets plain names and parent ids
        self.assertEqual(values[self.screwdrivers.id]['display_name'], 'Screwdrivers Test')
        self.assertEqual(values[self.screwdrivers.id]['parent_id'], self.hand.id)

    def test_name_search_by_serial_number(self):
        Equipment = self.env['maintenance.equipment']
        caliper = Equipment.create({'name': 'Caliper', 'serial_no': 'SN-CAT-123'})
        self.assertIn(caliper, Equipment.search([('display_name', 'ilike', 'SN-CAT-123')]))

    def test_category_search_field_includes_subcategories(self):
        search_arch = self.env['maintenance.equipment'].get_views([(False, 'search')])['views']['search']['arch']
        self.assertIn('operator="child_of"', search_arch)

    def test_views_load_with_search_panel(self):
        views = self.env['maintenance.equipment'].get_views(
            [(False, 'kanban'), (False, 'list'), (False, 'pivot'), (False, 'graph'), (False, 'search')])
        self.assertIn('<searchpanel', views['views']['search']['arch'])
        self.assertIn('root_category_id', views['views']['pivot']['arch'])

    def test_equipment_action_offers_pivot_and_graph(self):
        action = self.env.ref('maintenance.hr_equipment_action')
        self.assertEqual(action.view_mode, 'kanban,list,pivot,graph,form')
