# -*- coding: utf-8 -*-
"""PDF rule: every issued customer invoice is a PDF/A-3 hybrid document with
the EN 16931 Factur-X XML embedded, whatever the customer's e-invoice format."""
import io
import logging

from odoo import api, fields, models, tools

from ..tools.pdf_fonts import fix_glyph_widths
from odoo.tools.pdf import DictionaryObject, NameObject, NumberObject, OdooPdfFileReader, OdooPdfFileWriter, createStringObject

_logger = logging.getLogger(__name__)


class AccountMoveSend(models.TransientModel):
    _inherit = 'account.move.send'

    @api.model
    def _hook_invoice_document_after_pdf_report_render(self, invoice, invoice_data):
        super()._hook_invoice_document_after_pdf_report_render(invoice, invoice_data)
        if tools.config['test_enable'] or invoice.move_type not in ('out_invoice', 'out_refund'):
            return
        pdf_values = invoice_data.get('pdf_attachment_values')
        if not pdf_values or not pdf_values.get('raw'):
            return
        reader = OdooPdfFileReader(io.BytesIO(pdf_values['raw']), strict=False)
        writer = OdooPdfFileWriter()
        writer.cloneReaderDocumentRoot(reader)
        if not writer.is_pdfa:  # Odoo converts only for ZUGFeRD / Factur-X customers
            if '/Outlines' not in writer._root_object:
                # Odoo's converter expects an outline tree; some wkhtmltopdf builds do not write one.
                outlines = writer._addObject(DictionaryObject({
                    NameObject('/Type'): NameObject('/Outlines'),
                    NameObject('/Count'): NumberObject(0),
                }))
                writer._root_object[NameObject('/Outlines')] = outlines
            try:
                writer.convert_to_pdfa()
            except Exception as e:  # noqa: BLE001
                _logger.exception('GoBD: PDF/A conversion failed for %s: %s', invoice.name, e)
                return
            metadata = self.env['ir.qweb']._render(
                'account_edi_ubl_cii.account_invoice_pdfa_3_facturx_metadata',
                {'title': invoice.name, 'date': fields.Date.context_today(self)},
            )
            writer.add_file_metadata(metadata.encode())
        # PDF/A 6.2.11.5: glyph widths must match the embedded fonts (Odoo only fixes them with fonttools)
        fix_glyph_widths(writer)
        # document language (the PDF is printed in the customer's language)
        lang = invoice.partner_id.lang or invoice.company_id.partner_id.lang or self.env.lang or 'en_US'
        writer._root_object[NameObject('/Lang')] = createStringObject(lang.replace('_', '-'))
        buffer = io.BytesIO()
        writer.write(buffer)
        pdf_values['raw'] = buffer.getvalue()

    @api.model
    def _get_invoice_extra_attachments(self, move):
        """Send & Print of a paid / cancelled invoice: the PDF with the BEZAHLT / STORNIERT stamp
        (a copy - the issued original stays in the GoBD archive), plus the e-invoice XML."""
        attachments = super()._get_invoice_extra_attachments(move)
        if move.fsc_is_gobd_document and move.invoice_pdf_report_id in attachments:
            move._fsc_sync_view_pdf()
            if move.fsc_view_pdf_id:
                attachments = (attachments - move.invoice_pdf_report_id) | move.fsc_view_pdf_id
        return attachments

    @api.model
    def _hook_if_success(self, moves_data, from_cron=False, allow_fallback_pdf=False):
        """Send & Print delivered the invoice: status "Sent" and an audit record of what was sent,
        how and to whom (the exact files with their SHA-256, as archived)."""
        super()._hook_if_success(moves_data, from_cron=from_cron, allow_fallback_pdf=allow_fallback_pdf)
        for move, move_data in moves_data.items():
            if not (move.fsc_is_gobd_document and move.state == 'posted' and move.fsc_issued_at):
                continue
            emailed = bool(move_data.get('send_mail') and move.partner_id.email)
            channels = [c for c, on in (('email', emailed), ('download', move_data.get('download'))) if on]
            if not channels:
                continue
            files = self._get_invoice_extra_attachments(move)
            sha = {r.attachment_id: r for r in move.sudo().fsc_archive_ids}
            recipients = []
            if emailed:
                # the people actually notified by the e-mail just posted (recipients + followers)
                comment = self.env.ref('mail.mt_comment')
                message = move.sudo().message_ids.filtered(lambda m: m.subtype_id == comment)[:1]
                recipients = sorted(set(filter(None, (message.notification_ids.res_partner_id | message.partner_ids).mapped('email'))))
            move._fsc_log('sent', new={
                'channel': ', '.join(channels),
                'recipients': recipients,
                'files': {f.name: (sha[f].sha256 if f in sha else None) for f in files},
                'version': max([sha[f].version for f in files if f in sha] or [1]),
                'status': move.fsc_status,
            })
            if not move.is_move_sent:
                move.sudo().is_move_sent = True

    def _download(self, attachment_ids, moves_data=None):
        """Send & Print -> Download: one GoBD invoice PDF is downloaded with its status stamp
        (PAID / CANCELLED). The stored original and the e-mail attachment stay unchanged."""
        if len(attachment_ids) == 1 and moves_data and len(moves_data) == 1:
            move = next(iter(moves_data))
            attachment = self.env['ir.attachment'].browse(attachment_ids[0])
            if (move.fsc_is_gobd_document and attachment.mimetype == 'application/pdf'
                    and move._fsc_stamp_kind() in ('paid', 'cancelled')):
                return {
                    'type': 'ir.actions.act_url',
                    'url': f'/finance_service_connector/invoice/{move.id}/pdf?download=1',
                    'close': True,
                }
        return super()._download(attachment_ids, moves_data=moves_data)
