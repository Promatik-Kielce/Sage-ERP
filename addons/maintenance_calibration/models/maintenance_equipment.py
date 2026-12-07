# Part of Odoo. See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import format_date

from .maintenance_equipment_category import CALIBRATION_METHODS, SUPERVISION_CATEGORIES

METROLOGY_STATUSES = [
    ('unregistered', 'Not Registered'),
    ('pending', 'Awaiting First Calibration'),
    ('valid', 'Valid'),
    ('due_soon', 'Due Soon'),
    ('overdue', 'Overdue'),
    ('at_lab', 'At External Lab'),
    ('withdrawn', 'Withdrawn'),
]


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'
    _rec_names_search = ['name', 'serial_no', 'registration_number']

    metrology_managed = fields.Boolean(related='category_id.metrology_managed', store=True)
    registration_number = fields.Char(
        copy=False, index='btree_not_null', tracking=True,
        help="Individual number from the register (F-07-01). The prefix shows how the item is calibrated: "
             "WZ external, WW internal, WS indicator only.")
    supervision_category = fields.Selection(SUPERVISION_CATEGORIES, tracking=True)
    calibration_method = fields.Selection(CALIBRATION_METHODS, tracking=True)
    calibration_instruction_id = fields.Many2one(
        'maintenance.calibration.instruction', string='Work Instruction', tracking=True)
    calibration_interval = fields.Integer('Calibration Interval (months)', default=12, tracking=True)
    external_lab_id = fields.Many2one('res.partner', string='Calibration Laboratory')
    manufacturer = fields.Char()
    range_min = fields.Float('Range From (mm)', digits=(12, 4))
    range_max = fields.Float('Range To (mm)', digits=(12, 4))
    resolution = fields.Float('Resolution (mm)', digits=(12, 5))
    range_note = fields.Char(
        'Range (other units)', help="Measuring range when it is not a length, e.g. 600 V AC/DC.")
    range_display = fields.Char('Range / Resolution', compute='_compute_range_display')
    class_code = fields.Char(
        'Accuracy Class / Type', help="Accuracy class (0, 1, 2) or type (2P, 3P) used to pick the limits.")
    nominal_size = fields.Float('Nominal Size (mm)', digits=(12, 4))
    certified_value = fields.Float(
        'Certified Value (mm)', digits=(12, 5),
        help="Actual size from the last certificate, used as the reference value when this item serves "
             "as a standard (e.g. 24.997 mm for a 25 mm ring).")
    limit_override_um = fields.Float(
        'Manufacturer Limit (µm)', digits=(12, 3),
        help="Maximum permissible error from the manufacturer's data sheet. Replaces the limits of the work "
             "instruction for every measuring point.")
    last_calibration_date = fields.Date(tracking=True, copy=False)
    next_calibration_date = fields.Date(tracking=True, copy=False)
    last_certificate_ref = fields.Char('Certificate / Protocol No.', tracking=True, copy=False)
    fitness_state = fields.Selection([
        ('fit', 'Approved for Use'),
        ('restricted', 'Approved with Restriction'),
        ('unfit', 'Withdrawn from Use'),
    ], string='Fitness', tracking=True, copy=False)
    restriction_note = fields.Char('Restriction', tracking=True, copy=False)
    withdrawal_date = fields.Date(
        tracking=True, copy=False, help="Date the equipment was withdrawn from use outside of a calibration.")
    calibration_ids = fields.One2many('maintenance.calibration', 'equipment_id', string='Calibrations')
    calibration_count = fields.Integer(compute='_compute_calibration_count')
    impact_ids = fields.One2many('maintenance.calibration.impact', 'equipment_id', string='Impact Assessments')
    impact_count = fields.Integer(compute='_compute_impact_count')
    metrology_status = fields.Selection(
        METROLOGY_STATUSES, compute='_compute_metrology_status', store=True, index=True)

    _registration_number_uniq = models.Constraint(
        'unique(registration_number, company_id)',
        'This registration number is already used.',
    )

    @api.depends('registration_number')
    def _compute_display_name(self):
        super()._compute_display_name()
        for equipment in self.filtered('registration_number'):
            equipment.display_name = '[%s] %s' % (equipment.registration_number, equipment.name)

    @api.depends('range_min', 'range_max', 'resolution', 'range_note')
    @api.depends_context('lang')
    def _compute_range_display(self):
        decimal_point = self.env['res.lang']._get_data(code=self.env.lang or 'en_US').decimal_point or '.'

        def length(value):
            return ('%g' % value).replace('.', decimal_point)

        for equipment in self:
            parts = []
            if equipment.range_min or equipment.range_max:
                parts.append('%s–%s mm' % (length(equipment.range_min), length(equipment.range_max)))
            elif equipment.range_note:
                parts.append(equipment.range_note)
            if equipment.resolution:
                parts.append('%s mm' % length(equipment.resolution))
            equipment.range_display = ' / '.join(parts)

    def _compute_calibration_count(self):
        counts = dict(self.env['maintenance.calibration']._read_group(
            [('equipment_id', 'in', self.ids)], ['equipment_id'], ['__count']))
        for equipment in self:
            equipment.calibration_count = counts.get(equipment, 0)

    def _compute_impact_count(self):
        counts = dict(self.env['maintenance.calibration.impact']._read_group(
            [('equipment_id', 'in', self.ids)], ['equipment_id'], ['__count']))
        for equipment in self:
            equipment.impact_count = counts.get(equipment, 0)

    @api.depends('metrology_managed', 'registration_number', 'fitness_state', 'next_calibration_date',
                 'last_calibration_date', 'calibration_method', 'calibration_ids.state',
                 'company_id.calibration_lead_days_internal', 'company_id.calibration_lead_days_external')
    def _compute_metrology_status(self):
        today = fields.Date.context_today(self)
        for equipment in self:
            equipment.metrology_status = equipment._get_metrology_status(today)

    def _get_metrology_status(self, today):
        """ Status on ``today``; overdue equipment counts as withdrawn (P-07-01 §6)
        but is shown apart so that it can be collected. """
        self.ensure_one()
        if not self.metrology_managed:
            return False
        if not self.registration_number:
            return 'unregistered'
        if self.fitness_state == 'unfit':
            return 'withdrawn'
        if any(calibration.state == 'at_lab' for calibration in self.calibration_ids):
            return 'at_lab'
        if not self.last_calibration_date or not self.next_calibration_date:
            return 'pending'
        if self.next_calibration_date < today:
            return 'overdue'
        if self.calibration_method == 'external':
            lead_days = self.company_id.calibration_lead_days_external
        else:
            lead_days = self.company_id.calibration_lead_days_internal
        if self.next_calibration_date <= today + relativedelta(days=lead_days):
            return 'due_soon'
        return 'valid'

    @api.constrains('supervision_category', 'calibration_method')
    def _check_reference_is_external(self):
        for equipment in self:
            if equipment.supervision_category == 'reference' and equipment.calibration_method != 'external':
                raise ValidationError(_(
                    "%(equipment)s is a reference standard: it must be calibrated externally, by an accredited "
                    "laboratory (P-07-01 §3).", equipment=equipment.display_name))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_calibration_history(self):
        if self.sudo().calibration_ids:
            raise UserError(_(
                "Equipment with calibration records cannot be deleted: the records must be kept (P-07-01 §5). "
                "Archive the equipment instead."))

    def _sync_calibration_summary(self):
        """ Copy the latest approved protocol into the register columns. A withdrawal
        recorded after that protocol keeps the equipment withdrawn. """
        for equipment in self:
            last = equipment.calibration_ids.filtered(lambda calibration: calibration.state == 'approved').sorted(
                lambda calibration: (calibration.date, calibration.id), reverse=True)[:1]
            values = {
                'last_calibration_date': last.date,
                'next_calibration_date': last.next_date,
                'last_certificate_ref': last.name if last else False,
                'fitness_state': last.result,
                'restriction_note': last.restriction_note if last.result == 'restricted' else False,
            }
            if equipment.withdrawal_date and (not last or equipment.withdrawal_date >= last.date):
                values.update(fitness_state='unfit', restriction_note=False)
            elif last:
                values['withdrawal_date'] = False
            equipment.write(values)

    def _get_standard_problem(self, on_date):
        """ Why this equipment cannot serve as a standard on ``on_date``, or False. """
        self.ensure_one()
        if not self.registration_number:
            return _("not registered")
        if self.fitness_state == 'unfit':
            return _("withdrawn from use")
        if self.metrology_status == 'at_lab':
            return _("at the calibration laboratory")
        if not self.next_calibration_date:
            return _("never calibrated")
        if self.next_calibration_date < on_date:
            return _("calibration expired on %(date)s", date=format_date(self.env, self.next_calibration_date))
        return False

    def _open_impact_assessment(self, reason, detected_date=None, calibration=None, description=None):
        """ Impact assessment of the products measured since the last good calibration.
        Indicator tools are excluded: their results are not used to accept products. """
        self.ensure_one()
        Impact = self.env['maintenance.calibration.impact']
        if self.supervision_category == 'indicator':
            return Impact
        detected_date = detected_date or fields.Date.context_today(self)
        last_good = self.calibration_ids.filtered(
            lambda protocol: protocol.state == 'approved' and protocol.result in ('fit', 'restricted')
            and protocol.date <= detected_date and protocol != calibration,
        ).sorted(lambda protocol: (protocol.date, protocol.id), reverse=True)[:1]
        period_start = last_good.date or (self.last_calibration_date if not calibration else False)
        return Impact.create({
            'equipment_id': self.id,
            'company_id': self.company_id.id,
            'calibration_id': calibration.id if calibration else False,
            'reason': reason,
            'detected_date': detected_date,
            'period_start': period_start,
            'period_end': detected_date,
            'holder_snapshot': self._get_holder_snapshot(),
            'description': description,
            'affected_calibration_ids': [fields.Command.set(
                Impact._get_affected_calibrations(self, period_start, detected_date).ids)],
        })

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------

    def action_calibrate(self):
        """ Open the protocol in progress, or start one prefilled from the instruction. """
        self.ensure_one()
        protocol = self.calibration_ids.filtered(lambda calibration: calibration.state in ('draft', 'at_lab', 'confirmed'))[:1]
        if not protocol:
            protocol = self.env['maintenance.calibration'].create({'equipment_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'maintenance.calibration',
            'res_id': protocol.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_open_calibrations(self):
        action = self.env['ir.actions.act_window']._for_xml_id('maintenance_calibration.action_calibration_protocols')
        action['domain'] = [('equipment_id', 'in', self.ids)]
        action['context'] = {'default_equipment_id': self.id} if len(self) == 1 else {}
        return action

    def action_open_impacts(self):
        action = self.env['ir.actions.act_window']._for_xml_id('maintenance_calibration.action_calibration_impacts')
        action['domain'] = [('equipment_id', 'in', self.ids)]
        return action

    # ------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------

    def _get_label_variant(self):
        """ Which status label the equipment must carry (P-07-01 §3, §4, §6). """
        self.ensure_one()
        if self.fitness_state == 'unfit' or self.metrology_status == 'overdue':
            return 'unfit'
        if self.supervision_category == 'indicator':
            return 'indicator'
        if self.fitness_state == 'restricted':
            return 'restricted'
        if self.next_calibration_date:
            return 'valid'
        return 'pending'

    def _group_by_holder(self):
        """ ``[(holder, equipment)]`` sorted by holder, for the collection list. """
        groups = {}
        for equipment in self.sorted('registration_number'):
            groups.setdefault(equipment._get_holder_snapshot() or _("Not assigned"), self.browse())
            groups[equipment._get_holder_snapshot() or _("Not assigned")] |= equipment
        return sorted(groups.items())

    def _get_register_method_text(self):
        """ "Method and place of calibration" column of F-07-01. """
        self.ensure_one()
        if self.supervision_category == 'indicator':
            return _("Not calibrated (indicator only)")
        if self.calibration_method == 'external':
            return _("External (%s)", self.external_lab_id.name) if self.external_lab_id else _("External")
        place = self.company_id.calibration_default_place
        return _("Internal (%s)", place) if place else _("Internal")

    # ------------------------------------------------------------
    # Overview dashboard
    # ------------------------------------------------------------

    @api.model
    def get_overview_data(self):
        data = super().get_overview_data()
        if self.env.user.has_group('maintenance_calibration.group_calibration_user'):
            data['calibration'] = self._get_calibration_overview()
        return data

    @api.model
    def _get_calibration_overview(self, limit=10):
        domain = self._get_overview_domain() & Domain('metrology_managed', '=', True)
        counts = dict(self._read_group(domain, ['metrology_status'], ['__count']))
        labels = dict(self._fields['metrology_status']._description_selection(self.env))
        due = self.search(domain & Domain('metrology_status', 'in', ['overdue', 'due_soon']),
                          order='next_calibration_date, id', limit=limit)
        Calibration = self.env['maintenance.calibration']
        return {
            'statuses': [{'key': key, 'label': labels[key], 'count': counts.get(key, 0)} for key in (
                'valid', 'due_soon', 'overdue', 'at_lab', 'withdrawn', 'pending', 'unregistered')],
            'total': sum(counts.values()),
            'due': [{
                'id': item.id,
                'registration_number': item.registration_number,
                'name': item.name,
                'next_date': format_date(self.env, item.next_calibration_date),
                'holder': item._get_holder_snapshot(),
                'status': item.metrology_status,
            } for item in due],
            'to_approve': Calibration.search_count([('state', '=', 'confirmed')]),
            'to_do': Calibration.search_count([('state', 'in', ('draft', 'at_lab'))]),
            'open_impacts': self.env['maintenance.calibration.impact'].search_count([('state', '!=', 'closed')]),
        }

    @api.model
    def get_overview_action(self, kind, res_id=False):
        ActWindow = self.env['ir.actions.act_window']
        if kind == 'metrology_status':
            action = ActWindow._for_xml_id('maintenance_calibration.action_metrology_register')
            action['domain'] = [('metrology_managed', '=', True), ('metrology_status', '=', res_id)]
            action['name'] = dict(self._fields['metrology_status']._description_selection(self.env)).get(res_id)
            return action
        if kind in ('calibration_to_approve', 'calibration_to_do'):
            action = ActWindow._for_xml_id('maintenance_calibration.action_calibration_protocols')
            action['context'] = {'search_default_%s' % kind.removeprefix('calibration_'): 1}
            return action
        if kind == 'calibration_impacts':
            return ActWindow._for_xml_id('maintenance_calibration.action_calibration_impacts')
        return super().get_overview_action(kind, res_id)

    # ------------------------------------------------------------
    # Reminders
    # ------------------------------------------------------------

    @api.model
    def _cron_calibration_reminders(self):
        """ Daily: refresh the date-dependent status, post on equipment that has just
        become overdue and remind the responsible people of what is due. """
        equipment = self.search([('metrology_managed', '=', True), ('registration_number', '!=', False)])
        previous = {item.id: item.metrology_status for item in equipment}
        equipment._compute_metrology_status()
        for item in equipment.filtered(lambda item: item.metrology_status == 'overdue' and previous[item.id] != 'overdue'):
            item.message_post(body=_(
                "The calibration expired on %(date)s. The equipment must not be used until it is calibrated "
                "again (P-07-01 §6).", date=format_date(self.env, item.next_calibration_date)))
        equipment.filtered(lambda item: item.metrology_status in ('due_soon', 'overdue'))._schedule_calibration_activities()

    def _schedule_calibration_activities(self):
        """ One "Calibration Due" activity per equipment, kept on its due date. """
        activity_type = self.env.ref('maintenance_calibration.mail_act_calibration_due')
        existing = {
            activity.res_id: activity for activity in self.env['mail.activity'].search([
                ('res_model', '=', self._name), ('res_id', 'in', self.ids), ('activity_type_id', '=', activity_type.id),
            ])
        }
        for item in self:
            activity = existing.get(item.id)
            if activity:
                if activity.date_deadline != item.next_calibration_date:
                    activity.date_deadline = item.next_calibration_date
                continue
            responsible = item.technician_user_id or item.company_id.calibration_responsible_id
            if not responsible:
                continue
            item.activity_schedule(
                'maintenance_calibration.mail_act_calibration_due',
                date_deadline=item.next_calibration_date,
                user_id=responsible.id,
                summary=_("Calibrate %(number)s (%(holder)s)",
                          number=item.registration_number, holder=item._get_holder_snapshot() or _("not assigned")),
            )

    def _close_calibration_activities(self, protocol_name):
        self.activity_feedback(
            ['maintenance_calibration.mail_act_calibration_due'], feedback=_("Calibrated: %s", protocol_name))

    def _get_holder_snapshot(self):
        """ "Department - Person" of whoever holds the equipment, as printed on the protocol. """
        self.ensure_one()
        # sudo: only names are copied; a calibrator is usually not an HR user.
        equipment = self.sudo()
        department = equipment.department_id or equipment.employee_id.department_id
        return ' – '.join(name for name in (department.name, equipment.employee_id.name) if name)

    def _registration_kind(self, supervision_category=None, calibration_method=None):
        """ Which numbering series ('external', 'internal', 'indicator') matches the given supervision. """
        supervision_category = supervision_category or self.supervision_category
        if supervision_category == 'indicator':
            return 'indicator'
        return calibration_method or self.calibration_method or 'internal'

    def _next_registration_number(self, kind):
        """ Next free number of the ``kind`` series. Numbers typed by hand (e.g.
        imported from the paper register) are skipped. """
        self.ensure_one()
        sequence_code = 'maintenance.calibration.registration.%s' % kind
        while True:
            number = self.env['ir.sequence'].sudo().next_by_code(sequence_code)
            if not self.sudo().search_count([
                ('registration_number', '=', number),
                ('company_id', '=', self.company_id.id),
            ], limit=1):
                return number
