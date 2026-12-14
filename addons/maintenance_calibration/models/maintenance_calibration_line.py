# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .calibration_engine import line_outcome, parse_reading
from .maintenance_calibration_instruction import LINE_TYPES, SECTIONS

READING_FIELDS = ['r%d' % index for index in range(1, 11)]
LINE_RESULTS = [
    ('pass', 'Pass'),
    ('fail', 'Fail'),
    ('incomplete', 'Incomplete'),
    ('na', 'Not Applicable'),
]


class MaintenanceCalibrationLine(models.Model):
    _name = 'maintenance.calibration.line'
    _description = 'Calibration Protocol Line'
    _order = 'calibration_id, sequence, id'

    calibration_id = fields.Many2one('maintenance.calibration', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    line_type = fields.Selection(LINE_TYPES, required=True, default='measure')
    section = fields.Selection(SECTIONS, required=True, default='external')
    label = fields.Char()
    required = fields.Boolean(default=True)
    nominal = fields.Float(digits=(12, 4))
    standard_id = fields.Many2one('maintenance.equipment', string='Standard', domain=[('metrology_managed', '=', True)])
    reference_value = fields.Float(
        'Reference (mm)', digits=(12, 5),
        help="Value of the standard: its certified value when known, otherwise the nominal length.")
    readings_required = fields.Integer('Readings', default=1)
    # Readings are kept exactly as typed: a blank cell is "not measured yet",
    # which a float field could not tell apart from a real 0.000 reading.
    r1 = fields.Char('1')
    r2 = fields.Char('2')
    r3 = fields.Char('3')
    r4 = fields.Char('4')
    r5 = fields.Char('5')
    r6 = fields.Char('6')
    r7 = fields.Char('7')
    r8 = fields.Char('8')
    r9 = fields.Char('9')
    r10 = fields.Char('10')
    visual_ok = fields.Selection([('ok', 'OK'), ('nok', 'Not OK'), ('na', 'N/A')], string='Check')
    limit_um = fields.Float('Limit (± µm)', digits=(12, 3))
    limit_low = fields.Float('Lower Limit (mm)', digits=(12, 5))
    limit_high = fields.Float('Upper Limit (mm)', digits=(12, 5))
    mean = fields.Float(digits=(12, 5), compute='_compute_outcome', store=True)
    error_um = fields.Float('Error (µm)', digits=(12, 3), compute='_compute_outcome', store=True)
    hysteresis_um = fields.Float('Hysteresis (µm)', digits=(12, 3), compute='_compute_outcome', store=True)
    result = fields.Selection(LINE_RESULTS, compute='_compute_outcome', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_protocol_editable()
        return lines

    def write(self, vals):
        self._check_protocol_editable()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked_protocol(self):
        self._check_protocol_editable()

    def _check_protocol_editable(self):
        if self.env.context.get('calibration_unlock'):
            return
        locked = self.calibration_id.filtered(lambda calibration: calibration.state not in ('draft', 'at_lab'))
        if locked:
            raise UserError(_("The results of %(name)s can no longer be changed.", name=locked[0].name))

    @api.depends(*READING_FIELDS, 'readings_required', 'reference_value', 'limit_um', 'limit_low', 'limit_high',
                 'visual_ok', 'line_type', 'required', 'calibration_id.scheme', 'calibration_id.reading_unit',
                 'calibration_id.uncertainty_um', 'calibration_id.decision_rule_u')
    def _compute_outcome(self):
        for line in self:
            readings = line._get_readings()
            has_bounds = line.limit_low or line.limit_high
            calibration = line.calibration_id
            outcome = line_outcome(
                line.line_type, calibration.scheme, readings,
                reference=line.reference_value,
                unit=calibration.reading_unit,
                limit_um=line.limit_um,
                low=line.limit_low if has_bounds else None,
                high=line.limit_high if has_bounds else None,
                uncertainty_um=calibration.uncertainty_um if calibration.decision_rule_u and line.line_type == 'measure' else 0.0,
                visual_ok=line.visual_ok,
            )
            if outcome['result'] == 'incomplete' and not line.required and not line._has_entries():
                outcome['result'] = 'na'
            line.mean = outcome['mean'] or 0.0
            line.error_um = outcome['error_um'] or 0.0
            line.hysteresis_um = outcome['hysteresis_um'] or 0.0
            line.result = outcome['result']

    def _get_readings(self):
        """ Parsed readings, ``None`` for blank or invalid ones. Manual and visual
        lines carry one value at most. """
        self.ensure_one()
        count = 1 if self.line_type == 'manual' else max(self.readings_required, 1)
        values = []
        for fname in READING_FIELDS[:count]:
            try:
                values.append(parse_reading(self[fname]))
            except ValueError:
                values.append(None)
        return [] if self.line_type == 'visual' else values

    def _has_entries(self):
        return bool(self.visual_ok or any(self[fname] for fname in READING_FIELDS))

    @api.constrains(*READING_FIELDS)
    def _check_readings(self):
        for line in self:
            for fname in READING_FIELDS:
                try:
                    parse_reading(line[fname])
                except ValueError:
                    raise ValidationError(_(
                        "“%(value)s” is not a number (line %(line)s). Type readings like 10,02 or 10.02.",
                        value=line[fname], line=line._get_title()))

    def _get_title(self):
        self.ensure_one()
        section = dict(self._fields['section']._description_selection(self.env)).get(self.section, '')
        if self.label:
            return self.label
        if self.line_type != 'measure':
            return section
        decimal_point = self.env['res.lang']._get_data(code=self.env.lang or 'en_US').decimal_point or '.'
        return '%s %s mm' % (section, ('%g' % self.nominal).replace('.', decimal_point))

    def _get_report_values(self):
        """ Texts of this line for the printed protocol, in the language of the environment. """
        self.ensure_one()
        decimal_point = self.env['res.lang']._get_data(code=self.env.lang or 'en_US').decimal_point or '.'

        def number(value, digits):
            text = ('%.*f' % (digits, value)).rstrip('0').rstrip('.')
            return text.replace('.', decimal_point)

        is_value = self.line_type in ('measure', 'repeatability', 'manual')
        results = dict(self._fields['result']._description_selection(self.env))
        visual = dict(self._fields['visual_ok']._description_selection(self.env))
        if self.calibration_id.scheme == 'limits' and self.line_type == 'measure':
            limit = '%s … %s' % (number(self.limit_low, 4), number(self.limit_high, 4)) if (self.limit_low or self.limit_high) else ''
        else:
            limit = '± %s' % number(self.limit_um, 2) if self.limit_um else ''
        count = 1 if self.line_type == 'manual' else max(self.readings_required, 1)
        return {
            'title': self._get_title(),
            'reference': number(self.reference_value, 5) if self.line_type in ('measure', 'repeatability') else '',
            'readings': [self[fname] or '' for fname in READING_FIELDS[:count]] if is_value else [visual.get(self.visual_ok, '')],
            'error': number(self.error_um, 2) if is_value and self.result in ('pass', 'fail') else '',
            'limit': limit,
            'result': results.get(self.result, '') if self.result != 'incomplete' else '',
        }

    @api.onchange('standard_id')
    def _onchange_standard_id(self):
        if self.standard_id:
            self.reference_value = self.standard_id.certified_value or self.standard_id.nominal_size or self.nominal
