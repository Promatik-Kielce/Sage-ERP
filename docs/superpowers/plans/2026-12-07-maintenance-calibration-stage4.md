# Equipment Overview Dashboard — Stage 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Status:** Stage 4 implemented 2026-12-07: 158 tests green (both modules + core maintenance suites); `web.assets_backend` builds with both components. The OWL screens could not be clicked through here (no Chrome for tours): check them in the browser.

**Goal:** One screen (*Maintenance ▸ Overview*) that shows what the company owns and who holds it, plus the calibration health, and opens the standard filtered views (with the category sidebar) on every click.

**Architecture:** OWL client action `maintenance_equipment_catalog.overview` (module A) fed by one RPC `maintenance.equipment.get_overview_data()`; navigation goes through `get_overview_action(kind, res_id)` which returns a full action dict built on `maintenance.hr_equipment_action` (a plain `doAction(xmlid, {domain})` would drop the domain). A search box calls `search_overview(term)`. Extra cards come from the registry `maintenance_equipment_catalog.overview_cards`: module B registers a calibration card and extends the three Python methods with `super()`. All counts use the user's access rights. No Chart.js: plain CSS bars.

**Tech Stack:** Odoo 19 OWL (`@odoo/owl`, `useService('orm'|'action')`, `useDebounced`), `_read_group`, Bootstrap 5.

## Tasks
- [x] A, tests first (`tests/test_overview.py`): tiles per root category with totals including subcategories, assigned / unassigned, uncategorized tile, department and holder lists, access rights respected, actions for category / uncategorized / department / employee, search by serial and by person.
- [x] A, implement the three methods; client action, menu *Maintenance ▸ Overview*, OWL component + template + SCSS.
- [x] B, tests first (`tests/test_overview.py`): calibration block only for calibration users (status counts, next due list ordered, to approve, at lab, open impact assessments, unregistered), actions for status / to approve / impacts.
- [x] B, implement the `super()` extensions and the calibration card component.
- [x] Bundle check: `web.assets_backend` compiles with both modules (no transpile errors); Polish translations of JS / template strings.
