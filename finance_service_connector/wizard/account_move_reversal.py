# -*- coding: utf-8 -*-
from odoo import _, api, models
from odoo.exceptions import UserError


class AccountMoveReversal(models.TransientModel):
    _inherit = 'account.move.reversal'

    @api.model
    def default_get(self, fields_list):
        """No credit notes on issued customer invoices (as in the Pitstop CRM): also when Odoo's
        "Reverse" is opened from the action menu, point to "Cancel invoice"."""
        if self.env.context.get('active_model') == 'account.move':
            moves = self.env['account.move'].browse(self.env.context.get('active_ids') or [])
            issued = moves.filtered(lambda m: m.move_type in ('out_invoice', 'out_refund') and m.fsc_issued_at)
            if issued:
                raise UserError(_('Issued customer invoices are corrected only with "Cancel invoice" '
                                  '(cancellation invoice + new invoice), not with a credit note: %s',
                                  ', '.join(issued.mapped('name'))))
        return super().default_get(fields_list)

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
