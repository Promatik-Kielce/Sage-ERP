# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models

from .calibration_engine import find_limit

SCHEMES = [
    ('deviation', 'Deviation from Reference'),
    ('comparison', 'Comparison (Readings Are Differences)'),
    ('dial', 'Dial Indicator (In / Out)'),
    ('limits', 'Acceptance Limits (Gauges)'),
    ('check', 'Periodic Check'),
]
LINE_TYPES = [
    ('measure', 'Measuring Point'),
    ('repeatability', 'Repeatability'),
    ('manual', 'Value'),
    ('visual', 'Check'),
]
SECTIONS = [
    ('general', 'General'),
    ('external', 'External'),
    ('internal', 'Internal'),
    ('depth', 'Depth'),
    ('diameter', 'Diameter'),
    ('go', 'Go Side'),
    ('nogo', 'No-Go Side'),
]


class MaintenanceCalibrationInstruction(models.Model):
    _name = 'maintenance.calibration.instruction'
    _description = 'Calibration Work Instruction'
    _order = 'code, id'

    code = fields.Char(required=True, help="Document number, e.g. IS-MW-01.")
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    revision = fields.Char(default='1', help="Issue of the controlled document; printed on the protocols.")
    valid_from = fields.Date()
    content_html = fields.Html('Instruction', sanitize_style=True, help="Text of the work instruction, shown while calibrating.")
    document = fields.Binary('Controlled Document', attachment=True)
    document_name = fields.Char()
    method_text = fields.Char('Calibration Method', help="Printed on the protocol, e.g. comparison with gauge blocks.")
    scheme = fields.Selection(SCHEMES, required=True, default='deviation')
    reading_unit = fields.Selection(
        [('mm', 'mm'), ('um', 'µm')], default='mm', required=True,
        help="Unit of the readings when they are differences (comparison scheme).")
    readings_per_point = fields.Integer(default=1)
    temp_tolerance = fields.Float(
        'Temperature Tolerance (± °C)', default=2.0, help="Around 20 °C. 0 when the temperature is not recorded.")
    stabilization_hours = fields.Float('Stabilization (hours)')
    humidity_required = fields.Boolean('Record Humidity')
    decision_rule_u = fields.Boolean(
        'Add Uncertainty to Errors', help="Decision rule |E| + U ≤ MPE (ISO 14253-1).")
    standard_ids = fields.Many2many(
        'maintenance.equipment', 'maintenance_calibration_instruction_standard_rel', 'instruction_id', 'equipment_id',
        string='Default Standards', help="Standards proposed on new protocols. Ring standards whose nominal size "
                                         "matches a measuring point are assigned to that point.")
    point_ids = fields.One2many('maintenance.calibration.instruction.point', 'instruction_id', string='Measuring Points')
    limit_ids = fields.One2many('maintenance.calibration.instruction.limit', 'instruction_id', string='Limits')
    category_ids = fields.One2many('maintenance.equipment.category', 'calibration_instruction_id', string='Categories')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for instruction in self:
            instruction.display_name = '%s %s' % (instruction.code or '', instruction.name or '')

    def _find_limit(self, kind, section, nominal, equipment):
        """ Limit in um for a line of ``equipment``, or ``None`` when no row applies. The
        manufacturer limit of the equipment replaces the error limits of the table. """
        self.ensure_one()
        if kind == 'error' and equipment.limit_override_um:
            return equipment.limit_override_um
        rules = [{
            'kind': row.kind, 'section': row.section, 'class_code': row.class_code, 'basis': row.basis,
            'value_from': row.value_from, 'value_to': row.value_to,
            'resolution_from': row.resolution_from, 'resolution_to': row.resolution_to,
            'fixed_um': row.fixed_um, 'per_mm_um': row.per_mm_um,
        } for row in self.limit_ids]
        return find_limit(rules, kind, section, nominal=nominal, range_max=equipment.range_max,
                          resolution=equipment.resolution, class_code=equipment.class_code)


class MaintenanceCalibrationInstructionPoint(models.Model):
    _name = 'maintenance.calibration.instruction.point'
    _description = 'Calibration Instruction Point'
    _order = 'sequence, id'

    instruction_id = fields.Many2one('maintenance.calibration.instruction', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    line_type = fields.Selection(LINE_TYPES, required=True, default='measure')
    section = fields.Selection(SECTIONS, required=True, default='external')
    label = fields.Char()
    nominal_mode = fields.Selection([
        ('absolute', 'Value'),
        ('offset', 'Range Start + Value'),
        ('fraction', 'Fraction of the Range'),
        ('instrument', 'Nominal Size of the Instrument'),
    ], string='Nominal', required=True, default='absolute',
        help="Value: a fixed length. Range start + value: for micrometers 25-50 mm, 2.5 gives 27.5 mm. "
             "Fraction: 0 is the start, 0.5 the middle and 1 the end of the range. Nominal size: plug gauges.")
    nominal = fields.Float('Value', digits=(12, 4))
    standard_id = fields.Many2one('maintenance.equipment', string='Standard')
    readings = fields.Integer(help="Number of readings; 0 uses the default of the instruction.")
    limit_um = fields.Float('Limit (µm)', digits=(12, 3), help="Fixed limit for this point; replaces the limit table.")
    required = fields.Boolean(default=True, help="Optional points may be left empty.")

    def _get_nominal(self, equipment):
        """ Nominal length of this point for ``equipment``, or ``None`` when it falls outside its range. """
        self.ensure_one()
        if self.nominal_mode == 'instrument':
            return equipment.nominal_size
        if self.nominal_mode == 'offset':
            nominal = equipment.range_min + self.nominal
        elif self.nominal_mode == 'fraction':
            nominal = equipment.range_min + self.nominal * (equipment.range_max - equipment.range_min)
        else:
            nominal = self.nominal
        has_range = equipment.range_min or equipment.range_max
        if self.line_type in ('measure', 'repeatability') and nominal and has_range and not (
                equipment.range_min - 1e-6 <= nominal <= equipment.range_max + 1e-6):
            return None
        return nominal


class MaintenanceCalibrationInstructionLimit(models.Model):
    _name = 'maintenance.calibration.instruction.limit'
    _description = 'Calibration Instruction Limit'
    _order = 'sequence, id'

    instruction_id = fields.Many2one('maintenance.calibration.instruction', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    kind = fields.Selection([
        ('error', 'Error of Indication'),
        ('repeatability', 'Repeatability'),
        ('span', 'Total Error Span'),
        ('hysteresis', 'Hysteresis'),
        ('local', 'Local Error (0.1 mm)'),
    ], required=True, default='error')
    section = fields.Selection(SECTIONS, help="Only for lines of this section; empty for all.")
    class_code = fields.Char('Class / Type', help="Only for equipment of this accuracy class or type.")
    resolution_from = fields.Float('Resolution From (mm)', digits=(12, 5))
    resolution_to = fields.Float('Resolution To (mm)', digits=(12, 5))
    basis = fields.Selection(
        [('nominal', 'Measured Length'), ('range_max', 'Instrument Range')], required=True, default='nominal')
    value_from = fields.Float('From (mm)', digits=(12, 4))
    value_to = fields.Float('To (mm)', digits=(12, 4), help="0 means no upper bound.")
    fixed_um = fields.Float('Limit (µm)', digits=(12, 3))
    per_mm_um = fields.Float('+ µm per mm', digits=(12, 6), help="Part of the limit proportional to the measured length.")
