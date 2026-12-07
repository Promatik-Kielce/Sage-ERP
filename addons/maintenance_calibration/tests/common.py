# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.tests import TransactionCase


class CalibrationCase(TransactionCase):
    """ Users, employees and a small metrology category tree:

        Measuring instruments (seeded root, metrology managed)
        ├── Calipers Test      -> controlled, internal, 12 months
        ├── Rings Test         -> reference standards, external, 24 months
        └── Shop Tools Test    -> indicator tools, 12 months
        IT Test                -> not metrology managed
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.technician_user = cls._create_user('calib_technician', 'maintenance_calibration.group_calibration_technician')
        cls.manager_user = cls._create_user('calib_manager', 'maintenance_calibration.group_calibration_manager')
        cls.second_manager_user = cls._create_user('calib_manager_2', 'maintenance_calibration.group_calibration_manager')
        cls.reader_user = cls._create_user('calib_reader', 'maintenance_calibration.group_calibration_user')
        Employee = cls.env['hr.employee']
        cls.technician = Employee.create({'name': 'Daniel Calibrator', 'user_id': cls.technician_user.id})
        cls.manager = Employee.create({'name': 'Paweł Approver', 'user_id': cls.manager_user.id})
        cls.holder = Employee.create({'name': 'Michał Holder'})

        Category = cls.env['maintenance.equipment.category']
        cls.measuring = cls.env.ref('maintenance_equipment_catalog.equipment_category_measuring')
        cls.calipers = Category.create({
            'name': 'Calipers Test', 'parent_id': cls.measuring.id,
            'default_supervision_category': 'controlled', 'default_calibration_method': 'internal',
            'default_calibration_interval': 12,
        })
        cls.rings = Category.create({
            'name': 'Rings Test', 'parent_id': cls.measuring.id,
            'default_supervision_category': 'reference', 'default_calibration_method': 'external',
            'default_calibration_interval': 24,
        })
        cls.shop_tools = Category.create({
            'name': 'Shop Tools Test', 'parent_id': cls.measuring.id,
            'default_supervision_category': 'indicator', 'default_calibration_interval': 12,
        })
        cls.it = Category.create({'name': 'IT Test'})

    @classmethod
    def _create_user(cls, login, group_xmlid):
        return cls.env['res.users'].create({
            'name': login.replace('_', ' ').title(),
            'login': login,
            'email': '%s@example.com' % login,
            'group_ids': [Command.set([cls.env.ref('base.group_user').id, cls.env.ref(group_xmlid).id])],
        })

    @classmethod
    def _approved_protocol(cls, equipment, on_date, result='fit', standards=None):
        """ An approved protocol as history, without going through the workflow. """
        protocol = cls.env['maintenance.calibration'].create({
            'equipment_id': equipment.id,
            'date': on_date,
            'standard_ids': [Command.set(standards.ids if standards else [])],
        })
        protocol._write_unlocked({'state': 'approved', 'result': result, 'name': 'TEST %s' % protocol.id})
        equipment._sync_calibration_summary()
        return protocol

    @classmethod
    def _register(cls, equipment, **overrides):
        wizard = cls.env['maintenance.metrology.register.wizard'].with_context(
            active_model='maintenance.equipment', active_ids=equipment.ids).create(overrides)
        wizard.action_register()
        return equipment
