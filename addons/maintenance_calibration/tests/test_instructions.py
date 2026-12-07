# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestInstructions(CalibrationCase):

    def _instruction(self, code):
        return self.env['maintenance.calibration.instruction'].search([('code', '=', code)])

    def _equipment(self, **values):
        return self.env['maintenance.equipment'].create(dict({'name': 'Instrument', 'category_id': self.calipers.id}, **values))

    def test_all_instructions_are_seeded_with_content(self):
        codes = self.env['maintenance.calibration.instruction'].search([]).mapped('code')
        for code in ['IS-MW-0%d' % number for number in range(1, 10)] + ['IS-WS-01']:
            self.assertIn(code, codes)
        caliper_instruction = self._instruction('IS-MW-01')
        self.assertIn('Kryteria oceny', caliper_instruction.content_html)
        self.assertEqual(caliper_instruction.display_name, 'IS-MW-01 Wzorcowanie wewnętrzne suwmiarek')

    def test_caliper_limits(self):
        instruction = self._instruction('IS-MW-01')
        caliper = self._equipment(range_max=200, resolution=0.01)
        self.assertEqual(instruction._find_limit('error', 'external', 150, caliper), 20)
        self.assertEqual(instruction._find_limit('error', 'external', 200, caliper), 30)
        self.assertEqual(instruction._find_limit('error', 'internal', 20, caliper), 30)

    def test_micrometer_limit_follows_instrument_range(self):
        micrometer = self._equipment(range_min=25, range_max=50, resolution=0.01)
        self.assertEqual(self._instruction('IS-MW-02')._find_limit('error', 'external', 27.5, micrometer), 4)

    def test_internal_micrometer_limit_depends_on_type(self):
        instruction = self._instruction('IS-MW-03')
        self.assertEqual(instruction._find_limit('error', 'internal', 20, self._equipment(range_max=30, class_code='3P')), 4)
        self.assertEqual(instruction._find_limit('error', 'internal', 20, self._equipment(range_max=30)), 5)

    def test_height_gauge_limits(self):
        instruction = self._instruction('IS-MW-05')
        trimos = self._equipment(range_max=711, resolution=0.0001)
        self.assertAlmostEqual(instruction._find_limit('error', 'external', 350, trimos), 2.875)
        self.assertEqual(instruction._find_limit('repeatability', 'general', 100, trimos), 1)
        self.assertEqual(instruction._find_limit('repeatability', 'diameter', 0, trimos), 2)

    def test_gauge_block_limit_by_class(self):
        working_set = self._equipment(class_code='1')
        self.assertAlmostEqual(self._instruction('IS-MW-08')._find_limit('error', 'external', 30, working_set), 0.40)

    def test_dial_indicator_limits_need_matching_resolution(self):
        instruction = self._instruction('IS-MW-04')
        self.assertEqual(instruction._find_limit('span', 'general', 0, self._equipment(resolution=0.01)), 15)
        self.assertIsNone(instruction._find_limit('span', 'general', 0, self._equipment(resolution=0.001)))

    def test_manufacturer_limit_overrides_error_limits_only(self):
        instruction = self._instruction('IS-MW-04')
        precise = self._equipment(resolution=0.001, limit_override_um=4)
        self.assertEqual(instruction._find_limit('error', 'external', 1, precise), 4)
        self.assertIsNone(instruction._find_limit('repeatability', 'general', 5, precise))

    def test_seeded_categories_link_instructions(self):
        ref = self.env.ref
        self.assertEqual(ref('maintenance_calibration.equipment_category_calipers').calibration_instruction_id.code, 'IS-MW-01')
        self.assertEqual(ref('maintenance_calibration.equipment_category_height_gauges').calibration_instruction_id.code, 'IS-MW-05')
        workshop = ref('maintenance_calibration.equipment_category_workshop')
        self.assertEqual(workshop.default_supervision_category, 'indicator')
        self.assertEqual(workshop.calibration_instruction_id.code, 'IS-WS-01')
        rings = ref('maintenance_calibration.equipment_category_master_rings')
        self.assertEqual((rings.default_supervision_category, rings.default_calibration_method), ('reference', 'external'))
        self.assertTrue(rings.metrology_managed)

    def test_measuring_rules_pick_the_subcategory(self):
        ref = self.env.ref
        match = self.env['maintenance.equipment.category.rule'].search([])._get_matcher()
        expectations = {
            'SUWMIARKA INSIZE': 'equipment_category_calipers',
            'Mikrometr wewnętrzny MICRO 190313600': 'equipment_category_micrometers_internal',
            'Mikrometr zewnętrzny ATORN HG83314': 'equipment_category_micrometers_external',
            'mikrometr': 'equipment_category_micrometers_external',
            'Czujnik Kafer AAX159228K': 'equipment_category_dial_indicators',
            'Wysokościomierz\tV7-700': 'equipment_category_height_gauges',
            'MULTIMETR FLUKE': 'equipment_category_electrical',
            'ŚRUBOKRĘT PRÓBNIK NAPIĘCIA': 'equipment_category_electrical',
            'KĄTOWNIK 150X100': 'equipment_category_workshop',
            'MIARA 3M KING TONY': 'equipment_category_workshop',
        }
        for name, xmlid in expectations.items():
            equipment = self.env['maintenance.equipment'].new({'name': name})
            self.assertEqual(match(equipment).target_category_id, ref('maintenance_calibration.' + xmlid), name)
