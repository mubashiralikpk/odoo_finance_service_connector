# -*- coding: utf-8 -*-
from odoo import _, models
from odoo.exceptions import UserError

PROTECTED_WRITE_FIELDS = {'raw', 'datas', 'db_datas', 'store_fname', 'res_model', 'res_id', 'res_field'}


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _fsc_archived(self):
        if not self.ids:
            return self.browse()
        archived = self.env['fsc.invoice.archive'].sudo().search([('attachment_id', 'in', self.ids)])
        return archived.attachment_id

    def write(self, vals):
        if PROTECTED_WRITE_FIELDS.intersection(vals) and self._fsc_archived():
            raise UserError(_('GoBD: this file is an archived invoice document and cannot be changed.'))
        return super().write(vals)

    def _fsc_issued_invoice_documents(self):
        """PDF / XML files of issued customer invoices: the documents themselves and the copies that
        were e-mailed to the member (attached to the chatter message). Other files can still be removed."""
        docs = self.sudo().filtered(lambda a: (a.mimetype or '') in ('application/pdf', 'application/xml', 'text/xml')
                                    or (a.name or '').lower().endswith(('.pdf', '.xml')))
        if not docs:
            return self.browse()
        moves = self.env['account.move'].sudo().with_context(active_test=False)
        move_ids = set(docs.filtered(lambda a: a.res_model == 'account.move').mapped('res_id'))
        messages = self.env['mail.message'].sudo().browse(
            docs.filtered(lambda a: a.res_model == 'mail.message').mapped('res_id')).exists()
        msg_move = {m.id: m.res_id for m in messages if m.model == 'account.move'}
        move_ids |= set(msg_move.values())
        issued = set(moves.browse(list(move_ids)).exists().filtered(
            lambda m: m.fsc_is_gobd_document and m.fsc_issued_at).ids)
        return docs.filtered(lambda a: (a.res_model == 'account.move' and a.res_id in issued)
                             or (a.res_model == 'mail.message' and msg_move.get(a.res_id) in issued))

    def unlink(self):
        if self._fsc_archived():
            raise UserError(_('GoBD: this file is an archived invoice document and cannot be deleted.'))
        if self._fsc_issued_invoice_documents():
            raise UserError(_('GoBD: invoice PDF / XML files of an issued invoice, including the copies sent to the '
                              'member, are kept for the retention period and cannot be deleted.'))
        return super().unlink()
