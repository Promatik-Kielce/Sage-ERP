# Part of Odoo. See LICENSE file for full copyright and licensing details.

from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestRegistration(CalibrationCase):

    def test_seeded_measuring_root_is_metrology_managed(self):
        self.assertTrue(self.measuring.metrology_managed)
        self.assertTrue(self.calipers.metrology_managed)
        self.assertFalse(self.it.metrology_managed)

    def test_subcategories_follow_metrology_flag(self):
        caliper = self.env['maintenance.equipment'].create({'name': 'Caliper', 'category_id': self.calipers.id})
        self.assertTrue(caliper.metrology_managed)
        self.calipers.parent_id = self.it
        self.assertFalse(self.calipers.metrology_managed)
        self.assertFalse(caliper.metrology_managed)

    def test_new_items_are_unregistered_until_registered(self):
        caliper = self.env['maintenance.equipment'].create({'name': 'Caliper', 'category_id': self.calipers.id})
        self.assertFalse(caliper.registration_number)
        self.assertEqual(caliper.metrology_status, 'unregistered')
        laptop = self.env['maintenance.equipment'].create({'name': 'Laptop', 'category_id': self.it.id})
        self.assertFalse(laptop.metrology_status)

    def test_register_uses_category_defaults_and_method_prefix(self):
        Equipment = self.env['maintenance.equipment']
        caliper_1 = Equipment.create({'name': 'Caliper 1', 'category_id': self.calipers.id})
        caliper_2 = Equipment.create({'name': 'Caliper 2', 'category_id': self.calipers.id})
        ring = Equipment.create({'name': 'Ring', 'category_id': self.rings.id})
        tape = Equipment.create({'name': 'Tape measure', 'category_id': self.shop_tools.id})
        self._register(caliper_1 | caliper_2 | ring | tape)
        self.assertEqual(caliper_1.registration_number, 'WW-01')
        self.assertEqual(caliper_2.registration_number, 'WW-02')
        self.assertEqual(ring.registration_number, 'WZ-01')
        self.assertEqual(tape.registration_number, 'WS-01')
        self.assertEqual((caliper_1.supervision_category, caliper_1.calibration_method, caliper_1.calibration_interval),
                         ('controlled', 'internal', 12))
        self.assertEqual((ring.supervision_category, ring.calibration_method, ring.calibration_interval),
                         ('reference', 'external', 24))
        self.assertEqual((tape.supervision_category, tape.calibration_method), ('indicator', False))
        self.assertEqual(caliper_1.metrology_status, 'pending')

    def test_register_overrides_category_defaults(self):
        caliper = self.env['maintenance.equipment'].create({'name': 'Caliper', 'category_id': self.calipers.id})
        self._register(caliper, calibration_method='external', calibration_interval=6)
        self.assertEqual(caliper.registration_number, 'WZ-01')
        self.assertEqual(caliper.calibration_interval, 6)

    def test_register_skips_numbers_already_used(self):
        Equipment = self.env['maintenance.equipment']
        Equipment.create({
            'name': 'Imported caliper', 'category_id': self.calipers.id, 'registration_number': 'WW-01',
            'supervision_category': 'controlled', 'calibration_method': 'internal',
        })
        caliper = Equipment.create({'name': 'Caliper', 'category_id': self.calipers.id})
        self._register(caliper)
        self.assertEqual(caliper.registration_number, 'WW-02')

    def test_reference_standards_must_be_calibrated_externally(self):
        ring = self.env['maintenance.equipment'].create({'name': 'Ring', 'category_id': self.rings.id})
        with self.assertRaises(ValidationError):
            self._register(ring, calibration_method='internal')

    def test_only_measuring_equipment_can_be_registered(self):
        laptop = self.env['maintenance.equipment'].create({'name': 'Laptop', 'category_id': self.it.id})
        with self.assertRaises(UserError):
            self._register(laptop)

    def test_reclassify_to_indicator_renumbers_and_keeps_old_number_in_history(self):
        caliper = self.env['maintenance.equipment'].create({'name': 'Caliper', 'category_id': self.calipers.id})
        self._register(caliper)
        self.assertEqual(caliper.registration_number, 'WW-01')
        # tracking compares with the first value of the transaction: close it as a real save would
        self.env.cr.precommit.run()
        self._register(caliper, supervision_category='indicator')
        self.assertEqual(caliper.registration_number, 'WS-01')
        self.assertFalse(caliper.calibration_method)
        self.env.cr.precommit.run()  # tracking values are written before commit
        old_numbers = caliper.message_ids.tracking_value_ids.filtered(
            lambda value: value.field_id.name == 'registration_number').mapped('old_value_char')
        self.assertIn('WW-01', old_numbers)

    def test_registered_item_keeps_its_number_when_registered_again(self):
        caliper = self.env['maintenance.equipment'].create({'name': 'Caliper', 'category_id': self.calipers.id})
        self._register(caliper)
        self._register(caliper, calibration_interval=24)
        self.assertEqual(caliper.registration_number, 'WW-01')
        self.assertEqual(caliper.calibration_interval, 24)

    def test_registration_number_unique_per_company(self):
        Equipment = self.env['maintenance.equipment']
        Equipment.create({'name': 'A', 'category_id': self.calipers.id, 'registration_number': 'WW-07'})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            Equipment.create({'name': 'B', 'category_id': self.calipers.id, 'registration_number': 'WW-07'})
            self.env.flush_all()

    def test_display_name_and_search_by_registration_number(self):
        caliper = self.env['maintenance.equipment'].create({
            'name': 'Suwmiarka cyfrowa', 'category_id': self.calipers.id, 'serial_no': 'SN-REG-1'})
        self._register(caliper)
        self.assertEqual(caliper.display_name, '[WW-01] Suwmiarka cyfrowa')
        self.assertIn(caliper, self.env['maintenance.equipment'].search([('display_name', 'ilike', 'WW-01')]))

    def test_range_display(self):
        caliper = self.env['maintenance.equipment'].create({
            'name': 'Caliper', 'category_id': self.calipers.id, 'range_min': 0, 'range_max': 200, 'resolution': 0.01})
        self.assertEqual(caliper.with_context(lang='en_US').range_display, '0–200 mm / 0.01 mm')
        meter = self.env['maintenance.equipment'].create({
            'name': 'Multimeter', 'category_id': self.shop_tools.id, 'range_note': '600 V AC/DC'})
        self.assertEqual(meter.range_display, '600 V AC/DC')
