# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.tests import tagged

from .common import CatalogCase


@tagged('post_install', '-at_install', 'maintenance_equipment_catalog')
class TestOverview(CatalogCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department = cls.env['hr.department'].create({'name': 'Assembly Test'})
        cls.employee = cls.env['hr.employee'].create({'name': 'Anna Holder', 'department_id': cls.department.id})
        cls.eq_hand.write({'employee_id': cls.employee.id})
        cls.eq_screw.write({'equipment_assign_to': 'department', 'department_id': cls.department.id})
        cls.loose = cls.env['maintenance.equipment'].create({'name': 'Loose item', 'serial_no': 'SN-OVR-9'})
        cls.scope = cls.eq_hand | cls.eq_screw | cls.eq_it | cls.loose

    def _data(self):
        return self.env['maintenance.equipment'].with_context(overview_domain=[('id', 'in', self.scope.ids)]).get_overview_data()

    def test_tiles_count_main_categories_with_their_subcategories(self):
        tiles = {tile['id']: tile for tile in self._data()['tiles']}
        self.assertEqual(tiles[self.tools.id]['total'], 2)
        self.assertEqual(tiles[self.tools.id]['assigned'], 2)
        self.assertEqual(tiles[self.it.id]['total'], 1)
        self.assertEqual(tiles[self.it.id]['unassigned'], 1)
        self.assertEqual(tiles[False]['total'], 1, "an Uncategorized tile groups the items without category")
        self.assertNotIn(self.hand.id, tiles, "only main categories get a tile")

    def test_holder_lists(self):
        data = self._data()
        self.assertIn({'id': self.department.id, 'name': 'Assembly Test', 'count': 1}, data['departments'])
        self.assertIn({'id': self.employee.id, 'name': 'Anna Holder', 'count': 1}, data['employees'])
        self.assertEqual(data['totals'], {'equipment': 4, 'assigned': 2, 'unassigned': 2})

    def test_counts_follow_access_rights(self):
        user = self.env['res.users'].create({
            'name': 'Overview User', 'login': 'overview_user', 'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        self.eq_it.message_subscribe(partner_ids=user.partner_id.ids)
        data = self.env['maintenance.equipment'].with_user(user).get_overview_data()
        self.assertEqual(data['totals']['equipment'], 1)

    def test_actions_open_the_standard_views(self):
        Equipment = self.env['maintenance.equipment']
        action = Equipment.get_overview_action('category', self.tools.id)
        self.assertEqual(action['res_model'], 'maintenance.equipment')
        # the category is selected in the sidebar rather than forced by a domain: the whole tree stays browsable
        self.assertEqual(action['context']['searchpanel_default_category_id'], self.tools.id)
        self.assertFalse(action['domain'])
        self.assertEqual(Equipment.search(Equipment.get_overview_action('uncategorized', False)['domain']) & self.scope, self.loose)
        self.assertEqual(Equipment.search(Equipment.get_overview_action('employee', self.employee.id)['domain']), self.eq_hand)
        self.assertEqual(Equipment.search(Equipment.get_overview_action('department', self.department.id)['domain']), self.eq_screw)

    def test_search_finds_items_and_people(self):
        Equipment = self.env['maintenance.equipment']
        items = Equipment.search_overview('SN-OVR')['equipment']
        self.assertEqual([item['id'] for item in items], self.loose.ids)
        people = Equipment.search_overview('Anna')['employees']
        self.assertEqual(people, [{'id': self.employee.id, 'name': 'Anna Holder', 'count': 1}])
