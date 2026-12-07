# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Maintenance Equipment Catalog',
    'version': '19.0.1.0.0',
    'category': 'Supply Chain/Maintenance',
    'summary': 'Category tree, sidebar navigation and rule-based categorization for equipment',
    'description': """
Maintenance Equipment Catalog
=============================

Makes a large equipment base (tools, measuring instruments, IT hardware,
software licenses, machines) easy to browse:

* Equipment categories become a tree (e.g. ``Tools / Hand Tools``).
* The equipment kanban, list, pivot and graph views get a sidebar with the
  category tree and the departments, both with item counts. Selecting a parent
  category shows everything below it.
* Categorization rules map name keywords to a category, and the
  *Auto-categorize* wizard previews and applies them in bulk.
* *Maintenance / Overview*: a dashboard with one tile per main category, the
  departments and people holding equipment, and a search on items and people.
  Every element opens the standard views. Other modules add cards to it.
""",
    'author': 'Sage-ERP',
    'license': 'LGPL-3',
    'depends': ['hr_maintenance'],
    'data': [
        'security/ir.model.access.csv',
        'data/maintenance_equipment_category_data.xml',
        'data/maintenance_equipment_category_rule_data.xml',
        'views/maintenance_equipment_category_views.xml',
        'views/maintenance_equipment_views.xml',
        'views/maintenance_equipment_category_rule_views.xml',
        'wizard/maintenance_equipment_categorize_wizard_views.xml',
        'views/maintenance_equipment_catalog_menus.xml',
        'views/maintenance_equipment_overview_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'maintenance_equipment_catalog/static/src/overview/*.scss',
            'maintenance_equipment_catalog/static/src/overview/*.xml',
            'maintenance_equipment_catalog/static/src/overview/*.js',
        ],
    },
    'installable': True,
    'application': False,
}
