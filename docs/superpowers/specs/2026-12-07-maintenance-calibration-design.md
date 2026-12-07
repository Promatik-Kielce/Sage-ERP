# Maintenance Calibration (ISO 9001 §7.1.5) + Equipment Catalog — Design Spec

**Date:** 2026-12-07
**Branch:** feature/maintenance-calibration
**Status:** Approved

---

## Context

The CNC manager supervises measuring equipment under ISO 9001 §7.1.5. The process is defined in Polish QMS documents in
`calibrationModuleDocuments/`:

- **P-07-01**: the procedure (roles, 3 supervision categories, register, labels, internal calibration, competence,
  non-conforming equipment, 5-year retention)
- **F-07-01**: the register (15 columns, 30 instruments: WZ-01..21 externally calibrated, WW-01..09 internally calibrated calipers)
- **F-07-02**: the training card and authorization to calibrate
- **F-07-03**: the protocol (6 type-specific templates in `Protokoły nasze/`)
- **IS-MW-01..09**: work instructions (calipers, external and internal micrometers, dial indicators, Trimos V7-700 height gauge,
  3-point and 2-point bore gauges, gauge blocks, plug gauges H7)
- **Wykaz suwmiarek**: about 70 employees in 4 departments who should each hold a caliper

Today this is all paper and Word/Excel. The register exists in two diverging copies (docx has 30 rows, xlsx has 1), due dates are tracked
by hand, and the protocols don't record the MPE or the reference standard used.

The Maintenance app holds 1210 items: tools, measuring instruments, PCs, machines and software licenses. Most of them sit in one flat catch-all
category, with no way to browse by type or holder.

**Goal:** a system that:
1. gives a categorized, visual inventory showing who holds what
2. runs the P-07-01 lifecycle with minimal typing (instruction-driven measurement entry, automatic MPE evaluation,
   auto-numbering, one-click F-07-01/02/03 and labels)
3. reminds people before calibrations fall due
4. is ISO 9001 §7.1.5 / §7.2 / §7.5 compliant (traceability, competence, immutable records, impact assessment)

## Requirements extracted from the documents

| Source | Requirement | System response |
|---|---|---|
| P-07-01 §2 | QM approves methods, authorizes staff, decides on unfit items; metrologist keeps the register, deadlines, calibrations, archive, labels; operators care for tools, report damage, never use overdue or unlabeled tools | 3 groups, reminders, withdraw flow |
| P-07-01 §3 | 3 supervision categories: **reference standard** (external accredited lab only), **controlled** (internal or external), **indicator** (no calibration, label "Tylko do celów wskaźnikowych", periodic visual and zero check, not allowed in QC records) | `supervision_category` drives method, label and check type |
| P-07-01 §4 | Registration number before use; register F-07-01; interval per item (6/12/24 months); status label with number and due date | Register wizard + sequences, register report and export, labels |
| P-07-01 §5 | Only F-07-02-authorized staff; 20 °C ± 2 °C; follow the IS instructions; F-07-03 with instrument and standard identification, results, MPE, verdict; keep for at least 5 years | Authorization check, environment check, standards traceability, immutable PDF |
| P-07-01 §6 | Unfit, damaged, dropped or overdue → withdraw with red label; QM and technologist assess impact on products since the last good calibration; re-inspection and corrective action | Withdraw + Impact assessment (ISO 7.1.5.2), including reverse impact of a failed standard |
| F-07-03 templates | Header, subject, type-specific results, 3 verdicts (**approved / approved with restriction / withdrawn**), performed by / approved by, `NN/YYYY` | Calibration record, 3-way result, approval step |
| IS-MW-01..09 | Standards, temperature tolerance (±0.5–2 °C), stabilization time (2–6 h), checklist, points, repetitions (1/3/5/10), MPE tables and formulas, hysteresis/repeatability/span criteria | Data-driven instruction: point templates + limit table + scheme |

### Document inconsistencies found (fix before the next audit; the system enforces one version)
1. P-07-01 cites `IS-WM-01…09` (§7) and `IS-01…IS-09` (§5), but the files are `IS-MW-01…09`.
2. P-07-01 allows only ZDATNY/NIEZDATNY, but F-07-03 has "DOPUSZCZONY Z OGRANICZENIEM", so P-07-01 should define restricted use.
3. The protocol templates have no form code or issue number, no MPE column, and no standard/certificate identification, all of which §5 requires.
   The year placeholder reads `/2006`, and the height-gauge template repeats "Pomiar nr1" three times.
4. F-07-01 data problems:
   - WZ-07..13 have the date `11.09.20026`.
   - WZ-16 and WZ-18..21 use the category "Narzędzie pomiarowe", which is not a P-07-01 category.
   - WZ-21 has the range `5-00mm`.
   - WZ-06 has the type `24080` vs `240080`.
5. IS-MW-05 calls its record "Świadectwo/Karta Wzorcowania Wewnętrznego" instead of F-07-03.
6. Points differ between instructions and templates:
   - IS-MW-05 requires up to 700 mm, but the protocol stops at 150 mm (the masters only cover 1–100 mm). Either restrict the Trimos
     to the verified range or extend the standards.
   - IS-MW-02 uses angular points (2.5/5.1/10.3/17.6/25), but the protocol uses 0/10/25/50…
   - The system seeds points from the **instructions**; they are editable data.

## Findings from the production export (`Sprzęt do konserwacji (maintenance.equipment).csv`, 1210 rows)

| Current category | Items | Content | Target |
|---|---|---|---|
| Wyposażenie Montażu | 995 | Hand tools (~600), power tools & batteries (~60), cutting/threading (~60), crimpers/strippers (~60), PPE (~20), **18 calipers**, **~53 tape measures/squares/levels/feeler gauges**, **19 multimeters/meters/voltage testers**, 2 laptops | Auto-categorization rules |
| Komputery / Drukarki | 71 | PCs `IT0xx`, terminals (ERP1–9, CNC1/2, HAAS1, CERTUS1/2), printers | Re-parent under IT hardware |
| Siemens TIA / SolidWorks / VPN FortiCient | 61/16/8 | Software licenses | Re-parent under Software & licenses |
| Park Maszynowy | 41 | Machines, 3D printers, **Trimos V7-700** | Stays a root; Trimos → Measuring ▸ Height gauges |
| Wzorcowanie | 8 | Master calipers, micrometers and indicators = **WZ-14..21** | Measuring ▸ by type |
| Akcesoria IT / Karty SIM | 6/1 | | Re-parent under IT hardware |
| *(none)* | 3 | Micrometers; "MICRO 225279" is probably a duplicate of WZ-20 | Measuring ▸ micrometers |

1096 items are assigned to 60 employees, 98 to departments. Only 157 have serial numbers, and quantities are embedded in names ("2SZT").
**ISO gaps:**
- There are 18 calipers, but only 9 are registered.
- WZ-01..13 (rings and gauge blocks) are not in the system.
- About 70 workshop measuring tools are unclassified.

There are no working gauge-block sets or plug gauges today, so IS-MW-08/09 are seeded but unused in v1.

## Decisions (confirmed with you, plus defaults I chose)
- **Overview:** an OWL dashboard. Tiles and lists open the **standard** kanban/list/pivot views, which get a hierarchical category sidebar with counters.
- **Two-step protocols:** the authorized performer confirms, then a manager approves, then the record and PDF are immutable. Bulk approval.
  - *Default:* the approver must be a different person. A company setting "Allow self-approval" (off) exists for emergencies, and its use is logged.
- **Numbering:**
  - registration `WZ-nn` external, `WW-nn` internal, `WS-nn` indicator
  - protocols `WW nn/yy` (yearly, no gaps)
  - indicator checks `WS nn/yy`, confirmed in a single step without approval (P-07-01 requires none)
- **Labels:** configurable, with an editable small-label paperformat plus an A4 sticker sheet.
- **Workshop measuring tools:** registered as **indicator** (WS-) with a yearly visual/zero check. The QM can reclassify single items.
- **Delivery order:** Foundation → Calibration → Dashboard.

---

## Architecture: two addons in `addons/`

```
maintenance ── hr_maintenance            (core, unchanged)
        │
maintenance_equipment_catalog   Stage 1 (foundation) + Stage 4 (overview dashboard)
        │
maintenance_calibration         Stages 2–3 (ISO 9001 §7.1.5 workflow + documents)
```
The catalog serves all 1210 items, including IT and licenses, and ships first. Calibration is an ISO layer on top of it. There is no
dependency on `stock_maintenance`: `location_id` is read in `holder_display` only if the field exists.

**Conventions** (model module: `addons/project_attachment_history`):
- Manifest: `'19.0.1.0.0'`, `'Sage-ERP'`, `'LGPL-3'`, `'Supply Chain/Maintenance'`, `application=False`.
- Each `.py` file starts with the `# Part of Odoo…` header.
- English strings with `_("…%(x)s", x=…)`, plus `.pot` and `pl.po`.
- Odoo 19 idioms: `models.Constraint`, `group_ids`, `from odoo.fields import Command, Domain`, `type='jsonrpc'`, and `res.groups.privilege`
  (pattern `addons/maintenance/security/maintenance.xml:3-16`).
- Tests: `TransactionCase` with `@tagged('post_install', '-at_install', '<module>')`.

---

## Module A: `maintenance_equipment_catalog` (depends `hr_maintenance`)

**A1. Category hierarchy** (`_inherit maintenance.equipment.category`). Copy `addons/hr/models/hr_department.py:15-43,77`, because
`name` is translatable (`maintenance.py:35`) and a stored path would freeze one language.
- `parent_id` (`ondelete='restrict'`, so it can't bypass the "has equipment" guard at `maintenance.py:62-66`), `child_ids`,
  `parent_path = fields.Char(index=True)` + `_parent_store = True` (backfilled automatically, `odoo/orm/models.py:3209-3259`)
- `_has_cycle()` constraint
- non-stored `complete_name` (`recursive=True`), `_rec_name = 'complete_name'`. `_search_display_name` matches the full path in
  Python (categories are few). Note: `_rec_names_search = ['name', 'parent_id']` builds its domain recursively without end
  (`RecursionError`), so it is not used. Cycles are rejected by the parent store itself (`UserError`) before the constraint runs.
- override `name_create` so quick-create doesn't write the computed field
- `_order = 'sequence, name'`, `sequence`, `icon` (Font Awesome)
- stored `root_id`, `equipment_count_total` (`child_of`)
- `_compute_display_name` honours `hierarchical_naming=False` (used by the search panel, `addons/web/models/models.py:1645`)
- **No `active` field**: archived parents would orphan subtrees. Empty legacy categories are deleted instead.

**A2. Equipment** (`_inherit`):
- `_rec_names_search = ['name', 'serial_no']`
- stored `root_category_id`
- computed `holder_display` (employee → department → location if installed → "—")
- the search view's `<field name="category_id" operator="child_of"/>` and the `filter_domain` gain serial and model

**A3. Views** (inherit `maintenance.hr_equipment_view_search/_kanban/_tree`):
- `<searchpanel>` with `category_id` (hierarchical, `enable_counters`, `limit="0"`) and `department_id` (`select="multi"`, counters, **no domain**
  because a domain disables all counters, `search_arch_parser.js:394`). Selecting a parent filters by `child_of` and parent counters include
  descendants (`search_model.js:1535`, `models.py:1447-1477`).
- The kanban card shows category path, holder avatar, serial and location. It is not grouped by category by default (`group_expand` would show every category).
- The list adds category, holder and serial as optional columns.
- New pivot/graph views; `maintenance.hr_equipment_action.view_mode` becomes `kanban,list,pivot,graph,form`.
- Category list (sequence handle, path) and form (parent, icon, smart button).

**A4. Auto-categorization** (splits the 995-item catch-all with preview):
- `normalize()` and `match()` are pure functions. Matching is case- and diacritics-insensitive, **maps `ł`→`l`** (NFKD does not), collapses
  tabs, and matches at the **start of a word**, so "miar" never hits "Suwmiarka".
- Model `maintenance.equipment.category.rule`:
  - `sequence`, `keywords` (stems), optional `source_category_ids`, `target_category_id`
  - The first match wins.
  - A source category is needed for ambiguous words: "Szlifierka" is a tool in Montaż but a machine in Park Maszynowy; "Drukarka" is a
    printer in IT but a 3D printer in machines.
  - A rule with only a source category moves everything in it.
- Wizard `maintenance.equipment.categorize.wizard`: scope (selected records or chosen source categories) → preview lines (item, current →
  proposed, rule, ☑ apply), plus a list of unmatched items.
  - It **warns when moving items that have `equipment_properties` values**, because those values are dropped when the category changes
    (`odoo/orm/fields_properties.py:332-393`).
  - Apply writes in batch.
- Seed rules (noupdate): about 35 stems cover 997 of 1006 items in the export.
  - Hand tools: śrubokręt, wkrętak, klucz, komplet/zestaw kluczy/imbus/torx/nasadek, szczypce, kombinerki, obcinaczki, obcęgi,
    młotek, pilnik, imadło, ścisk, grzechotka, nóż, tapeciak, latarka, lusterko…
  - Electrical assembly: ściągacz izolacji, praska, zaciskarka, Harting
  - Power tools: wkrętarka, ładowarka, bateria, akumulator, szlifierka (with Montaż as the source), lutownica, opalarka, pistolet do kleju
  - Cutting & threading: wiertło, gwintownik, pogłębiacz, rozwiertak, brzeszczot, uchwyt do gwintowania
  - PPE: okulary, słuchawki ochronne, nauszniki
  - IT: laptop, komputer
  - Measuring stems (suwmiar, mikrometr, czujnik, wysokościomierz, miara/miarka, kątownik, poziomica, szczelinomierz, multimetr, miernik,
    próbnik) ship in **Module B**, because they target its categories. "próbnik" comes before "śrubokręt".
- Seed tree (noupdate, **with `company_id` = main company**; company-less categories break the core test
  `maintenance/tests/test_maintenance_multicompany.py:101`):
  - Roots: *Measuring instruments*, *Tools* (Hand tools, Electrical assembly tools, Power tools & batteries, Cutting & threading, PPE),
    *IT hardware*, *Software & licenses*.
  - Existing production categories are **re-parented** during onboarding, not duplicated.
  - Category attributes (license key, seats, CPU/RAM) use the built-in `equipment_properties` on **leaf** categories, since definitions
    don't inherit (`fields_properties.py:95`).

**A5. Overview dashboard** (Stage 4). Client action `maintenance_equipment_catalog.overview`, menu *Maintenance ▸ Overview*,
`static/src/overview/`. Pattern: `addons/stock_account/static/src/stock_valuation/stock_valuation_report.js` (ControlPanel,
`standardActionServiceProps`, orm and action services).
- One RPC, `maintenance.equipment.get_overview_data()`, which Module B extends via `super()`. It returns:
  - root tiles (icon, total, assigned/unassigned), an "Uncategorized" tile
  - departments and top employees
  - search results across item, serial, registration number and person
- Clicks call a server method that returns `_for_xml_id('maintenance.hr_equipment_action')` with a domain and context
  `searchpanel_default_category_id` (supported at `search_model.js:1414`).
  - `doAction(xmlid, {domain})` ignores the domain.
  - Tiles with 0 items are disabled, because the panel falls back to "All" (`search_model.js:1395`).
- Cards come from `registry.category('maintenance_equipment_catalog.overview_cards')`. Bars are plain CSS, with no Chart.js and no CDN.

---

## Module B: `maintenance_calibration` (depends `maintenance_equipment_catalog`, `mail`, `hr`)

### B1. Data model
**Category** (`_inherit`):
- `metrology_managed` (default from the parent)
- `default_supervision_category`, `default_calibration_method`, `default_calibration_interval`
- `calibration_instruction_id`

Seed measuring subcategories:
- Calipers ↔ IS-MW-01
- External micrometers ↔ 02
- Internal micrometers ↔ 03
- Dial indicators ↔ 04
- Height gauges ↔ 05
- 3-pt bore gauges ↔ 06
- 2-pt bore gauges ↔ 07
- Gauge blocks ↔ 08/external
- Master rings (external)
- Plug gauges ↔ 09
- Electrical measuring instruments and Workshop measuring tools (indicator ↔ IS-WS-01 periodic check)

**Equipment** (`_inherit`; a "Metrology" tab, shown only when `metrology_managed`):

| Field | Purpose |
|---|---|
| `metrology_managed` | Related to the category, stored |
| `registration_number` | Unique per company (`models.Constraint`). Assigned **only by the Register wizard**, never on create, so bulk recategorization doesn't consume numbers |
| `supervision_category` (`reference`/`controlled`/`indicator`), `calibration_method` (`internal`/`external`), `calibration_instruction_id`, `calibration_interval` (months), `external_lab_id` | Defaults from the category. Reference forces external |
| `manufacturer`, `range_min`/`range_max`/`resolution` (mm), `range_note` (non-dimensional, e.g. "600 V"), `class_code` (0/1/2, 2P/3P), `nominal_size`, `certified_value`, `limit_override_um` | Register columns + engine inputs. `certified_value` (e.g. ring 24.997) is used when the item acts as a standard |
| `last_calibration_date`, `next_calibration_date`, `last_certificate_ref`, `fitness_state` (fit/restricted/unfit), `restriction_note` | **Plain tracked fields** written only by `_sync_calibration_summary()` (on approve, revoke, withdraw). This is safe for onboarding import, where `readonly=False` computes could wipe imported values |
| `metrology_status` | Stored compute using `context_today`: `unregistered` / `pending` (never calibrated, not usable) / `valid` / `due_soon` / `overdue` (treated as withdrawn) / `at_lab` / `withdrawn`. Pattern: `addons/hr/models/hr_employee.py:515-533` |
| `display_name` | "[WW-01] Suwmiarka cyfrowa". `_rec_names_search` and the search view `filter_domain` add `registration_number` |

The responsible user is the core `technician_user_id` (the "Technik" field), with the company default as fallback.

**Instruction**, `maintenance.calibration.instruction` (seed IS-MW-01..09 + IS-WS-01 "Periodic check of indicator tools"):
- `code`, `name`, `revision`, `valid_from`
- `content_html`: the instruction text converted from the docx and shown at the point of use (ISO 7.5.3), plus the original file attached
- `method_text` (printed on the protocol)
- `scheme`: deviation | comparison | limits | dial | check
- `reading_unit` (mm/µm), `readings_per_point`
- environment: `temp_tolerance`, `stabilization_hours`, `humidity_required`
- `decision_rule_u` (|E| + U ≤ MPE)
- `standard_ids`
- `point_ids` (line templates): `line_type` measure|repeatability|manual|visual, `section` external|internal|depth|go|nogo|general,
  label, nominal, `relative_to_range_start`, `standard_id`, readings. Generated only if the nominal falls within the range.
- `limit_ids`: `kind` error|repeatability|span|hysteresis|local|manual, section, `basis` range_max|nominal, from/to (mm),
  `resolution_max`, `class_code`, `fixed_um` + `per_mm_um`. The first match wins. The Trimos formula is 2 + 0.0025·L.

How each instruction maps onto the model:

| Instr. | Scheme | Lines | Limits |
|---|---|---|---|
| 01 calipers | deviation | ext 0..200 (≤ max range), internal 20, depth 20, visual, manual parallelism | range × resolution bands; internal +10 µm |
| 02 ext. micrometers | deviation | 2.5/5.1/10.3/17.6/25.0 relative to range start | 4/5/6 µm by range |
| 03 int. micrometers | deviation, 3 readings | one per ring standard (its certified value) | range × class_code 2P/3P |
| 04 dial indicators | dial (r1 asc, r2 desc) | 5–6 points + repeatability ×5 | span 15, local 5, hysteresis 3, repeatability 3 µm |
| 05 Trimos | deviation, 3 readings, U | 6–8 points + repeatability ×10 + Ø ×5 + perpendicularity (manual) | 2+L/400; 1; 2; 8 µm |
| 06 3-pt bore gauges | deviation, 3 readings | 2–3 rings | 4–6 µm by range |
| 07 2-pt bore gauges | comparison | points + repeatability ×5 | 15/5 µm, 3/2 µm by resolution |
| 08 gauge blocks | comparison (µm) | one per block, copied from the previous calibration | 5 size bands × class 0/1/2 |
| 09 plug gauges | limits, 4 readings per side | Go, NoGo | entered on the line (H7 table deferred) |
| WS-01 check | check | visual, zero, label present | — |

**Protocol**, `maintenance.calibration` (mail.thread + activities):
- `calibration_type` internal|external|check
- `state`:
  - `draft` → (`at_lab` for external) → `confirmed` → `approved`
  - also `revoked` and `cancelled`
  - a check goes `draft` → `approved` on confirm
- Identification:
  - `name` from a sequence on confirm
  - `equipment_id` + related identification
  - `date`, `next_date`, `batch_ref`
  - `instruction_id` + code/revision snapshot
- People and place: `performer_id` (hr.employee) + matched `authorization_id`, `approver_id`/`approval_date`, `holder_snapshot`,
  `place` (default "Izba Pomiarowa")
- Conditions and standards:
  - `temperature`, `humidity`, `env_ok`, `stabilized`
  - `standard_ids` (any metrology item valid on `date`) + `standards_snapshot` (number, certificate, valid until)
- Results:
  - `line_ids`, `uncertainty_um`
  - dial aggregates (`span_um`, `hysteresis_um`, `local_um`)
  - `suggested_result`, `result` (fit/restricted/unfit), `restriction_note`
- External: `lab_partner_id`, `sent_date`, `certificate_number`, certificate file, `certificate_accepted` (the approver verifies acceptance criteria)
- `protocol_attachment_id`

**Line**, `maintenance.calibration.line`:
- `line_type`, `section`, label, `standard_id`, `reference_value` (snapshot of the certified value or nominal; editable)
- **`r1..r10` are Char**: raw entry, `,` or `.`, format constraint, empty = not entered. Odoo 19 Float cannot be NULL:
  `odoo/orm/fields_numeric.py:130-147` and `addons/web/static/src/views/fields/parsers.js:53-74` turn empty into 0, so a missed
  comparator or dial reading would silently pass as 0.000.
- `readings_required` / `readings_entered`, `mean`, `error_um`, `limit_um` (overridable), `limit_low`/`limit_high` (limits scheme), `visual_ok`
- `result`: pass|fail|incomplete|n/a
- Columns beyond the record's maximum reading count are hidden (`column_invisible`).

All the math lives in **`models/calibration_engine.py`** as pure functions, so it can be tested without the ORM.

**Authorization**, `maintenance.calibration.authorization` (F-07-02):
- `name` `UP/%(range_year)s/nnn`
- `employee_id` + job/department snapshot, `trainer_id` + qualification, `training_date`
- `instruction_ids` (scope), `exam_result`, `trainer_remarks`
- `valid_from`, `revoked_date` + reason, `approved_by`, signed scan
- `_is_authorized(employee, instruction, date)`

**Impact assessment**, `maintenance.calibration.impact` (P-07-01 §6, ISO 7.1.5.2):
- `name` `NZ/%(range_year)s/nnn`, `equipment_id`, `calibration_id`
- `reason`: failed / damaged / dropped / overdue / other
- `period_start` (= last approved fit date) → `period_end`, `holder_snapshot`
- **`affected_calibration_ids`**: when a *standard* fails, every protocol that used it since its last good calibration
- `affected_products`, `risk`, `decision` (no impact / re-inspection / corrective action), `corrective_action`
- `assessor_ids`, `deadline`, `state` open → assessed → closed

### B2. Workflows (minimal typing)
1. **Register (F-07-01):**
   - Select one or many items in measuring categories and run the **Register wizard**. Supervision, method, instruction, interval and
     lab default from the category and can be edited.
   - It assigns WZ/WW/WS numbers. No-gap sequences loop until a free number is found, so imported WZ-14..21 are kept.
   - The status becomes `pending` (P-07-01 §4: not usable until calibrated).
   - The same wizard **reclassifies** items: downgrade to indicator (IS-MW-01 §6) or to a lower class (IS-MW-08). The old number stays in tracking.
   - New items can also be created in an editable "Register" list, or imported from XLSX with an import template (`get_import_templates`,
     pattern `addons/crm/models/crm_lead.py:2157`).
2. **Calibration session:**
   - Filter "Due ≤ 30 days", select, and run the **Plan calibration** wizard. It creates drafts with date, performer and `batch_ref`, and
     prints the *collection list* (what to collect from whom, by department) and blank *worksheets* (the protocol template rendered for drafts).
   - Lines are copied from this instrument's last approved protocol. Failing that, they come from the instruction points filtered by range, with
     limits from the table or `limit_override_um`.
   - The instruction text is shown in a tab.
   - The calibrator types readings, sees errors and ✓/✗ live, and gets a suggested verdict.
   - **Confirm** checks:
     - **blocking:** an authorization in scope on the date; every standard valid on the date; all lines complete; a note if restricted
     - **blocking as well** (decided during implementation): temperature missing or outside the instruction tolerance,
       humidity missing when the instruction requires it. Measurements made outside the conditions are not valid per the
       IS instructions, and a warning nobody reads would not protect the record.
   - It then numbers the protocol: `WW %(seq)02d/%(range_y)s`, `use_date_range`, `implementation='no_gap'`,
     `sequence_date=date`. **`%(y)s` would give today's year** (`odoo/addons/base/models/ir_sequence.py:206-264`).
   - Use the form pager to move to the next instrument.
3. **Approve** (manager, bulk server action):
   - It checks that the approver ≠ the performer (unless the setting allows it), locks the record, and runs `_sync_calibration_summary()`.
   - `activity_feedback` closes the due activities.
   - PDF generation is queued: a cron fired via `ir.cron._trigger()` renders with `report_pdf_no_attachment=True`, creates and links the
     attachment under the report's name, and uses `_commit_progress` (`ir_actions_report.py:826,1023`, `ir_cron.py:666,777`).
   - The report's `attachment="object._protocol_attachment_name()"` returns False unless the protocol is approved, so later prints reuse the frozen PDF.
   - **Reject** (confirmed → draft, with a reason).
4. **Corrections after approval:**
   - **Revoke** (manager, with a reason): the record is kept with its PDF, the state becomes `revoked`, the summary re-syncs from the previous
     protocol, and a new draft is created.
   - Deleting numbered protocols, their PDFs, or equipment with history is blocked; archive instead. This gives ≥ 5-year retention.
5. **External:**
   - **Send to lab** sets the status to `at_lab`; the standard can't be selected meanwhile.
   - **Register certificate**: number, date, PDF, verdict, certified values.
   - Approval requires `certificate_accepted`, and it **writes the `certified_value` back** (ring diameters used by IS-MW-03/06).
6. **Unfit / damaged / dropped / overdue:**
   - An unfit result, or **Withdraw** (wizard with a reason), sets `withdrawn` and offers the red label.
   - An **impact assessment** is created automatically, prefilled with the period and holders, plus the affected protocols if the item is a standard.
   - Options: repair → recalibrate; scrap (archive + `scrap_date`); reclassify as indicator.
7. **Indicator check** (IS-WS-01): a yearly single-step record (`WS nn/yy`); the label reads "TYLKO DO CELÓW WSKAŹNIKOWYCH".

### B3. Reminders
- **Daily cron:**
  - It recomputes `metrology_status` only for records near a boundary (`valid`/`due_soon` with next date ≤ today + lead).
  - For due_soon/overdue items it schedules activity type `mail_act_calibration_due` (`res_model` `maintenance.equipment`, pattern
    `addons/fleet/data/mail_activity_type_data.xml:4-9`) for the responsible user, with the deadline set to the next date.
  - Duplicates are avoided by searching existing activities once. `activity_reschedule` runs when the date moves (`mail_activity_mixin.py:359-477`).
  - The assignee gets an email automatically.
  - An item that becomes overdue gets a chatter post: "must not be used (P-07-01 §6)".
- **Settings** (`res.company` + `res.config.settings`): lead days (internal 30, external 60), default place ("Izba Pomiarowa"),
  allow self-approval, and label width/height in mm for the A4 sticker-sheet grid. The single-label size is its own editable paperformat.
  Changing the lead days recomputes all statuses.

### B4. Security
Privilege *Calibration* has three groups:
- **User:** read-only access to metrology equipment and protocols.
- **Technician:** creates and edits drafts and confirmations, and creates and edits metrology equipment.
- **Manager:** approve, reject, revoke, register, authorizations, instructions, impact assessments, settings.

Rules on `maintenance.equipment` use `[('metrology_managed','=',True)]`:
- a read rule for User
- a read/write/create rule for Technician (the base ACL is read-only, `maintenance/security/ir.model.access.csv:2`)

Group rules are OR-ed with the core "followed equipment" rule and AND-ed with the company rule (`odoo/addons/base/models/ir_rule.py:156-170`).
Approve, revoke and register also check the group in Python.

### B5. Documents (`report/`)
All documents render in `t-lang="o.company_id.partner_id.lang"`. Form codes and issues ("F-07-03 Wyd. 1") live in one shared footer
template that admins can edit.

| Report | Format | Notes |
|---|---|---|
| **F-07-01 Register** | A4 landscape (custom paperformat) | Exact 15 columns, printed from any list selection, so "Calipers – Dział montażu" replaces the Wykaz sheet. XLSX via the standard Export plus a shipped `ir.exports` "F-07-01" (pattern `addons/hr_timesheet/data/hr_timesheet_data.xml:32`) |
| **F-07-03 Protocol** + worksheet | A4 | Their layout: header and subject tables, results with **limit and ✓/✗**, standards with certificates, dial aggregates, 3 verdict boxes with X, performed/approved with names and timestamps. Must use `web.external_layout` inside `t-foreach docs` (`addons/web/views/report_templates.xml:345`) |
| **F-07-02 Authorization card** | A4 | Prefilled, with groups ticked [X] and signature lines |
| **Labels** | Small label paperformat (default 50×25 mm, editable) + A4 sheet (CSS grid sized from settings) | Status (reg. no. + "Ważne do"), red **NIEZDATNY / WYCOFANY Z UŻYCIA**, **TYLKO DO CELÓW WSKAŹNIKOWYCH**, restricted |
| Collection list, Impact assessment | A4 | Simple tables |

Implementation notes (Stage 3): label reports use `web.basic_layout`, table cells use `t-out="value or ''"` and
`t-field` inside a `<span>`; details in `docs/superpowers/plans/2026-12-07-maintenance-calibration-stage3.md`.

### B6. Calibration card on the dashboard (Stage 4)
- Status counts as coloured bars.
- The next 10 items due.
- Counts of protocols awaiting approval, items at the lab, and open impact assessments.
- Every number opens the filtered standard list.

---

## File layout
```
maintenance_equipment_catalog/
  models/ maintenance_equipment_category.py  maintenance_equipment.py  maintenance_categorization_rule.py  categorization.py (normalize/match)
  wizard/ maintenance_categorize_wizard.py (+ _views.xml)
  views/  category_views.xml  equipment_views.xml  categorization_rule_views.xml  overview_action.xml  menus.xml
  data/   maintenance_equipment_category_data.xml  maintenance_categorization_rule_data.xml   (noupdate)
  security/ ir.model.access.csv
  static/src/overview/ equipment_overview.{js,xml,scss}  overview_card_registry.js
  tests/  test_category_hierarchy.py  test_categorization.py  test_equipment_search.py  test_overview.py
  i18n/   maintenance_equipment_catalog.pot  pl.po
maintenance_calibration/
  models/ calibration_engine.py  maintenance_equipment.py  maintenance_equipment_category.py
          maintenance_calibration_instruction.py (+point, limit)  maintenance_calibration.py  maintenance_calibration_line.py
          maintenance_calibration_authorization.py  maintenance_calibration_impact.py  ir_attachment.py  res_company.py  res_config_settings.py
  wizard/ metrology_register_wizard.py  calibration_plan_wizard.py  equipment_withdraw_wizard.py  calibration_reason_wizard.py
  views/  equipment  calibration  instruction  authorization  impact  res_config_settings  menus
  report/ paperformat.xml  report_actions.xml  report_register.xml  report_protocol.xml  report_authorization.xml  report_labels.xml  report_collection_list.xml  report_impact.xml
  data/   ir_sequence_data.xml  mail_activity_type_data.xml  ir_cron_data.xml  calibration_instruction_data.xml  category_metrology_data.xml  categorization_rule_data.xml  ir_exports_data.xml
  security/ maintenance_calibration_security.xml  ir.model.access.csv
  static/src/overview/ calibration_card.{js,xml}   static/xls/f_07_01_register_import.xlsx
  tests/  common.py  test_engine.py  test_registration.py  test_calibration_flow.py  test_external.py  test_status_cron.py
          test_impact.py  test_security.py  test_reports.py  test_overview.py
  i18n/   maintenance_calibration.pot  pl.po
```

---

## Delivery stages and tasks (TDD: each task starts with a failing test)

**Task 0.** Create branch `feature/maintenance-calibration`. Save this design to
`docs/superpowers/specs/2026-12-07-maintenance-calibration-design.md` and the task plan to
`docs/superpowers/plans/2026-12-07-maintenance-calibration.md` (team format).

### Stage 1: Foundation (Module A) → Delivery 1
1. Scaffold and install on dev19.
2. Hierarchy. Tests:
   - `parent_path` backfilled, `child_of`, cycle raises, deleting a parent with children raises
   - search by parent name, leaf name under `hierarchical_naming=False`, quick-create works
3. Category views.
4. Seed tree (main company). Test: the core `/maintenance,/hr_maintenance` tests still pass.
5. Equipment search and search panel. Tests: `search_panel_select_range` parent counts equal the sum of children; search by serial.
6. Kanban, list, pivot. Test: `get_views` loads.
7. `normalize`/`match`. Tests: `ł`, tabs, word-start, priority, source filter.
8. Rule model and views + seed rules.
9. Wizard. Tests: only real changes proposed, apply, unticked lines untouched, unmatched items listed, property warning.
10. Polish i18n.
11. **Dev fixture:** create the 60 employees and import the CSV into a copy of dev19. Run the wizard on "Wyposażenie Montażu" and review the distribution.

### Stage 2: Calibration core (Module B) → Delivery 2 (with Stage 3)
1. Privilege, groups, ACL skeleton.
2. Metrology fields, category defaults, **Register wizard**. Tests:
   - prefix per method, skips taken numbers, unique per company
   - `[WW-01]` display, reclassification keeps the old number in tracking
3. Instruction, point and limit models + seed IS-MW-01..09 and IS-WS-01. Limit lookup tests:
   - caliper 0–200/0.01: 20 µm up to 150, 30 µm at 200
   - micrometer 25–50: 4 µm
   - Trimos L=350: 2.875 µm
   - gauge block class 1, 30 mm: 0.40 µm
   - override wins
4. `calibration_engine.py`, table-driven per scheme. Tests:
   - parsing (`10,02`, `-0.003`, rejects `1,2,3`, blank = incomplete)
   - mean/error, µm input, the limits scheme
   - dial span, hysteresis and local error; repeatability range
   - `|E|+U ≤ MPE`, suggested result
5. Calibration and line models; line generation (previous protocol vs template, relative points, standard value snapshot).
6. Authorization + `_is_authorized`. Tests: in scope, revoked, not yet valid.
7. Confirm guards + numbering. Test: 2026-12-31 vs 2027-01-02 get separate yearly counters.
8. Approve (bulk), reject, revoke, cancel, locking, delete guards, `_sync_calibration_summary`, approver ≠ performer.
9. External flow (at lab → certificate → approve writes `certified_value`); indicator check flow.
10. Status, cron, activities. Tests with `freeze_time`: transitions, no duplicate activities, reschedule, feedback on approval, overdue post.
11. Withdraw and impact assessment, including affected protocols of a failed standard.
12. Record rules. Tests:
    - a technician edits metrology items they don't follow but can't read other unfollowed equipment
    - a user is read-only
    - only a manager approves
13. Plan-calibration wizard; settings (changing lead days triggers a recompute).
14. Views and menus. Under *Maintenance ▸ Calibration*: Register, Protocols, To approve, Planning (calendar on next date),
    Authorizations, Impact assessments, Configuration (Instructions, Settings). Also: the equipment Metrology tab and buttons,
    search-panel sections for status and supervision, the kanban status badge and progress bar on `metrology_status`, and list decorations.

### Stage 3: Documents
1. Paperformats.
2. F-07-03 and worksheet. Tests: the HTML contains the key values; the attachment name is False unless approved.
3. PDF via cron on approval, with the attachment protected. Tests patch `_render_qweb_pdf`, since tests fall back to HTML (`ir_actions_report.py:1017`).
4. F-07-01, F-07-02, labels (4 variants), collection list, impact. Each gets a render test.
5. Polish i18n, including report texts.

### Stage 4: Dashboard → Delivery 3
1. `get_overview_data()`, respecting access rights; server-side navigation actions. Tests.
2. OWL client action and card registry. This is a manual check, because there is no local Chrome for tours.
3. Module B's calibration data and card, with tests. JS `_t` strings go into `pl.po`.

## Production onboarding (staging copy first, with a backup)
1. Install A.
   - Check production for existing property definitions on categories.
   - Re-parent: Komputery/Drukarki, Akcesoria IT and Karty SIM go under IT hardware; Siemens TIA, SolidWorks and VPN go under Software & licenses.
   - Run auto-categorize on "Wyposażenie Montażu", "Wzorcowanie", uncategorized items and the Trimos. Review the preview, apply, and
     delete the emptied legacy categories.
2. Install B.
   - Groups: the maintenance technician who approves = Manager; the current calibrator = Technician; QM = Manager.
   - Enter the F-07-02 authorizations of the current calibrators, then the settings.
3. Register import. **Order matters: import the paper register before registering anything with the wizard**, which hands
   out the next free numbers and would otherwise take the WZ-/WW- numbers of the paper register.
   The workbook `calibrationModuleDocuments/onboarding/F-07-01_import.xlsx` (generated from the F-07-01 docx and the
   production export, Polish instructions inside) holds: sheet 1, the 13 instruments to create (verified with Odoo's
   importer); sheet 2, the 17 instruments already in production with the values to set; sheet 3, 24 discrepancies
   found in the paper register (typos, the KH616 / KH61616 serial, a probable duplicate of WZ-20, ...).
   - I'll generate an import XLSX from the F-07-01 docx (30 rows) with the typos fixed and flagged.
   - Items already in production (WZ-14..21, WW-01..09 among the 18 calipers) are matched by exporting them **with External ID**, filling
     the metrology columns, and re-importing. WZ-01..13 are created new.
   - The remaining calipers and the ~70 workshop tools go through the Register wizard in bulk (WW / WS).
4. Print labels and go live. Reminders and the dashboard work from day one.

## Verification
```bash
# throwaway DB (auto-created) incl. the core suites at risk
.venv/bin/python odoo-bin -d calib_test --addons-path=addons -i maintenance_calibration --test-enable \
  --test-tags=/maintenance_equipment_catalog,/maintenance_calibration,/maintenance,/hr_maintenance --stop-after-init --http-port=8079
# single test:  --test-tags=/maintenance_calibration:TestCalibrationEngine.test_height_gauge
# dev19 install/upgrade (ignore known 'hr.employee.hours.balance.line has no table')
.venv/bin/python odoo-bin -d dev19 --addons-path=addons -u maintenance_equipment_catalog,maintenance_calibration --stop-after-init
# i18n: --addons-path must come first; export pot, merge into pl.po, check, load
.venv/bin/python odoo-bin --addons-path=addons i18n export -d dev19 -l pot maintenance_calibration
msgmerge --update addons/maintenance_calibration/i18n/pl.po addons/maintenance_calibration/i18n/maintenance_calibration.pot
msgfmt -c -o /dev/null addons/maintenance_calibration/i18n/pl.po
.venv/bin/python odoo-bin -d dev19 --addons-path=addons -u maintenance_calibration --i18n-overwrite --load-language=pl_PL --stop-after-init
ruff check addons/maintenance_equipment_catalog addons/maintenance_calibration
```
**Manual end-to-end in pl_PL**, on dev19 with the CSV fixture:
1. Sidebar tree and counts; auto-categorize preview.
2. Register calipers in bulk (WW numbers).
3. Plan a session, then calibrate with IS-MW-01 including one out-of-tolerance reading: ✗, unfit, withdrawn, impact created.
4. Recalibrate as fit, confirm without an authorization (blocked), add F-07-02, confirm, and approve as a second user. The PDF is frozen,
   dates and status update, and the record is locked.
5. Print F-07-01, F-07-03, F-07-02 and labels. Render them with `pdftoppm` and inspect the layout.
6. Run the external cycle on a WZ ring (certified value written back).
7. Run the crons from *Settings ▸ Technical ▸ Scheduled Actions*: activities created without duplicates, overdue post.
8. Dashboard: tiles → filtered views, zero-count tiles disabled, person search.

## Deliberately deferred (YAGNI for v1)
- H7 / ISO 1938 plug-gauge limit table and gauge-block set composition. No such items exist yet; lines are copied from the previous protocol.
- Master-block corrections, uncertainty budgets, thermal correction.
- QR codes on labels (the barcode widget also drops non-ASCII values, `ir_qweb_fields.py:794`).
- Weekly digest email (activities already email the assignee) and operator self-service.
- License-expiry reminders; a quantity field for "2SZT" items (data cleanup).
- Holder history beyond chatter tracking; interval optimization.
