# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'maintenance_equipment_catalog')
class TestCategorizeWizard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Category = cls.env['maintenance.equipment.category']
        cls.catch_all = Category.create({'name': 'Assembly Catch-all'})
        cls.machines = Category.create({'name': 'Machine Park'})
        cls.measuring = Category.create({'name': 'Measuring Test'})
        cls.tools = Category.create({'name': 'Tools Test'})
        cls.hand = Category.create({'name': 'Hand Test', 'parent_id': cls.tools.id})
        cls.power = Category.create({'name': 'Power Test', 'parent_id': cls.tools.id})

        # Isolate from the seeded rules: only the rules below are active.
        Rule = cls.env['maintenance.equipment.category.rule']
        Rule.search([]).active = False
        Rule.create({'sequence': 5, 'keywords': 'suwmiar, próbnik', 'target_category_id': cls.measuring.id})
        Rule.create({
            'sequence': 20, 'keywords': 'szlifierka', 'target_category_id': cls.power.id,
            'source_category_ids': [Command.set(cls.catch_all.ids)],
        })
        Rule.create({'sequence': 50, 'keywords': 'śrubokręt, klucz', 'target_category_id': cls.hand.id})

        Equipment = cls.env['maintenance.equipment']
        cls.caliper = Equipment.create({'name': 'SUWMIARKA INSIZE', 'category_id': cls.catch_all.id})
        cls.tester_screwdriver = Equipment.create({'name': 'ŚRUBOKRĘT PRÓBNIK NAPIĘCIA', 'category_id': cls.catch_all.id})
        cls.wrenches = Equipment.create({'name': 'Klucze STAHLWILLE', 'category_id': cls.catch_all.id})
        cls.grinder = Equipment.create({'name': 'SZLIFIERKA MAKITA', 'category_id': cls.catch_all.id})
        cls.organizer = Equipment.create({'name': 'Organizer', 'category_id': cls.catch_all.id})
        cls.surface_grinder = Equipment.create({'name': 'Szlifierka magnetyczna 1', 'category_id': cls.machines.id})
        cls.wrench_in_hand = Equipment.create({'name': 'Klucz płaski 17', 'category_id': cls.hand.id})

    def _preview(self, **values):
        wizard = self.env['maintenance.equipment.categorize.wizard'].create(values)
        wizard.action_preview()
        return wizard

    def test_rule_needs_keywords_or_source(self):
        with self.assertRaises(ValidationError):
            self.env['maintenance.equipment.category.rule'].create({
                'keywords': ' , ', 'target_category_id': self.hand.id,
            })

    def test_preview_uses_first_matching_rule(self):
        wizard = self._preview(source_category_ids=[Command.set(self.catch_all.ids)])
        proposed = {line.equipment_id: line.proposed_category_id for line in wizard.line_ids}
        self.assertEqual(proposed[self.caliper], self.measuring)
        # "próbnik" (sequence 5) wins over "śrubokręt" (sequence 50)
        self.assertEqual(proposed[self.tester_screwdriver], self.measuring)
        self.assertEqual(proposed[self.wrenches], self.hand)
        self.assertEqual(proposed[self.grinder], self.power)
        self.assertEqual(wizard.unmatched_equipment_ids, self.organizer)
        self.assertEqual(wizard.state, 'preview')

    def test_source_category_restricts_rule(self):
        wizard = self._preview(source_category_ids=[Command.set((self.catch_all | self.machines).ids)])
        self.assertIn(self.surface_grinder, wizard.unmatched_equipment_ids)
        self.assertNotIn(self.surface_grinder, wizard.line_ids.equipment_id)

    def test_source_categories_include_subcategories(self):
        wizard = self._preview(source_category_ids=[Command.set(self.tools.ids)])
        self.assertFalse(wizard.line_ids, "the wrench already sits in its target category")
        self.assertFalse(wizard.unmatched_equipment_ids)

    def test_uncategorized_scope(self):
        loose = self.env['maintenance.equipment'].create({'name': 'suwmiarka luzem'})
        wizard = self._preview(include_uncategorized=True)
        self.assertEqual(wizard.line_ids.equipment_id, loose)

    def test_apply_moves_only_ticked_lines(self):
        wizard = self._preview(source_category_ids=[Command.set(self.catch_all.ids)])
        wizard.line_ids.filtered(lambda line: line.equipment_id == self.wrenches).apply = False
        wizard.action_apply()
        self.assertEqual(self.caliper.category_id, self.measuring)
        self.assertEqual(self.grinder.category_id, self.power)
        self.assertEqual(self.wrenches.category_id, self.catch_all)

    def test_proposed_category_can_be_overridden(self):
        wizard = self._preview(equipment_ids=[Command.set(self.caliper.ids)])
        wizard.line_ids.proposed_category_id = self.hand
        wizard.action_apply()
        self.assertEqual(self.caliper.category_id, self.hand)

    def test_active_ids_become_scope(self):
        wizard = self.env['maintenance.equipment.categorize.wizard'].with_context(
            active_model='maintenance.equipment', active_ids=self.caliper.ids).create({})
        self.assertEqual(wizard.equipment_ids, self.caliper)
        self.assertEqual(wizard.equipment_count, 1)

    def test_properties_warning(self):
        self.catch_all.equipment_properties_definition = [
            {'name': 'vendor_code', 'type': 'char', 'string': 'Vendor Code'},
        ]
        self.caliper.equipment_properties = {'vendor_code': 'X1'}
        wizard = self._preview(equipment_ids=[Command.set((self.caliper | self.grinder).ids)])
        warned = wizard.line_ids.filtered('has_properties')
        self.assertEqual(warned.equipment_id, self.caliper)
        self.assertTrue(wizard.properties_warning)
