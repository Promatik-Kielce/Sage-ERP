# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Maintenance Calibration',
    'version': '19.0.1.0.0',
    'category': 'Supply Chain/Maintenance',
    'summary': 'ISO 9001 supervision of measuring equipment: register, calibration protocols, authorizations, reminders',
    'description': """
Maintenance Calibration
=======================

Supervision of monitoring and measuring equipment (ISO 9001 §7.1.5), following
the company procedure P-07-01:

* Register (F-07-01): measuring equipment gets a registration number by
  calibration method (WZ external, WW internal, WS indicator tools), a
  supervision category, a calibration interval and a status.
* Calibration protocols (F-07-03) driven by the work instructions IS-MW-01..09:
  the measuring points and limits come from the instruction, readings are typed
  as they are read, errors and the verdict are computed.
* Only employees with a valid authorization (F-07-02) for the instruction can
  confirm an internal calibration, and only with valid reference standards; a
  second person approves, after which the protocol is locked.
* External calibrations are tracked from sending to the lab to the accepted
  certificate.
* Withdrawn or failed equipment opens an impact assessment on the products
  measured since the last good calibration.
* Daily reminders: due and overdue equipment gets an activity for its
  responsible person.
""",
    'author': 'Sage-ERP',
    'license': 'LGPL-3',
    'depends': ['maintenance_equipment_catalog', 'mail', 'hr'],
    'data': [
        'security/maintenance_calibration_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/maintenance_equipment_category_data.xml',
        'data/calibration_instruction_data.xml',
        'data/maintenance_equipment_category_metrology_data.xml',
        'data/mail_activity_type_data.xml',
        'data/ir_cron_data.xml',
        'wizard/calibration_wizard_views.xml',
        'views/maintenance_calibration_impact_views.xml',
        'views/maintenance_calibration_views.xml',
        'views/maintenance_equipment_views.xml',
        'views/maintenance_calibration_instruction_views.xml',
        'views/maintenance_calibration_authorization_views.xml',
        'views/res_config_settings_views.xml',
        'views/maintenance_calibration_menus.xml',
        'data/ir_exports_data.xml',
        'report/calibration_paperformat.xml',
        'report/report_calibration_protocol.xml',
        'report/report_calibration_documents.xml',
        'report/calibration_report_actions.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'maintenance_calibration/static/src/overview/*.xml',
            'maintenance_calibration/static/src/overview/*.js',
        ],
        'web.report_assets_common': [
            'maintenance_calibration/static/src/scss/calibration_report.scss',
        ],
    },
    'installable': True,
    'application': False,
}
