# -*- coding: utf-8 -*-
from odoo import _, api, models
from odoo.exceptions import ValidationError


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.constrains('discount')
    def _check_fsc_discount(self):
        """Discount per article line, as in the Pitstop CRM: a percentage from 0 to 100.
        It is printed on the PDF and written to the e-invoice as gross price (BT-148),
        price discount (BT-147) and net price (BT-146)."""
        for line in self:
            if line.move_id.move_type not in ('out_invoice', 'out_refund') or line.display_type != 'product':
                continue
            if line.discount > 100:
                raise ValidationError(_('Line "%s": the discount cannot be more than 100 %%.',
                                        (line.name or line.product_id.display_name or '').splitlines()[0]))
            if line.discount < 0:
                raise ValidationError(_('Line "%s": the discount cannot be negative.',
                                        (line.name or line.product_id.display_name or '').splitlines()[0]))
