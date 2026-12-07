# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import TransactionCase, tagged

from odoo.addons.maintenance_equipment_catalog.models.categorization import (
    matches,
    normalize,
    parse_keywords,
)


@tagged('post_install', '-at_install', 'maintenance_equipment_catalog')
class TestCategorizationText(TransactionCase):

    def test_normalize_strips_polish_accents_and_l_stroke(self):
        self.assertEqual(normalize('ŚRUBOKRĘT Łączący żółć'), 'srubokret laczacy zolc')

    def test_normalize_collapses_separators(self):
        self.assertEqual(normalize('Wysokościomierz\tV7-700'), 'wysokosciomierz v7 700')
        self.assertEqual(normalize('`Laptop MSI'), 'laptop msi')
        self.assertEqual(normalize(False), '')

    def test_parse_keywords(self):
        self.assertEqual(parse_keywords('Klucz, ściągacz izolacji ,, '), ['klucz', 'sciagacz izolacji'])
        self.assertEqual(parse_keywords(False), [])

    def test_matches_only_at_word_start(self):
        text = normalize('SUWMIARKA INSIZE')
        self.assertTrue(matches(text, ['suwmiar']))
        self.assertFalse(matches(text, ['miar']))

    def test_matches_inflections_and_phrases(self):
        self.assertTrue(matches(normalize('KOMPLET KLUCZY PŁASKICH'), ['klucz']))
        self.assertTrue(matches(normalize('ŚCIĄGACZ IZOLACJI NEO'), ['sciagacz izolacji']))
        self.assertFalse(matches(normalize('ŚCIĄGACZ NEO'), ['sciagacz izolacji']))
