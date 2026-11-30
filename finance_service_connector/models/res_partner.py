# -*- coding: utf-8 -*-
from odoo import fields, models

# UNTDID 4461 payment means (EN 16931 BT-81), as in the Pitstop CRM
FSC_PAYMENT_METHODS = [
    ('transfer', 'Bank transfer (SEPA)'),
    ('direct_debit', 'SEPA direct debit'),
    ('card', 'Card'),
    ('cash', 'Cash'),
    ('voucher', 'Voucher / credits'),
]
FSC_PAYMENT_MEANS_CODE = {
    'transfer': '58',       # SEPA credit transfer
    'direct_debit': '59',   # SEPA direct debit
    'card': '48',           # bank card
    'cash': '10',           # in cash
    'voucher': None,        # vouchers / driver credits: no payment means (not invented)
}


class ResPartner(models.Model):
    _inherit = 'res.partner'

    fsc_payment_method = fields.Selection(
        FSC_PAYMENT_METHODS, string='Payment method', default='transfer',
        help='Default for new invoices of this member. Written to the e-invoice as payment means (BT-81).')
    fsc_sepa_mandate_ref = fields.Char(
        string='SEPA mandate reference',
        help='Mandate reference for SEPA direct debit (BT-89). The debited account is the member\'s bank account (BT-91).')
    fsc_sepa_mandate_date = fields.Date(string='SEPA mandate date')
