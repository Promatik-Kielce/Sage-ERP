# Maintenance Equipment Catalog — Stage 1 (Foundation) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Status:** Stage 1 implemented 2026-12-07 — 29 module tests + core maintenance/hr_maintenance suites green; seed rules cover 1007/1007 in-scope items of the production export.

**Goal:** Turn the flat equipment categories into a browsable tree with a sidebar (search panel) and add rule-based bulk categorization, so the 1210 production items can be organized.

**Architecture:** New addon `maintenance_equipment_catalog` (depends `hr_maintenance`). It `_inherit`s `maintenance.equipment.category` with `_parent_store` hierarchy (pattern `addons/hr/models/hr_department.py`), adds a `<searchpanel>` to the core equipment search view, and a `maintenance.equipment.category.rule` model + transient wizard that previews/apply category moves. Text matching lives in pure functions (`models/categorization.py`).

**Tech Stack:** Odoo 19 ORM, QWeb/XML views, `odoo.tests.TransactionCase`. Spec: `docs/superpowers/specs/2026-12-07-maintenance-calibration-design.md` (section "Module A").

**Commands used throughout** (run from repo root):
- Test DB run: `.venv/bin/python odoo-bin -d catalog_test --addons-path=addons -i maintenance_equipment_catalog --test-enable --test-tags=/maintenance_equipment_catalog --stop-after-init --http-port=8079 2>&1 | tail -30`
- Re-run after the DB exists: replace `-i` with `-u`.

---

## File Map

| File | Responsibility |
|---|---|
| `addons/maintenance_equipment_catalog/__manifest__.py`, `__init__.py` | Module declaration |
| `models/categorization.py` | Pure text helpers: `normalize`, `parse_keywords`, `matches` |
| `models/maintenance_equipment_category.py` | Hierarchy (`parent_id`, `parent_path`, `complete_name`, `root_id`, `icon`, `sequence`, `equipment_count_total`) |
| `models/maintenance_equipment.py` | `root_category_id`, `_rec_names_search` |
| `models/maintenance_equipment_category_rule.py` | Categorization rule model + `_get_matcher()` |
| `wizard/maintenance_equipment_categorize_wizard.py` (+ `_views.xml`) | Preview / apply wizard and its lines |
| `views/maintenance_equipment_category_views.xml` | Category form/list/search inherits |
| `views/maintenance_equipment_views.xml` | Search panel, kanban, list, pivot, graph, action view_mode |
| `views/maintenance_equipment_category_rule_views.xml` | Rule list/search/action |
| `views/maintenance_equipment_catalog_menus.xml` | Configuration menus |
| `data/maintenance_equipment_category_data.xml` | Seed tree (noupdate) |
| `data/maintenance_equipment_category_rule_data.xml` | Seed rules (noupdate) |
| `security/ir.model.access.csv` | ACL for rule + wizard models |
| `tests/test_categorization.py`, `test_category_hierarchy.py`, `test_equipment_search.py`, `test_categorize_wizard.py` | Tests |
| `i18n/maintenance_equipment_catalog.pot`, `i18n/pl.po` | Translations |

---

### Task 1: Scaffold the module

**Files:**
- Create: `addons/maintenance_equipment_catalog/__manifest__.py`, `__init__.py`, `models/__init__.py`, `wizard/__init__.py`, `tests/__init__.py`, `security/ir.model.access.csv`

- [x] **Step 1: Write the manifest**

```python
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
    ],
    'installable': True,
    'application': False,
}
```

- [x] **Step 2: Package files** — `__init__.py`: `from . import models` / `from . import wizard`; `models/__init__.py`, `wizard/__init__.py`, `tests/__init__.py` import their modules (added task by task). Each file starts with `# Part of Odoo. See LICENSE file for full copyright and licensing details.`

### Task 2: Text helpers (pure functions)

**Files:** Create `models/categorization.py`, `tests/test_categorization.py`

- [x] **Step 1: Failing tests**

```python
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
```

- [x] **Step 2: Run → FAIL** (ImportError). **Step 3: Implement**

```python
import re
import unicodedata

# NFKD leaves these letters intact, so they are mapped by hand.
_SPECIAL_LETTERS = str.maketrans({'ł': 'l', 'Ł': 'L', 'ø': 'o', 'Ø': 'O', 'đ': 'd', 'Đ': 'D', 'ß': 'ss'})
_SEPARATORS = re.compile(r'[^0-9a-z]+')


def normalize(text):
    if not text:
        return ''
    text = unicodedata.normalize('NFKD', text.translate(_SPECIAL_LETTERS))
    text = ''.join(char for char in text if not unicodedata.combining(char)).lower()
    return _SEPARATORS.sub(' ', text).strip()


def parse_keywords(keywords):
    stems = (normalize(keyword) for keyword in (keywords or '').split(','))
    return [stem for stem in stems if stem]


def matches(normalized_text, stems):
    padded = ' %s' % normalized_text
    return any(' %s' % stem in padded for stem in stems)
```

- [x] **Step 4: Run → PASS.**

### Task 3: Category hierarchy

**Files:** Create `models/maintenance_equipment_category.py`, `tests/test_category_hierarchy.py`

- [x] **Step 1: Failing tests** (setUpClass builds `Tools Test / Hand Test / Screwdrivers Test` + `IT Test`, equipment Hammer (hand), Screwdriver (screwdrivers), Laptop (IT))

```python
    def test_complete_name_and_display_name(self):
        self.assertEqual(self.screwdrivers.complete_name, 'Tools Test / Hand Test / Screwdrivers Test')
        self.assertEqual(self.screwdrivers.display_name, 'Tools Test / Hand Test / Screwdrivers Test')
        self.assertEqual(self.screwdrivers.with_context(hierarchical_naming=False).display_name, 'Screwdrivers Test')

    def test_root_follows_reparenting(self):
        self.assertEqual(self.screwdrivers.root_id, self.tools)
        self.assertEqual(self.eq_screw.root_category_id, self.tools)
        self.hand.parent_id = self.it
        self.assertEqual(self.screwdrivers.root_id, self.it)
        self.assertEqual(self.eq_screw.root_category_id, self.it)

    def test_cycle_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.tools.parent_id = self.screwdrivers

    def test_child_of_search_and_total_count(self):
        Equipment = self.env['maintenance.equipment']
        self.assertEqual(Equipment.search([('category_id', 'child_of', self.tools.id)]), self.eq_hand | self.eq_screw)
        self.assertEqual(self.tools.equipment_count_total, 2)
        self.assertEqual(self.screwdrivers.equipment_count_total, 1)

    def test_parent_with_children_cannot_be_deleted(self):
        with self.assertRaises(UserError):
            self.tools.unlink()

    def test_search_by_parent_name(self):
        found = self.env['maintenance.equipment.category'].search([('display_name', 'ilike', 'Hand Test')])
        self.assertIn(self.screwdrivers, found)

    def test_name_create(self):
        _category_id, display_name = self.env['maintenance.equipment.category'].name_create('Quick Test')
        self.assertEqual(display_name, 'Quick Test')
```

- [x] **Step 2: Run → FAIL. Step 3: Implement**

```python
class MaintenanceEquipmentCategory(models.Model):
    _inherit = 'maintenance.equipment.category'
    # ``name`` is translatable, so the path is computed on the fly instead of
    # being stored: a stored path would be frozen in one language.
    _rec_name = 'complete_name'
    _rec_names_search = ['name', 'parent_id']
    _parent_store = True
    _order = 'sequence, name'

    complete_name = fields.Char('Full Name', compute='_compute_complete_name', recursive=True)
    parent_id = fields.Many2one('maintenance.equipment.category', string='Parent Category', index=True, ondelete='restrict')
    child_ids = fields.One2many('maintenance.equipment.category', 'parent_id', string='Subcategories')
    parent_path = fields.Char(index=True)
    root_id = fields.Many2one('maintenance.equipment.category', string='Main Category',
        compute='_compute_root_id', recursive=True, store=True, index=True)
    sequence = fields.Integer(default=10)
    icon = fields.Char(help="Font Awesome icon class shown on the overview, e.g. fa-wrench.")
    equipment_count_total = fields.Integer('Equipment (incl. subcategories)', compute='_compute_equipment_count_total')

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name(self): ...          # "Parent / Child"
    @api.depends('parent_id.root_id')
    def _compute_root_id(self): ...                # parent's root, else itself
    @api.depends_context('hierarchical_naming')
    def _compute_display_name(self): ...           # leaf name when hierarchical_naming=False
    def _compute_equipment_count_total(self): ...  # one _read_group child_of, summed by parent_path prefix
    @api.constrains('parent_id') -> _has_cycle() -> ValidationError
    @api.ondelete(at_uninstall=False) -> UserError if child_ids outside self
    @api.model name_create -> create({'name': name})
```

- [x] **Step 4: Run → PASS.**

### Task 4: Equipment search, search panel and views

**Files:** Create `models/maintenance_equipment.py`, `views/maintenance_equipment_views.xml`, `views/maintenance_equipment_category_views.xml`, `tests/test_equipment_search.py`

- [x] **Step 1: Failing tests**

```python
    def test_search_panel_counts_include_subcategories(self):
        result = self.env['maintenance.equipment'].search_panel_select_range(
            'category_id', enable_counters=True,
            search_domain=[('id', 'in', (self.eq_hand | self.eq_screw | self.eq_it).ids)])
        values = {value['id']: value for value in result['values']}
        self.assertEqual(result['parent_field'], 'parent_id')
        self.assertEqual(values[self.tools.id]['__count'], 2)
        self.assertEqual(values[self.screwdrivers.id]['__count'], 1)
        self.assertEqual(values[self.screwdrivers.id]['display_name'], 'Screwdrivers Test')
        self.assertEqual(values[self.screwdrivers.id]['parent_id'], self.hand.id)

    def test_name_search_by_serial_number(self):
        caliper = self.env['maintenance.equipment'].create({'name': 'Caliper', 'serial_no': 'SN-CAT-123'})
        self.assertIn(caliper, self.env['maintenance.equipment'].search([('display_name', 'ilike', 'SN-CAT-123')]))

    def test_views_load(self):
        views = self.env['maintenance.equipment'].get_views(
            [(False, 'kanban'), (False, 'list'), (False, 'pivot'), (False, 'graph'), (False, 'search')])
        self.assertIn('searchpanel', views['views']['search']['arch'])
```

- [x] **Step 2: Run → FAIL. Step 3: Implement** `root_category_id = fields.Many2one(related='category_id.root_id', store=True)`, `_rec_names_search = ['name', 'serial_no']`; search view inherit: `category_id` `operator="child_of"`, group-by "Main Category", `<searchpanel view_types="kanban,list,pivot,graph">` with `category_id` (`icon="fa-sitemap" enable_counters="1" limit="false"`) and `department_id` (`select="multi" icon="fa-users" enable_counters="1"`); kanban shows category path; list adds `root_category_id`/`model` optional columns; new pivot (rows main category, cols department) and graph; override `maintenance.hr_equipment_action` `view_mode` to `kanban,list,pivot,graph,form`. Category views: form gets parent/icon/sequence and a stat button on `equipment_count_total`; list shows `complete_name` + total, `default_order="parent_path"`; search gets parent field + "Main Categories" filter.

- [x] **Step 4: Run → PASS.**

### Task 5: Categorization rules

**Files:** Create `models/maintenance_equipment_category_rule.py`, `views/maintenance_equipment_category_rule_views.xml`, `security/ir.model.access.csv`

- [x] **Step 1: Model**

```python
class MaintenanceEquipmentCategoryRule(models.Model):
    _name = 'maintenance.equipment.category.rule'
    _description = 'Equipment Categorization Rule'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    keywords = fields.Char(help="...")
    source_category_ids = fields.Many2many('maintenance.equipment.category',
        'maintenance_equipment_category_rule_source_rel', 'rule_id', 'category_id', string='Only From Categories')
    target_category_id = fields.Many2one('maintenance.equipment.category', string='Move To', required=True, ondelete='cascade')

    def _get_matcher(self):
        """ Return a function mapping an equipment record to the first rule of ``self`` that applies. """
```
Constraint: keywords or source categories required. Source categories match their subcategories (parent_path prefix).

- [x] **Step 2: ACL** — rule and wizard models: `maintenance.group_equipment_manager` full access.

### Task 6: Auto-categorize wizard

**Files:** Create `wizard/maintenance_equipment_categorize_wizard.py`, `wizard/maintenance_equipment_categorize_wizard_views.xml`, `tests/test_categorize_wizard.py`

- [x] **Step 1: Failing tests** (rules: `suwmiar, próbnik` → Measuring seq 5; `szlifierka` from Catch-all → Power seq 20; `śrubokręt, klucz` → Hand seq 50)

```python
    def test_preview_uses_first_matching_rule(self):
        wizard = self._preview(source_category_ids=[Command.set(self.catch_all.ids)])
        proposed = {line.equipment_id: line.proposed_category_id for line in wizard.line_ids}
        self.assertEqual(proposed[self.caliper], self.measuring)
        self.assertEqual(proposed[self.tester_screwdriver], self.measuring)  # próbnik before śrubokręt
        self.assertEqual(proposed[self.wrenches], self.hand)
        self.assertEqual(proposed[self.grinder], self.power)
        self.assertEqual(wizard.unmatched_equipment_ids, self.organizer)

    def test_source_category_restricts_rule(self):
        wizard = self._preview(source_category_ids=[Command.set((self.catch_all | self.machines).ids)])
        self.assertIn(self.surface_grinder, wizard.unmatched_equipment_ids)

    def test_no_line_when_already_in_target(self):
        wizard = self._preview(equipment_ids=[Command.set(self.wrench_in_hand.ids)])
        self.assertFalse(wizard.line_ids)
        self.assertFalse(wizard.unmatched_equipment_ids)

    def test_apply_moves_only_ticked_lines(self):
        wizard = self._preview(source_category_ids=[Command.set(self.catch_all.ids)])
        wizard.line_ids.filtered(lambda line: line.equipment_id == self.wrenches).apply = False
        wizard.action_apply()
        self.assertEqual(self.caliper.category_id, self.measuring)
        self.assertEqual(self.wrenches.category_id, self.catch_all)

    def test_active_ids_become_scope(self):
        wizard = self.env['maintenance.equipment.categorize.wizard'].with_context(
            active_model='maintenance.equipment', active_ids=self.caliper.ids).create({})
        self.assertEqual(wizard.equipment_ids, self.caliper)

    def test_properties_warning(self):
        self.catch_all.equipment_properties_definition = [{'name': 'vendor_code', 'type': 'char', 'string': 'Vendor Code'}]
        self.caliper.equipment_properties = {'vendor_code': 'X1'}
        wizard = self._preview(equipment_ids=[Command.set(self.caliper.ids)])
        self.assertTrue(wizard.line_ids.has_properties)
        self.assertTrue(wizard.properties_warning)
```

- [x] **Step 2: Run → FAIL. Step 3: Implement** — wizard fields `equipment_ids`, `equipment_count`, `source_category_ids`, `include_uncategorized`, `state` (scope/preview), `line_ids`, `unmatched_equipment_ids`, `properties_warning`; methods `action_preview`, `action_back`, `action_apply` (writes grouped by target), `_reopen`. Line fields `apply`, `equipment_id`, `current_category_id` (related), `proposed_category_id` (editable), `rule_id`, `has_properties`. Action bound to `maintenance.equipment` (list/kanban), restricted to `maintenance.group_equipment_manager`.

- [x] **Step 4: Run → PASS.**

### Task 7: Seed data + coverage check against the production export

**Files:** Create `data/maintenance_equipment_category_data.xml`, `data/maintenance_equipment_category_rule_data.xml`

- [x] Seed tree (noupdate, `company_id` = `base.main_company`, `technician_user_id` False): Measuring Instruments; Tools → Hand Tools, Electrical Assembly Tools, Power Tools and Batteries, Cutting and Threading Tools, Personal Protective Equipment; IT Hardware; Software and Licenses.
- [x] Seed rules (noupdate) in this order: measuring stems → Measuring Instruments (seq 5), electrical assembly (10), cutting & threading (15), power tools (20), PPE (25), IT (30), hand tools (50).
- [x] Coverage check: run the matcher over `calibrationModuleDocuments/Sprzęt do konserwacji (maintenance.equipment).csv` rows of "Wyposażenie Montażu", "Wzorcowanie", uncategorized and the Trimos; expect ≥ 98 % matched; adjust stems for any frequent unmatched names.

### Task 8: Menus

- [x] *Maintenance ▸ Configuration ▸ Categorization Rules* and *Auto-categorize Equipment* (equipment managers).

### Task 9: Polish translations

- [x] Export `.pot` (`.venv/bin/python odoo-bin --addons-path=addons i18n export -d catalog_test -l pot -o addons/maintenance_equipment_catalog/i18n/maintenance_equipment_catalog.pot maintenance_equipment_catalog`), write `pl.po` (header per `addons/account_fleet/i18n/pl.po`, Polish plural forms), load with `-u maintenance_equipment_catalog --i18n-overwrite --load-language=pl_PL`, verify `pl_PL` values in `ir_model_fields`/`ir_ui_view`/category names.

### Task 10: Full verification

- [x] Module + core suites: `--test-tags=/maintenance_equipment_catalog,/maintenance,/hr_maintenance` → all pass.
- [x] `ruff check addons/maintenance_equipment_catalog`.
- [x] Install on dev19 (`-i maintenance_equipment_catalog`), load the export CSV fixture into a copy DB, run the wizard on "Wyposażenie Montażu", check sidebar counts.
