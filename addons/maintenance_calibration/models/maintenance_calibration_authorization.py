# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class MaintenanceCalibrationAuthorization(models.Model):
    """ Training card and authorization to perform internal calibrations (F-07-02). """
    _name = 'maintenance.calibration.authorization'
    _description = 'Calibration Authorization'
    _inherit = ['mail.thread']
    _order = 'valid_from desc, id desc'
    _check_company_auto = True

    name = fields.Char('Number', default='/', readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    state = fields.Selection(
        [('draft', 'Draft'), ('active', 'Active'), ('revoked', 'Revoked')],
        default='draft', required=True, tracking=True, copy=False)
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, tracking=True, check_company=True)
    job_title = fields.Char('Position')
    department_id = fields.Many2one('hr.department', string='Department')
    trainer_id = fields.Many2one('hr.employee', string='Trainer', check_company=True)
    trainer_qualification = fields.Char('Trainer Position / Qualifications')
    training_date = fields.Date(default=fields.Date.context_today)
    instruction_ids = fields.Many2many(
        'maintenance.calibration.instruction', 'maintenance_calibration_authorization_instruction_rel',
        'authorization_id', 'instruction_id', string='Instrument Groups',
        domain=[('scheme', '!=', 'check')], tracking=True)
    exam_result = fields.Selection([('positive', 'Positive'), ('negative', 'Negative')], string='Practical Exam')
    trainer_remarks = fields.Text()
    valid_from = fields.Date(default=fields.Date.context_today, tracking=True)
    revoked_date = fields.Date('Revoked On', tracking=True, copy=False)
    revocation_reason = fields.Char(copy=False)
    approved_by_id = fields.Many2one('res.users', string='Approved By', readonly=True, copy=False)
    approval_date = fields.Datetime(readonly=True, copy=False)
    signed_document = fields.Binary('Signed Card', attachment=True, copy=False)
    signed_document_name = fields.Char(copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        authorizations = super().create(vals_list)
        for authorization in authorizations:
            employee = authorization.employee_id.sudo()  # job and department are HR data
            authorization.job_title = authorization.job_title or employee.job_title
            authorization.department_id = authorization.department_id or employee.department_id
            if authorization.name == '/':
                authorization.name = self.env['ir.sequence'].sudo().next_by_code(
                    'maintenance.calibration.authorization', sequence_date=authorization.training_date)
        return authorizations

    def action_approve(self):
        if not self.env.user.has_group('maintenance_calibration.group_calibration_manager'):
            raise UserError(_("Only a calibration manager can approve an authorization."))
        for authorization in self:
            if authorization.exam_result != 'positive':
                raise UserError(_("%(name)s: the practical exam must be positive.", name=authorization.name))
            if not authorization.instruction_ids:
                raise UserError(_("%(name)s: select the instrument groups covered.", name=authorization.name))
        self.write({
            'state': 'active',
            'valid_from': self.valid_from or fields.Date.context_today(self),
            'approved_by_id': self.env.user.id,
            'approval_date': fields.Datetime.now(),
        })

    def action_revoke(self):
        if not self.env.user.has_group('maintenance_calibration.group_calibration_manager'):
            raise UserError(_("Only a calibration manager can revoke an authorization."))
        for authorization in self:
            authorization.write({
                'state': 'revoked',
                'revoked_date': authorization.revoked_date or fields.Date.context_today(self),
            })

    @api.model
    def _find_authorization(self, employee, instruction, on_date):
        """ The authorization allowing ``employee`` to calibrate with ``instruction`` on ``on_date``.
        A revoked authorization still covers the days before its revocation. """
        if not employee or not instruction:
            return self.browse()
        domain = (
            Domain('employee_id', '=', employee.id)
            & Domain('instruction_ids', 'in', instruction.ids)
            & Domain('state', 'in', ['active', 'revoked'])
            & Domain('valid_from', '<=', on_date)
            & (Domain('revoked_date', '=', False) | Domain('revoked_date', '>', on_date))
        )
        return self.sudo().search(domain, limit=1)

    @api.model
    def _is_authorized(self, employee, instruction, on_date):
        return bool(self._find_authorization(employee, instruction, on_date))
