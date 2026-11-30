# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api, fields


def migrate(cr, version):
    """Stamped copies made before 17.0.2.5.0 carried the issued XML (amount due = total) and an
    unembedded font. Supersede them (kept, append-only) and create corrected versions:
    paid versions now carry their own XML with prepaid amount = total and amount due 0."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    Archive = env['fsc.invoice.archive'].sudo()
    old = Archive.search([('stamp', '!=', 'issued'), ('state', '=', 'active')])
    moves = old.move_id
    if old:
        old.write({'state': 'superseded', 'superseded_at': fields.Datetime.now()})
    moves.with_context(fsc_system_write=True).write({'fsc_view_pdf_id': False, 'fsc_view_pdf_kind': False})
    moves._fsc_sync_view_pdf(trigger='Update 17.0.2.5.0: paid XML (BT-113/BT-115) and PDF/A font fix')
