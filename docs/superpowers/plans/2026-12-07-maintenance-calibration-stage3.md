# Maintenance Calibration — Stage 3 (Documents) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** Stage 3 implemented 2026-12-07 — 112 module tests (149 with the catalog and core maintenance suites) green; every document rendered with wkhtmltopdf on the production export and inspected.

**Goal:** Print the QMS documents from the system: F-07-03 protocol (+ blank worksheet), F-07-01 register, F-07-02 training card and authorization, status labels (label printer and A4 sheet), collection list and impact assessment; archive the approved protocol PDF unchanged.

**Architecture:** QWeb PDF reports in `maintenance_calibration/report/`, styles in `static/src/scss/calibration_report.scss` (`web.report_assets_common`). Documents render in the company language (`company.partner_id.lang`) so that a PDF archived by the background job is never English. Approval triggers `ir_cron_calibration_protocol_pdf`, which renders with `report_pdf_no_attachment` and links the attachment; the report's `attachment` expression (`_protocol_attachment_name`, False until approved) makes every reprint reuse the frozen file. `ir.attachment` refuses to delete it.

**Tech Stack:** Odoo 19 QWeb reports, wkhtmltopdf 0.12.6, `report.paperformat`, `ir.cron._trigger()`.

## Tasks
- [x] Tests first (`tests/test_reports.py`): content of each document, worksheet without readings, attachment name only when approved, cron archives once (patched `_render_qweb_pdf`), archived PDF undeletable, register rows keep 15 cells with empty values.
- [x] Paper formats: A4 landscape (register), 50 × 25 mm label, A4 sheet (zero side margins).
- [x] Protocol + worksheet share one template (`worksheet` flag); dial summary, decision rule, three verdict boxes, performer / authorization / approver, form reference footer (`report_qms_form_reference`, issue editable).
- [x] Register, labels (variants valid / restricted / unfit / indicator / pending), collection list grouped by holder, F-07-02 card with the instrument groups ticked, impact assessment.
- [x] `ir.exports` "F-07-01 Register" template for the Excel export.
- [x] Polish translation of all document texts, worded after the company forms.

## Gotchas found while rendering (kept for future reports)
- `t-field` is refused on `<td>` in Odoo 19 (“QWeb widgets do not work correctly on 'td' elements”): wrap it in a `<span>`.
- `t-out` with a False value **drops the whole element**: on table cells write `t-out="value or ''"`, otherwise the columns shift (regression test `test_register_rows_keep_all_columns_when_values_are_empty`).
- A report without a `div.article` is passed to wkhtmltopdf without the layout that links the report CSS: use `web.basic_layout` for label reports.
- The PDF body is a Bootstrap `.container`: cancel its padding (as `product` label sheets do) so that fixed-size labels fill the A4 width.
- `ir.cron._commit_progress()` commits even outside a cron run: not usable in code that tests call.
