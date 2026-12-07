# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestSecurity(CalibrationCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Equipment = cls.env['maintenance.equipment']
        cls.caliper = Equipment.create({'name': 'Suwmiarka', 'category_id': cls.calipers.id})
        cls.laptop = Equipment.create({'name': 'Laptop', 'category_id': cls.it.id})

    def test_technician_maintains_measuring_equipment_they_do_not_follow(self):
        caliper = self.caliper.with_user(self.technician_user)
        caliper.write({'manufacturer': 'INSIZE', 'serial_no': 'SN-SEC-1'})
        self.assertEqual(caliper.manufacturer, 'INSIZE')
        new = self.env['maintenance.equipment'].with_user(self.technician_user).create({
            'name': 'Mikrometr', 'category_id': self.calipers.id})
        self.assertTrue(new.metrology_managed)

    @mute_logger('odoo.addons.base.models.ir_rule')
    def test_technician_does_not_see_other_equipment(self):
        with self.assertRaises(AccessError):
            self.laptop.with_user(self.technician_user).read(['name'])
        with self.assertRaises(AccessError):
            self.env['maintenance.equipment'].with_user(self.technician_user).create({
                'name': 'Monitor', 'category_id': self.it.id})

    @mute_logger('odoo.addons.base.models.ir_rule', 'odoo.models')
    def test_user_reads_only(self):
        caliper = self.caliper.with_user(self.reader_user)
        self.assertEqual(caliper.name, 'Suwmiarka')
        with self.assertRaises(AccessError):
            caliper.write({'manufacturer': 'X'})
        with self.assertRaises(AccessError):
            self.env['maintenance.calibration'].with_user(self.reader_user).create({'equipment_id': self.caliper.id})

    @mute_logger('odoo.models')
    def test_only_managers_register_equipment(self):
        with self.assertRaises(AccessError):
            self.env['maintenance.metrology.register.wizard'].with_user(self.technician_user).create({
                'equipment_ids': [(6, 0, self.caliper.ids)]})
