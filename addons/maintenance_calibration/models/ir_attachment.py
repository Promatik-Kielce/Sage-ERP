# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, models
from odoo.exceptions import UserError

from .maintenance_calibration import EDITABLE_STATES


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.ondelete(at_uninstall=False)
    def _unlink_except_archived_protocol(self):
        Calibration = self.env['maintenance.calibration'].sudo()
        if Calibration.search_count([('protocol_attachment_id', 'in', self.ids)], limit=1):
            raise UserError(_("Archived calibration protocols cannot be deleted (P-07-01 §5)."))
        # The scan of a paper protocol is its record of the readings: kept once the protocol is confirmed.
        scans = self.filtered(lambda attachment: attachment.res_model == Calibration._name
                              and attachment.res_field == 'paper_file')
        if scans and Calibration.search_count([
            ('id', 'in', scans.mapped('res_id')), ('state', 'not in', EDITABLE_STATES),
        ], limit=1):
            raise UserError(_("The scan of a confirmed paper protocol cannot be deleted (P-07-01 §5)."))
