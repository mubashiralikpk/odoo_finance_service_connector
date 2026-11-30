# -*- coding: utf-8 -*-
"""Status stamps (PAID / CANCELLED / DRAFT) on invoice PDFs for preview and download,
the same way the Pitstop CRM marks its invoices.

GoBD: the stamp is only put on a *copy*. The issued original in the GoBD archive is
never changed (its SHA-256 stays valid); the copy keeps the embedded e-invoice XML."""
import io
import logging
import os

from odoo.tools.pdf import DecodedStreamObject, DictionaryObject, NameObject, NumberObject, OdooPdfFileReader, OdooPdfFileWriter, createStringObject

_logger = logging.getLogger(__name__)

STAMP_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'stamps')
STAMP_FILES = {
    ('paid', 'de'): 'paid_stamp_de.png',
    ('paid', 'en'): 'paid_stamp_en.png',
    ('cancelled', 'de'): 'cancelled_stamp_de.png',
    ('cancelled', 'en'): 'cancelled_stamp_en.png',
}
DRAFT_LABEL = {'de': 'Entwurf', 'en': 'Draft'}
MM = 72.0 / 25.4


def _stamp_image(kind, lang):
    from PIL import Image
    img = Image.open(os.path.join(STAMP_DIR, STAMP_FILES[(kind, lang)])).convert('RGBA')
    if kind == 'paid':
        img = img.rotate(22, expand=True, resample=Image.BICUBIC)   # tilted like the CRM's PAID stamp
    # soft rubber-stamp look (CRM: opacity 0.52)
    alpha = img.getchannel('A').point(lambda a: int(a * 0.55))
    img.putalpha(alpha)
    return img


def _overlay(kind, lang, width, height):
    """One transparent PDF page with the stamp, same size as the invoice page."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    if kind == 'draft':
        # grey corner ribbon, top left (CRM: "Entwurf")
        c.setFillColorRGB(0.37, 0.37, 0.37)
        p = c.beginPath()
        p.moveTo(0, height - 24 * MM)
        p.lineTo(24 * MM, height)
        p.lineTo(52 * MM, height)
        p.lineTo(0, height - 52 * MM)
        p.close()
        c.drawPath(p, fill=1, stroke=0)
        c.saveState()
        c.translate(15 * MM, height - 30 * MM)
        c.rotate(45)
        c.setFillColorRGB(1, 1, 1)
        c.setFont('Helvetica-Bold', 11)
        c.drawCentredString(0, 0, DRAFT_LABEL[lang])
        c.restoreState()
    else:
        img = _stamp_image(kind, lang)
        max_w, max_h = 58 * MM, 40 * MM
        w = max_w
        h = w * img.height / img.width
        if h > max_h:
            h = max_h
            w = h * img.width / img.height
        # centre of the article table area on page 1
        cx, cy = width / 2, height * 0.52
        # white scrub under the ink so the digits do not read through
        c.saveState()
        c.setFillColorRGB(1, 1, 1)
        c.setFillAlpha(0.45)
        sw, sh = max(w, h) * 0.92, min(w, h) * 0.55
        c.roundRect(cx - sw / 2, cy - sh / 2, sw, sh, 2.5 * MM, fill=1, stroke=0)
        c.restoreState()
        png = io.BytesIO()
        img.save(png, format='PNG')
        png.seek(0)
        c.drawImage(ImageReader(png), cx - w / 2, cy - h / 2, width=w, height=h, mask='auto')
    c.showPage()
    c.save()
    return buf.getvalue()


def stamp_pdf(pdf_bytes, kind, lang='en'):
    """Return a copy of pdf_bytes with the status stamp on page 1 (kind: paid, cancelled, draft)."""
    lang = 'de' if (lang or '').startswith('de') else 'en'
    try:
        reader = OdooPdfFileReader(io.BytesIO(pdf_bytes), strict=False)
        writer = OdooPdfFileWriter()
        writer.cloneReaderDocumentRoot(reader)   # keeps the embedded factur-x.xml and the metadata
        node = writer._root_object['/Pages'].getObject()
        while '/Kids' in node:                   # first page of the page tree
            node = node['/Kids'][0].getObject()
        first = reader.getPage(0)                # PageObject view of the same page
        box = first.mediaBox
        width, height = float(box.getWidth()), float(box.getHeight())
        overlay = OdooPdfFileReader(io.BytesIO(_overlay(kind, lang, width, height)), strict=False).getPage(0)
        if kind != 'draft':
            # the stamp is an image: drop reportlab's default Helvetica (an unembedded font breaks PDF/A)
            res = overlay['/Resources'].getObject()
            if '/Font' in res:
                del res['/Font']
        getattr(first, 'merge_page', None) and first.merge_page(overlay) or first.mergePage(overlay)
        for key in ('/Contents', '/Resources'):
            node[NameObject(key)] = first[key]   # write the merged page back into the cloned document
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception:  # noqa: BLE001  never block a download because of the stamp
        _logger.warning('Could not stamp the invoice PDF (%s)', kind, exc_info=True)
        return pdf_bytes


def replace_embedded_file(pdf_bytes, filename, data):
    """Return a copy of pdf_bytes whose embedded file `filename` (e.g. factur-x.xml) has new content.
    The file specification, its /AF relationship and the XMP metadata stay as they are."""
    from datetime import datetime, timezone
    reader = OdooPdfFileReader(io.BytesIO(pdf_bytes), strict=False)
    writer = OdooPdfFileWriter()
    writer.cloneReaderDocumentRoot(reader)
    names_tree = writer._root_object['/Names'].getObject()['/EmbeddedFiles'].getObject()
    names = names_tree['/Names']
    replaced = False
    for i in range(0, len(names) - 1, 2):
        if str(names[i]) != filename:
            continue
        spec = names[i + 1].getObject()
        ef = spec['/EF'].getObject()
        old = ef['/F'].getObject()
        params = DictionaryObject({
            NameObject('/Size'): NumberObject(len(data)),
            NameObject('/ModDate'): createStringObject(
                datetime.now(timezone.utc).strftime("D:%Y%m%d%H%M%S+00'00'")),
        })
        stream = DecodedStreamObject()
        stream.setData(data)
        stream.update({
            NameObject('/Type'): NameObject('/EmbeddedFile'),
            NameObject('/Params'): params,
        })
        if '/Subtype' in old:
            stream[NameObject('/Subtype')] = old['/Subtype']
        ref = writer._addObject(stream)
        ef[NameObject('/F')] = ref
        if '/UF' in ef:
            ef[NameObject('/UF')] = ref
        replaced = True
    if not replaced:
        raise ValueError('%s is not embedded in the PDF' % filename)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
