# -*- coding: utf-8 -*-
from odoo import _, api, models


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    def _fsc_by_invoice(self):
        """{invoice: {'names': counterpart documents (payment, credit note, Storno), 'amount': matched amount}}"""
        result = {}
        for partial in self:
            moves = partial.debit_move_id.move_id | partial.credit_move_id.move_id
            for move in moves.filtered(lambda m: m.move_type in ('out_invoice', 'out_refund')):
                data = result.setdefault(move, {'names': set(), 'amount': 0.0})
                data['names'].update(n for n in (moves - move).mapped('name') if n)
                data['amount'] += partial.amount
        return result

    @staticmethod
    def _fsc_log_values(move, data):
        return {
            'with': sorted(data['names']),
            'amount': data['amount'],
            'payment_state': move.payment_state,
            'amount_residual': move.amount_residual,
        }

    @api.model_create_multi
    def create(self, vals_list):
        partials = super().create(vals_list)
        for move, data in partials._fsc_by_invoice().items():
            if move.fsc_is_gobd_document and move.fsc_issued_at:
                move._fsc_log('payment_linked', new=self._fsc_log_values(move, data))
            move._fsc_sync_view_pdf(trigger=_('Reconciled with %s', ', '.join(sorted(data['names']))))
        return partials

    def unlink(self):
        by_invoice = self._fsc_by_invoice()
        res = super().unlink()
        for move, data in by_invoice.items():
            if not move.exists():
                continue
            if move.fsc_is_gobd_document and move.fsc_issued_at:
                move._fsc_log('payment_unlinked', new=self._fsc_log_values(move, data), chatter=True)
            move._fsc_sync_view_pdf(trigger=_('Reconciliation removed: %s', ', '.join(sorted(data['names']))))
        return res
