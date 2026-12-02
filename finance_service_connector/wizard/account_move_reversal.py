# -*- coding: utf-8 -*-
from odoo import _, models
from odoo.exceptions import UserError


class AccountMoveReversal(models.TransientModel):
    _inherit = 'account.move.reversal'

    def modify_moves(self):
        """Odoo's "Reverse and Create Invoice" cancels the invoice in full with a plain credit note.
        For issued GoBD customer invoices the full cancellation is "Cancel invoice" (Stornorechnung +
        new invoice), so that the cancellation, payments, refund and document versions stay consistent."""
        gobd = self.move_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.fsc_issued_at)
        if gobd:
            if len(self.move_ids) == 1:
                return gobd.action_fsc_cancel()
            raise UserError(_('Issued invoices are cancelled one by one with "Cancel invoice" '
                              '(cancellation invoice + new invoice): %s', ', '.join(gobd.mapped('name'))))
        return super().modify_moves()
