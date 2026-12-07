# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, models
from odoo.exceptions import UserError


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.ondelete(at_uninstall=False)
    def _unlink_except_archived_protocol(self):
        if self.env['maintenance.calibration'].sudo().search_count([('protocol_attachment_id', 'in', self.ids)], limit=1):
            raise UserError(_("Archived calibration protocols cannot be deleted (P-07-01 §5)."))
