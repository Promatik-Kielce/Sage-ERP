# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'maintenance_equipment_catalog')
class TestSeedData(TransactionCase):

    def test_seed_tree_belongs_to_main_company(self):
        hand = self.env.ref('maintenance_equipment_catalog.equipment_category_tools_hand')
        self.assertEqual(hand.complete_name, 'Tools / Hand Tools')
        self.assertEqual(hand.root_id, self.env.ref('maintenance_equipment_catalog.equipment_category_tools'))
        self.assertEqual(hand.company_id, self.env.ref('base.main_company'))
        self.assertFalse(hand.technician_user_id)

    def test_seed_rules_sort_real_names(self):
        ref = self.env.ref
        match = self.env['maintenance.equipment.category.rule'].search([])._get_matcher()
        expectations = {
            'ŚRUBOKRĘT PRÓBNIK NAPIĘCIA': ref('maintenance_equipment_catalog.equipment_category_measuring'),
            'SUWMIARKA INSIZE': ref('maintenance_equipment_catalog.equipment_category_measuring'),
            'Wysokościomierz\tV7-700': ref('maintenance_equipment_catalog.equipment_category_measuring'),
            'NÓŻ DO IZOLACJI HAUPA': ref('maintenance_equipment_catalog.equipment_category_tools_electrical'),
            'ZESTAW WIERTEŁ': ref('maintenance_equipment_catalog.equipment_category_tools_cutting'),
            'UCHWYT KĄTOWY DO WKRĘTARKI': ref('maintenance_equipment_catalog.equipment_category_tools_power'),
            'OKULARY OCHRONNE WURTH': ref('maintenance_equipment_catalog.equipment_category_tools_ppe'),
            '`Laptop MSI': ref('maintenance_equipment_catalog.equipment_category_it'),
            'ZESTAW SZCZYPIEC DŁUGICH FALON TECH 5SZT': ref('maintenance_equipment_catalog.equipment_category_tools_hand'),
            'Klucze STAHLWILLE': ref('maintenance_equipment_catalog.equipment_category_tools_hand'),
        }
        for name, category in expectations.items():
            equipment = self.env['maintenance.equipment'].new({'name': name})
            target = match(equipment).target_category_id
            # modules depending on this one may add rules for subcategories (e.g. calipers)
            self.assertTrue(target.parent_path.startswith(category.parent_path), '%s -> %s' % (name, target.complete_name))
