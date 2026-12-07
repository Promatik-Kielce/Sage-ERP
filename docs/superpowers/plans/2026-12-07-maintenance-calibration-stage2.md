# Maintenance Calibration — Stage 2 (Calibration Core) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Status:** Stage 2 implemented 2026-12-07: 101 module tests (138 with the catalog and core maintenance suites) green; smoke-tested on the production export (105 measuring items sorted, registered and planned).

**Goal:** Run the P-07-01 lifecycle in Odoo: register measuring equipment (WZ/WW/WS numbers), calibrate it against data-driven IS-MW instructions with automatic limit evaluation, enforce F-07-02 authorizations and standard traceability, approve with four eyes, withdraw/assess impact, and remind before due dates.

**Architecture:** New addon `maintenance_calibration` on top of `maintenance_equipment_catalog`. All arithmetic lives in the pure module `models/calibration_engine.py`; ORM models only gather values and call it. Instructions (points + limit table) are data, seeded from IS-MW-01..09. Statuses are stored computes refreshed by a daily cron that also schedules activities.

**Tech Stack:** Odoo 19 ORM, `ir.sequence` date ranges, `mail.activity`, `ir.cron`, `odoo.tests.TransactionCase`, `freezegun`.

**Spec:** `docs/superpowers/specs/2026-12-07-maintenance-calibration-design.md` (Module B). Documents (PDF reports, labels) are Stage 3; dashboards are Stage 4.

**Test command:** `.venv/bin/python odoo-bin -d calib_test --addons-path=addons -i maintenance_calibration --test-enable --test-tags=/maintenance_calibration --stop-after-init --http-port=8079` (then `-u`).

---

## File Map

| File | Responsibility |
|---|---|
| `models/calibration_engine.py` | Pure: `parse_reading`, `line_outcome`, `dial_aggregates`, `find_limit`, `suggested_result` |
| `models/maintenance_equipment_category.py` | `metrology_managed` (follows parent), metrology defaults |
| `models/maintenance_equipment.py` | Register fields, `metrology_status`, `_sync_calibration_summary`, actions, cron, activities |
| `models/maintenance_calibration_instruction.py` | Instruction + point templates + limit rows |
| `models/maintenance_calibration.py` | Protocol record: workflow, guards, numbering, line generation |
| `models/maintenance_calibration_line.py` | Readings (Char) and computed outcome |
| `models/maintenance_calibration_authorization.py` | F-07-02 and `_is_authorized` |
| `models/maintenance_calibration_impact.py` | Impact assessment (incl. protocols affected by a failed standard) |
| `models/res_company.py`, `models/res_config_settings.py` | Lead days, default place, self-approval, responsible |
| `wizard/metrology_register_wizard.py` | Register / reclassify with WZ/WW/WS numbers |
| `wizard/calibration_plan_wizard.py` | Batch drafts for a session |
| `wizard/equipment_withdraw_wizard.py` | Withdraw from use + impact |
| `wizard/calibration_reason_wizard.py` | Reject / revoke / cancel with a reason |
| `data/*.xml` | Sequences, activity type, cron, measuring subcategories + rules, instructions IS-MW-01..09 + IS-WS-01 |
| `security/*` | Privilege, User/Technician/Manager groups, ACL, record rules |
| `views/*` | Equipment Metrology tab + Register list/search, protocol, instruction, authorization, impact, settings, menus |

## Tasks

### Task 1: Scaffold + security skeleton
- [x] Manifest (depends `maintenance_equipment_catalog`, `mail`, `hr`), privilege `res_groups_privilege_calibration`, groups `group_calibration_user` ⊂ `group_calibration_technician` ⊂ `group_calibration_manager`.

### Task 2: Engine (pure functions) — `tests/test_engine.py`
- [x] `parse_reading`: `'10,02'`→10.02, `' -0.003 '`→-0.003, `''`/`False`→None, `'1,2,3'`/`'abc'`/`'nan'`→ValueError.
- [x] `line_outcome` per scheme: deviation (mean−reference in µm, pass if |E|+U ≤ limit), comparison (readings are differences, mm or µm), dial (r1 ascending error, |r1−r2| hysteresis), limits (every reading within [low, high]), repeatability (range), manual (value in µm), visual (ok/nok); missing reading → incomplete; missing limit → incomplete.
- [x] `dial_aggregates`: span incl. implicit zero point, max hysteresis, local error over ≤ 0.1 mm steps.
- [x] `find_limit`: caliper 0.01 → 20 µm at 150, 30 µm at 200; 0.05 → 50 µm; internal section +10; micrometer 25–50 → 4; 75–100 → 5; Trimos L=350 → 2.875; gauge block class 1, 30 mm → 0.40; class filter; resolution window; no match → None.
- [x] `suggested_result`: incomplete > unfit > fit.

### Task 3: Category + equipment register fields + Register wizard — `tests/test_registration.py`
- [x] Children inherit `metrology_managed`; equipment `metrology_managed` related/stored.
- [x] Wizard applies category defaults (overridable), numbers by method: external `WZ-01`, internal `WW-01`, indicator `WS-01`; skips numbers already used (imported `WZ-14`); reference forces external; reclassify internal → indicator gives a WS number and tracks the old one; unique per company; display `[WW-01] Name`; search by registration number.

### Task 4: Instructions + seed data — `tests/test_instructions.py`
- [x] Models + seed IS-MW-01..09 and IS-WS-01 (points, limits, content). Seeded caliper instruction gives the expected limits through `_find_limit`.

### Task 5: Protocol + lines — `tests/test_calibration_lines.py`
- [x] Draft creation generates lines: from the last approved protocol of the same instrument, else from instruction points filtered by range (relative points shifted by range start; standard points use the standard's certified value); default standards from the instruction.
- [x] Line outcome/limits computed through the engine; `max_readings`; suggested result; dial aggregates on the header.

### Task 6: Authorization — `tests/test_authorization.py`
- [x] `_is_authorized` true in scope and validity window; false when revoked, before `valid_from`, out of scope, or draft.

### Task 7: Confirm — `tests/test_calibration_flow.py`
- [x] Blocks: missing authorization, standard not valid on the date (overdue / withdrawn / at lab), incomplete lines, missing result, restricted without note, temperature outside the instruction tolerance or missing, humidity missing when required.
- [x] Numbers `WW 01/26`; yearly counters (2026-12-31 vs 2027-01-02); snapshots (instruction code/revision, standards with certificate and validity, authorization).

### Task 8: Approve / reject / revoke / cancel / locks
- [x] Manager only; approver ≠ performer unless the company allows it; approval updates the equipment summary (dates, certificate ref, fitness, restriction) and closes due activities; unfit → withdrawn + impact assessment; locked records refuse edits; reject keeps the number; revoke keeps the record, re-syncs from the previous protocol and opens a new draft; delete only for unnumbered drafts; equipment with protocols cannot be deleted.

### Task 9: External + indicator check flows
- [x] Send to lab → `at_lab` status (and the standard is refused meanwhile); certificate data required to confirm; approval needs `certificate_accepted` and writes `certified_value` back. Check (IS-WS-01): numbered `WS nn/yy`, approved on confirm, no authorization needed.

### Task 10: Status + cron + activities — `tests/test_status_cron.py`
- [x] Status transitions with `freeze_time`: pending → valid → due_soon (lead 30 internal / 60 external) → overdue; withdrawn; unregistered; at_lab. Cron recomputes, posts once when overdue, schedules one activity per item for the responsible user, reschedules when the date moves, approval closes it.

### Task 11: Withdraw + impact — `tests/test_impact.py`
- [x] Withdraw sets unfit with reason, creates an impact with `period_start` = last fit protocol date and holder snapshot; for a failed standard, lists protocols that used it since then; indicator items get no impact record.

### Task 12: Security — `tests/test_security.py`
- [x] Technician edits metrology equipment they don't follow, cannot read unfollowed IT equipment; user reads only; only managers approve/register.

### Task 13: Plan wizard + settings
- [x] Session wizard creates one draft per selected item with type by supervision/method, shared `batch_ref`; changing lead days recomputes statuses.

### Task 14: Views, menus, translations
- [x] Views load (`get_views`), menus under *Maintenance ▸ Calibration*; `.pot` + `pl.po`.
