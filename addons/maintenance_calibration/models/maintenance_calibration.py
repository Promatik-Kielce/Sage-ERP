# Part of Odoo. See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_date

from .calibration_engine import dial_aggregates, suggested_result

CALIBRATION_TYPES = [
    ('internal', 'Internal Calibration'),
    ('external', 'External Calibration'),
    ('check', 'Periodic Check'),
]
STATES = [
    ('draft', 'Draft'),
    ('at_lab', 'At Laboratory'),
    ('confirmed', 'To Approve'),
    ('approved', 'Approved'),
    ('revoked', 'Revoked'),
    ('cancelled', 'Cancelled'),
]
RESULTS = [
    ('fit', 'Approved for Use'),
    ('restricted', 'Approved with Restriction'),
    ('unfit', 'Withdrawn from Use'),
]
AGGREGATE_RESULTS = [('pass', 'Pass'), ('fail', 'Fail'), ('incomplete', 'Incomplete')]
# A paper protocol is only marked approved or not: each choice stands for one verdict.
PAPER_VERDICTS = [
    ('approved', 'Approved (fit for use)'),
    ('not_approved', 'Not Approved (withdrawn from use)'),
]
PAPER_VERDICT_RESULTS = {'approved': 'fit', 'not_approved': 'unfit'}
# A protocol is frozen once it leaves the draft: only these fields can still change.
WRITABLE_WHEN_CONFIRMED = {'certificate_accepted'}
WRITABLE_ALWAYS = {'protocol_attachment_id', 'message_main_attachment_id', 'impact_id'}
EDITABLE_STATES = ('draft', 'at_lab')
# Two standards are considered the same size when their nominals differ by less than this (mm).
NOMINAL_MATCH_TOLERANCE = 0.05


class MaintenanceCalibration(models.Model):
    _name = 'maintenance.calibration'
    _description = 'Calibration Protocol'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Number', default='/', readonly=True, copy=False, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    calibration_type = fields.Selection(
        CALIBRATION_TYPES, string='Type', compute='_compute_calibration_type', store=True, readonly=False,
        required=True, precompute=True)
    state = fields.Selection(STATES, default='draft', required=True, tracking=True, copy=False, index=True)
    equipment_id = fields.Many2one(
        'maintenance.equipment', required=True, index=True, ondelete='restrict', check_company=True,
        domain=[('metrology_managed', '=', True), ('registration_number', '!=', False)])
    registration_number = fields.Char(related='equipment_id.registration_number')
    category_id = fields.Many2one(related='equipment_id.category_id', store=True)
    serial_no = fields.Char(related='equipment_id.serial_no')
    model = fields.Char(related='equipment_id.model')
    manufacturer = fields.Char(related='equipment_id.manufacturer')
    range_display = fields.Char(related='equipment_id.range_display')
    instruction_id = fields.Many2one(
        'maintenance.calibration.instruction', string='Work Instruction',
        compute='_compute_instruction_id', store=True, readonly=False, precompute=True)
    scheme = fields.Selection(related='instruction_id.scheme')
    reading_unit = fields.Selection(related='instruction_id.reading_unit')
    decision_rule_u = fields.Boolean(related='instruction_id.decision_rule_u')
    instruction_content = fields.Html(related='instruction_id.content_html')
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    next_date = fields.Date(
        'Next Calibration', compute='_compute_next_date', store=True, readonly=False, precompute=True, tracking=True)
    batch_ref = fields.Char('Session', index='btree_not_null')
    performer_id = fields.Many2one(
        'hr.employee', string='Performed By', tracking=True,
        default=lambda self: self.env.user.employee_id, check_company=True)
    holder_snapshot = fields.Char('Holder', help="Department and person holding the equipment at calibration time.")
    place = fields.Char(default=lambda self: self.env.company.calibration_default_place)
    temperature = fields.Float('Temperature (°C)', digits=(4, 1))
    humidity = fields.Float('Humidity (%)', digits=(4, 1))
    stabilized = fields.Boolean('Temperature Stabilized')
    standard_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_calibration_standard_rel', 'calibration_id', 'equipment_id',
        string='Standards Used', domain=[('metrology_managed', '=', True), ('registration_number', '!=', False)])
    line_ids = fields.One2many('maintenance.calibration.line', 'calibration_id', string='Results', copy=True)
    max_readings = fields.Integer(compute='_compute_max_readings')
    uncertainty_um = fields.Float('Uncertainty U (µm)', digits=(12, 3))
    span_um = fields.Float('Error Span (µm)', digits=(12, 3), compute='_compute_dial_aggregates')
    hysteresis_um = fields.Float('Hysteresis (µm)', digits=(12, 3), compute='_compute_dial_aggregates')
    local_um = fields.Float('Local Error (µm)', digits=(12, 3), compute='_compute_dial_aggregates')
    span_limit_um = fields.Float(digits=(12, 3), compute='_compute_dial_aggregates')
    hysteresis_limit_um = fields.Float(digits=(12, 3), compute='_compute_dial_aggregates')
    local_limit_um = fields.Float(digits=(12, 3), compute='_compute_dial_aggregates')
    span_result = fields.Selection(AGGREGATE_RESULTS, compute='_compute_dial_aggregates')
    hysteresis_result = fields.Selection(AGGREGATE_RESULTS, compute='_compute_dial_aggregates')
    local_result = fields.Selection(AGGREGATE_RESULTS, compute='_compute_dial_aggregates')
    suggested_result = fields.Selection(
        RESULTS[:1] + RESULTS[2:] + [('incomplete', 'Incomplete')], compute='_compute_suggested_result')
    result = fields.Selection(RESULTS, string='Verdict', tracking=True, copy=False)
    restriction_note = fields.Char('Restriction', copy=False)
    note = fields.Html()
    # Paper protocol: filled in by hand away from the PC; the scan replaces the typed readings.
    paper_protocol = fields.Boolean(
        'Paper Protocol', copy=False, tracking=True,
        help="The calibration was recorded on paper: attach its scan and mark it approved or not, "
             "instead of typing the readings.")
    paper_file = fields.Binary('Scan', attachment=True, copy=False)
    paper_filename = fields.Char(copy=False)
    paper_verdict = fields.Selection(
        PAPER_VERDICTS, string='Paper Verdict', compute='_compute_paper_verdict', inverse='_inverse_paper_verdict')
    impact_id = fields.Many2one('maintenance.calibration.impact', string='Impact Assessment', copy=False, readonly=True)
    protocol_attachment_id = fields.Many2one(
        'ir.attachment', string='Archived Protocol', copy=False, readonly=True,
        help="PDF of the protocol as approved, kept unchanged (P-07-01 §5).")
    # Snapshots taken on confirmation, so the protocol keeps showing what was used.
    instruction_code = fields.Char(copy=False)
    instruction_revision = fields.Char(copy=False)
    standards_snapshot = fields.Text('Standards (as used)', copy=False)
    authorization_id = fields.Many2one('maintenance.calibration.authorization', copy=False, readonly=True)
    approver_id = fields.Many2one('res.users', string='Approved By', copy=False, readonly=True)
    approval_date = fields.Datetime(copy=False, readonly=True)
    self_approved = fields.Boolean(copy=False, readonly=True)
    # External calibration
    lab_partner_id = fields.Many2one(
        'res.partner', string='Laboratory', compute='_compute_lab_partner_id', store=True, readonly=False)
    sent_date = fields.Date('Sent to Lab', copy=False)
    certificate_number = fields.Char(copy=False, tracking=True)
    certificate_file = fields.Binary('Certificate', attachment=True, copy=False)
    certificate_filename = fields.Char(copy=False)
    certificate_accepted = fields.Boolean(
        'Certificate Reviewed', copy=False, tracking=True,
        help="The results of the certificate meet the requirements for this equipment (ISO 9001 §7.1.5.2).")
    certified_value = fields.Float(
        'New Certified Value (mm)', digits=(12, 5), copy=False,
        help="Actual size stated by the certificate; replaces the certified value of the standard on approval.")

    @api.depends('equipment_id')
    def _compute_calibration_type(self):
        for calibration in self:
            equipment = calibration.equipment_id
            if equipment.supervision_category == 'indicator':
                calibration.calibration_type = 'check'
            elif equipment.calibration_method == 'external':
                calibration.calibration_type = 'external'
            else:
                calibration.calibration_type = 'internal'

    @api.depends('equipment_id', 'calibration_type')
    def _compute_instruction_id(self):
        for calibration in self:
            if calibration.calibration_type == 'external':
                calibration.instruction_id = False
            else:
                calibration.instruction_id = calibration.equipment_id.calibration_instruction_id

    @api.depends('equipment_id')
    def _compute_lab_partner_id(self):
        for calibration in self:
            calibration.lab_partner_id = calibration.equipment_id.external_lab_id

    @api.depends('date', 'equipment_id.calibration_interval')
    def _compute_next_date(self):
        for calibration in self:
            interval = calibration.equipment_id.calibration_interval
            calibration.next_date = calibration.date and interval and calibration.date + relativedelta(months=interval)

    @api.depends('line_ids.readings_required', 'line_ids.line_type')
    def _compute_max_readings(self):
        for calibration in self:
            counts = [line.readings_required for line in calibration.line_ids if line.line_type in ('measure', 'repeatability')]
            calibration.max_readings = max(counts, default=1) or 1

    @api.depends('scheme', 'line_ids.error_um', 'line_ids.hysteresis_um', 'line_ids.result', 'line_ids.nominal',
                 'equipment_id.resolution', 'equipment_id.range_max')
    def _compute_dial_aggregates(self):
        for calibration in self:
            values = dict.fromkeys(
                ('span_um', 'hysteresis_um', 'local_um', 'span_limit_um', 'hysteresis_limit_um', 'local_limit_um'), 0.0)
            values.update(span_result=False, hysteresis_result=False, local_result=False)
            points = calibration.line_ids.filtered(lambda line: line.line_type == 'measure')
            if calibration.scheme == 'dial' and points:
                complete = all(line.result in ('pass', 'fail') for line in points)
                aggregates = dial_aggregates([(line.nominal, line.error_um, line.hysteresis_um) for line in points])
                for key in ('span', 'hysteresis', 'local'):
                    value = aggregates[key + '_um']
                    limit = calibration.instruction_id._find_limit(key, 'general', 0.0, calibration.equipment_id)
                    values[key + '_um'] = value or 0.0
                    values[key + '_limit_um'] = limit or 0.0
                    if value is None:
                        values[key + '_result'] = False
                    elif not complete or not limit:
                        values[key + '_result'] = 'incomplete'
                    else:
                        values[key + '_result'] = 'pass' if value <= limit + 1e-6 else 'fail'
            calibration.update(values)

    @api.depends('line_ids.result', 'span_result', 'hysteresis_result', 'local_result')
    def _compute_suggested_result(self):
        for calibration in self:
            results = [result for result in calibration.line_ids.mapped('result') if result != 'na']
            results += [result for result in (calibration.span_result, calibration.hysteresis_result,
                                              calibration.local_result) if result]
            calibration.suggested_result = suggested_result(results)

    @api.depends('result')
    def _compute_paper_verdict(self):
        verdicts = {result: verdict for verdict, result in PAPER_VERDICT_RESULTS.items()}
        for calibration in self:
            calibration.paper_verdict = verdicts.get(calibration.result, False)

    def _inverse_paper_verdict(self):
        # The form may send a recomputed (empty) paper verdict for a typed protocol: only a choice made
        # on a paper protocol sets the verdict, so a restricted result is never cleared by it.
        for calibration in self:
            if calibration.paper_protocol and calibration.paper_verdict:
                calibration.result = PAPER_VERDICT_RESULTS[calibration.paper_verdict]

    @api.constrains('paper_protocol', 'calibration_type')
    def _check_paper_protocol(self):
        if any(calibration.paper_protocol and calibration.calibration_type == 'external' for calibration in self):
            raise ValidationError(_(
                "An external calibration cannot be a paper protocol: attach the laboratory certificate instead."))

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    def write(self, vals):
        if not self.env.context.get('calibration_unlock'):
            for calibration in self:
                if calibration.state in EDITABLE_STATES:
                    continue
                allowed = WRITABLE_ALWAYS | (WRITABLE_WHEN_CONFIRMED if calibration.state == 'confirmed' else set())
                if set(vals) - allowed:
                    raise UserError(_(
                        "%(name)s is no longer editable (%(state)s). Ask a manager to reject or revoke it.",
                        name=calibration.name, state=calibration._get_state_label()))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_numbered(self):
        for calibration in self:
            if calibration.state != 'draft' or calibration.name != '/':
                raise UserError(_(
                    "%(name)s has a number and must be kept: cancel it instead of deleting it.", name=calibration.name))

    def _get_state_label(self):
        return dict(self._fields['state']._description_selection(self.env))[self.state]

    def _write_unlocked(self, vals):
        return self.with_context(calibration_unlock=True).write(vals)

    # ------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------

    def _check_manager(self):
        if not self.env.user.has_group('maintenance_calibration.group_calibration_manager'):
            raise UserError(_("Only a calibration manager can do this."))

    def action_send_to_lab(self):
        for calibration in self:
            if calibration.calibration_type != 'external' or calibration.state != 'draft':
                raise UserError(_("Only draft external calibrations can be sent to a laboratory."))
            calibration.write({'state': 'at_lab', 'sent_date': calibration.sent_date or fields.Date.context_today(self)})

    def action_confirm(self):
        for calibration in self:
            problems = calibration._get_confirm_problems()
            if problems:
                raise UserError(_("%(name)s cannot be confirmed:\n%(problems)s",
                                  name=calibration.equipment_id.display_name,
                                  problems='\n'.join('• %s' % problem for problem in problems)))
            values = {
                'state': 'confirmed',
                'instruction_code': calibration.instruction_id.code,
                'instruction_revision': calibration.instruction_id.revision,
                'standards_snapshot': calibration._get_standards_snapshot(),
                'authorization_id': calibration._get_authorization().id,
            }
            if calibration.calibration_type == 'external':
                values['name'] = calibration.certificate_number
            elif calibration.name == '/':
                sequence_code = 'maintenance.calibration.protocol.%s' % (
                    'check' if calibration.calibration_type == 'check' else 'internal')
                values['name'] = self.env['ir.sequence'].sudo().next_by_code(sequence_code, sequence_date=calibration.date)
            calibration._write_unlocked(values)
            if calibration.calibration_type == 'check':
                # Indicator tools are not calibrated: their periodic check needs no second signature.
                calibration._do_approve()

    def _get_authorization(self):
        self.ensure_one()
        if self.calibration_type != 'internal':
            return self.env['maintenance.calibration.authorization']
        return self.env['maintenance.calibration.authorization']._find_authorization(
            self.performer_id, self.instruction_id, self.date)

    def _get_all_standards(self):
        return self.standard_ids | self.line_ids.standard_id

    def _get_confirm_problems(self):
        """ Everything preventing confirmation, as readable sentences. """
        self.ensure_one()
        problems = []
        if self.state not in EDITABLE_STATES:
            problems.append(_("the protocol is not a draft"))
        if not self.result:
            problems.append(_("choose the final result"))
        elif self.result == 'restricted' and not self.restriction_note:
            problems.append(_("describe the restriction"))
        if self.calibration_type == 'external':
            if not self.certificate_number or not self.certificate_file:
                problems.append(_("enter the certificate number and attach the certificate"))
            return problems
        if self.paper_protocol:
            # The readings and the conditions are on the paper: only its scan and verdict are checked.
            if not self.paper_file:
                problems.append(_("attach the scan of the paper protocol"))
            if self.result and self.result not in PAPER_VERDICT_RESULTS.values():
                problems.append(_("mark the paper protocol approved or not approved"))
        elif self.suggested_result == 'incomplete':
            missing = self.line_ids.filtered(lambda line: line.result == 'incomplete')
            problems.append(_("complete the readings and checks: %(lines)s",
                              lines=', '.join(line._get_title() for line in missing) or _("dial indicator summary")))
        elif self.result == 'fit' and self.suggested_result == 'unfit':
            problems.append(_("some points exceed their limits: the result can be restricted or withdrawn, not fit"))
        if self.calibration_type != 'internal':
            return problems
        if not self._get_authorization():
            problems.append(_(
                "%(employee)s has no valid authorization (F-07-02) for %(instruction)s on %(date)s",
                employee=self.performer_id.name or _("The performer"), instruction=self.instruction_id.code,
                date=format_date(self.env, self.date)))
        tolerance = self.instruction_id.temp_tolerance
        if tolerance and not self.paper_protocol:
            if not self.temperature:
                problems.append(_("record the temperature"))
            elif abs(self.temperature - 20.0) > tolerance + 1e-9:
                problems.append(_("the temperature %(temperature)s °C is outside 20 ± %(tolerance)s °C required by %(instruction)s",
                                  temperature=self.temperature, tolerance=tolerance, instruction=self.instruction_id.code))
        if self.instruction_id.humidity_required and not self.humidity and not self.paper_protocol:
            problems.append(_("record the humidity"))
        if not self._get_all_standards():
            problems.append(_("select the standards used"))
        for standard in self._get_all_standards():
            problem = standard._get_standard_problem(self.date)
            if problem:
                problems.append(_("standard %(standard)s: %(problem)s", standard=standard.display_name, problem=problem))
        return problems

    def _get_standards_snapshot(self):
        self.ensure_one()
        lines = []
        for standard in self._get_all_standards():
            details = [standard.last_certificate_ref and _("certificate %s", standard.last_certificate_ref),
                       standard.next_calibration_date and _("valid until %s", format_date(self.env, standard.next_calibration_date))]
            lines.append(' — '.join([standard.display_name] + [', '.join(detail for detail in details if detail)]).rstrip(' —'))
        return '\n'.join(lines)

    def action_approve(self):
        self._check_manager()
        for calibration in self:
            if calibration.state != 'confirmed':
                raise UserError(_("%(name)s is not waiting for approval.", name=calibration.name))
            if calibration.calibration_type == 'external' and not calibration.certificate_accepted:
                raise UserError(_("%(name)s: review the certificate and tick “Certificate Reviewed” first.",
                                  name=calibration.name))
            # sudo: managers are not necessarily HR users
            if calibration.performer_id.sudo().user_id == self.env.user:
                if not calibration.company_id.calibration_allow_self_approval:
                    raise UserError(_("%(name)s was performed by you: another manager must approve it.",
                                      name=calibration.name))
                calibration._write_unlocked({'self_approved': True})
                calibration.message_post(body=_("Approved by the person who performed the calibration."))
        self._do_approve()

    def _do_approve(self):
        for calibration in self:
            calibration._write_unlocked({
                'state': 'approved',
                'approver_id': self.env.user.id,
                'approval_date': fields.Datetime.now(),
            })
            equipment = calibration.equipment_id
            if calibration.calibration_type == 'external' and calibration.certified_value:
                equipment.certified_value = calibration.certified_value
            equipment._sync_calibration_summary()
            equipment._close_calibration_activities(calibration.name)
            if calibration.result == 'unfit':
                calibration._open_impact_assessment()
        # The PDFs are rendered in the background: approving a whole session stays fast.
        self.env.ref('maintenance_calibration.ir_cron_calibration_protocol_pdf')._trigger()

    def _open_impact_assessment(self):
        self.ensure_one()
        impact = self.equipment_id._open_impact_assessment('failed', detected_date=self.date, calibration=self)
        if impact:
            self._write_unlocked({'impact_id': impact.id})
        return impact

    # ------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------

    def _get_report_lang(self):
        return (self.company_id or self.env.company)._get_calibration_report_lang()

    def _get_report_tz(self):
        """ Time zone of the times printed on the protocol: the archiving job runs without a user, which
        would print them in UTC. """
        return self.approver_id.tz or self.company_id.partner_id.tz or self.env.user.tz or 'Europe/Warsaw'

    def _protocol_attachment_name(self):
        """ Name of the archived PDF; False while the protocol can still change, so that
        only the approved version is stored (and then reused for every reprint). """
        self.ensure_one()
        if self.state not in ('approved', 'revoked'):
            return False
        return 'F-07-03 %s.pdf' % self.name.replace('/', '-')

    @api.model
    def _cron_archive_protocol_pdfs(self, batch_size=50):
        """ Store the PDF of approved protocols that have none yet. """
        protocols = self.search([('state', '=', 'approved'), ('protocol_attachment_id', '=', False)])
        Report = self.env['ir.actions.report']
        for protocol in protocols[:batch_size]:
            pdf, _format = Report.with_context(
                report_pdf_no_attachment=True, lang=protocol._get_report_lang(), tz=protocol._get_report_tz(),
            )._render_qweb_pdf(
                'maintenance_calibration.action_report_calibration_protocol', protocol.ids)
            attachment = self.env['ir.attachment'].sudo().create({
                'name': protocol._protocol_attachment_name(),
                'raw': pdf,
                'res_model': self._name,
                'res_id': protocol.id,
                'mimetype': 'application/pdf',
            })
            protocol._write_unlocked({'protocol_attachment_id': attachment.id})
        if len(protocols) > batch_size:
            self.env.ref('maintenance_calibration.ir_cron_calibration_protocol_pdf')._trigger()

    def action_reject(self, reason):
        self._check_manager()
        for calibration in self.filtered(lambda calibration: calibration.state == 'confirmed'):
            back_to = 'at_lab' if calibration.calibration_type == 'external' and calibration.sent_date else 'draft'
            calibration._write_unlocked({'state': back_to})
            calibration.message_post(body=_("Returned for correction: %(reason)s", reason=reason))

    def action_revoke(self, reason):
        """ Invalidate an approved protocol while keeping it, and open a new draft for the
        same equipment. The register falls back on the previous approved protocol. """
        self._check_manager()
        new_drafts = self.browse()
        for calibration in self:
            if calibration.state != 'approved':
                raise UserError(_("Only approved protocols can be revoked."))
            calibration._write_unlocked({'state': 'revoked'})
            calibration.message_post(body=_("Revoked: %(reason)s", reason=reason))
            calibration.equipment_id._sync_calibration_summary()
            new_drafts |= self.create({'equipment_id': calibration.equipment_id.id})
        return new_drafts

    def action_cancel(self, reason=None):
        for calibration in self:
            if calibration.state in ('approved', 'revoked', 'cancelled'):
                raise UserError(_("%(name)s cannot be cancelled anymore.", name=calibration.name))
            if calibration.state == 'confirmed':
                calibration._check_manager()
            calibration._write_unlocked({'state': 'cancelled'})
            if reason:
                calibration.message_post(body=_("Cancelled: %(reason)s", reason=reason))

    # ------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        calibrations = super().create(vals_list)
        for calibration, vals in zip(calibrations, vals_list):
            if not vals.get('holder_snapshot'):
                calibration.holder_snapshot = calibration.equipment_id._get_holder_snapshot()
            if not vals.get('line_ids') and calibration.calibration_type in ('internal', 'check'):
                calibration._generate_lines()
        return calibrations

    def action_reload_lines(self):
        self.ensure_one()
        self.line_ids.unlink()
        self._generate_lines()

    def _generate_lines(self):
        """ Fill the protocol with the points of the last approved protocol of the
        same equipment and instruction, or else with the points of the instruction. """
        self.ensure_one()
        previous = self.search([
            ('id', '!=', self.id),
            ('equipment_id', '=', self.equipment_id.id),
            ('instruction_id', '=', self.instruction_id.id),
            ('state', '=', 'approved'),
        ], limit=1)
        line_values = previous._get_line_templates() if previous else self._get_instruction_templates()
        standards = self.instruction_id.standard_ids
        for values in line_values:
            standard = self.env['maintenance.equipment'].browse(values.pop('standard_id', False))
            if not standard and values['line_type'] == 'measure':
                standard = self._match_standard(values['nominal'])
            values['standard_id'] = standard.id
            values['reference_value'] = (standard.certified_value or standard.nominal_size) if standard else values['nominal']
            values['calibration_id'] = self.id
            standards |= standard
        self.env['maintenance.calibration.line'].create(line_values)
        self.standard_ids |= standards

    def _get_instruction_templates(self):
        equipment = self.equipment_id
        default_readings = self.instruction_id.readings_per_point or 1
        line_values = []
        for point in self.instruction_id.point_ids:
            nominal = point._get_nominal(equipment)
            if nominal is None:
                continue
            line_values.append({
                'sequence': point.sequence,
                'line_type': point.line_type,
                'section': point.section,
                'label': point.label,
                'required': point.required,
                'nominal': nominal,
                'standard_id': point.standard_id.id,
                'readings_required': point.readings or (1 if point.line_type in ('manual', 'visual') else default_readings),
                'limit_um': point.limit_um or self._find_line_limit(point.line_type, point.section, nominal),
            })
        return line_values

    def _get_line_templates(self):
        """ Points of this (previous) protocol, without readings, as templates for a new one. """
        return [{
            'sequence': line.sequence,
            'line_type': line.line_type,
            'section': line.section,
            'label': line.label,
            'required': line.required,
            'nominal': line.nominal,
            'standard_id': line.standard_id.id,
            'readings_required': line.readings_required,
            'limit_um': self._find_line_limit(line.line_type, line.section, line.nominal) or line.limit_um,
            'limit_low': line.limit_low,
            'limit_high': line.limit_high,
        } for line in self.line_ids]

    def _find_line_limit(self, line_type, section, nominal):
        kind = {'measure': 'error', 'repeatability': 'repeatability'}.get(line_type)
        if not kind or not self.instruction_id:
            return 0.0
        return self.instruction_id._find_limit(kind, section, nominal, self.equipment_id) or 0.0

    def _match_standard(self, nominal):
        """ Default standard of the instruction having this nominal size (master rings). """
        if not nominal:
            return self.env['maintenance.equipment']
        return self.instruction_id.standard_ids.filtered(
            lambda standard: standard.nominal_size and abs(standard.nominal_size - nominal) < NOMINAL_MATCH_TOLERANCE,
        )[:1]
