"""Fabrique le fichier PDF, avec ReportLab et une police intégrée à l'application."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from .engine import small_picture

FONT_FOLDER = Path(__file__).resolve().parent / 'fonts'


class PdfUnavailable(Exception):
    """PDF impossible : la page à imprimer depuis le navigateur prend le relais."""


@lru_cache(maxsize=1)
def _fonts():
    """Charge la police une seule fois. Renvoie les caractères qu'elle sait dessiner."""
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError as error:
        raise PdfUnavailable(
            "Le module « reportlab » n'est pas installé : lancez « pip install reportlab », puis redémarrez.") from error
    regular = TTFont('Doc', str(FONT_FOLDER / 'LiberationSans-Regular.ttf'))
    bold = TTFont('Doc-Bold', str(FONT_FOLDER / 'LiberationSans-Bold.ttf'))
    pdfmetrics.registerFont(regular)
    pdfmetrics.registerFont(bold)
    pdfmetrics.registerFontFamily('Doc', normal='Doc', bold='Doc-Bold', italic='Doc', boldItalic='Doc-Bold')
    return frozenset(regular.face.charToGlyph) & frozenset(bold.face.charToGlyph)


def _all_text(document, clinic):
    yield from (document.title, document.subtitle, document.patient_name, document.doctor_name,
                document.signature_label, clinic.name, clinic.address, clinic.phone)
    if document.profile:
        yield from (document.profile.speciality, document.profile.order_number)
    for block in document.blocks:
        yield from (block.text, block.label)
        for cell in block.cells:
            yield from (cell if isinstance(cell, list) else [cell])


def render(document, options, clinic, user, code='', mention='', verify_url=''):
    """Le PDF en octets. « options » vient de documents.views.print_options."""
    known = _fonts()
    text = ''.join(str(part or '') for part in _all_text(document, clinic)).replace('☐', '')
    if any(ord(sign) not in known for sign in text if sign not in '\n\r\t'):
        raise PdfUnavailable("Ce document contient des caractères que le PDF ne sait pas écrire, par exemple en arabe.")
    return _Renderer(document, options, clinic, user, code, mention, verify_url).run()


class _Renderer:
    def __init__(self, document, options, clinic, user, code, mention, verify_url):
        from reportlab.lib.pagesizes import A4, A5
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        self.document, self.options, self.clinic, self.user = document, options, clinic, user
        self.code, self.mention, self.verify_url = code, mention, verify_url
        self.mm = mm
        self.size = A4 if options['paper'] == 'A4' else A5
        self.width, self.height = self.size
        self.scale = 1.414 if options['paper'] == 'A4' else 1  # papier à en-tête : mêmes positions, agrandies
        self.header = options['header']
        size = 11 if options['paper'] == 'A4' else 9.5
        self.base = ParagraphStyle('base', fontName='Doc', fontSize=size, leading=size * 1.35, spaceAfter=size * 0.6,
                                   splitLongWords=True)
        self.small = ParagraphStyle('small', parent=self.base, fontSize=size - 2, leading=(size - 2) * 1.3, spaceAfter=0)
        self.left = 15 * mm if self.header else 20 * mm
        self.right = 15 * mm if self.header else 10 * mm

    def style(self, **changes):
        from reportlab.lib.styles import ParagraphStyle
        return ParagraphStyle('variant', parent=self.base, **changes)

    def paragraph(self, text, style=None, label=''):
        from reportlab.platypus import Paragraph
        # Tout texte saisi est échappé : une balise tapée dans le dossier s'imprime telle quelle.
        text = escape(str(text or '')).replace('\r\n', '\n').replace('\n', '<br/>')
        return Paragraph(f"<b>{escape(label)} :</b> {text}" if label else text, style or self.base)

    # --- Parties fixes des pages ---

    def first_page(self, canvas, _):
        canvas.saveState()
        if self.header:
            self.draw_header(canvas)
        else:
            self.draw_on_letterhead(canvas)
        canvas.restoreState()

    def draw_header(self, canvas):
        mm, document = self.mm, self.document
        top, x = self.height - 8 * mm, self.left
        if self.clinic.logo:
            picture = self.picture(self.clinic.logo, 32 * mm, 20 * mm)
            if picture:
                picture.drawOn(canvas, x, top - picture.drawHeight)
                x += picture.drawWidth + 4 * mm
        half = (self.width - self.left - self.right) * 0.58
        lines = [(self.clinic.name, True), (self.clinic.address, False),
                 (f"Tél. : {self.clinic.phone}" if self.clinic.phone else '', False)]
        self.draw_lines(canvas, lines, x, top, self.left + half - x)
        profile = document.profile
        lines = [(document.doctor_name, True), (profile.speciality if profile else '', False),
                 (f"N° d'ordre : {profile.order_number}" if profile and profile.order_number else '', False)]
        self.draw_lines(canvas, lines, self.left + half + 3 * mm, top, self.width - self.right - self.left - half - 3 * mm)
        canvas.setLineWidth(0.6)
        canvas.line(self.left, self.height - 32 * mm, self.width - self.right, self.height - 32 * mm)

    def draw_lines(self, canvas, lines, x, top, width):
        for text, bold in lines:
            if text and top > self.height - 31 * self.mm:
                style = self.style(fontName='Doc-Bold' if bold else 'Doc', spaceAfter=0,
                                   fontSize=self.base.fontSize + (1 if bold else -1))
                paragraph = self.paragraph(text, style)
                _, height = paragraph.wrap(width, 20 * self.mm)
                paragraph.drawOn(canvas, x, top - height)
                top -= height

    def draw_on_letterhead(self, canvas):
        """Papier déjà imprimé : le nom, l'âge et la date tombent sur les lignes prévues."""
        entries = []
        if self.options['show_date']:
            entries.append((95, 32, f"{self.document.day:%d/%m/%Y}", 50))
        if self.options['show_name']:
            entries += [(40, 40, self.document.patient_name, 83), (125, 40, self.document.age, 22)]
        for x, y, text, width in entries:
            size = 10.5 * (1.15 if self.scale > 1 else 1)
            while size > 6 and canvas.stringWidth(text, 'Doc', size) > width * self.scale * self.mm:
                size -= 0.5
            canvas.setFont('Doc', size)
            canvas.drawString(x * self.scale * self.mm, self.height - (y + 3.4) * self.scale * self.mm, text)

    def later_pages(self, canvas, _):
        canvas.saveState()
        canvas.setFont('Doc', 8)
        name = self.document.patient_name if self.options['show_name'] else ''
        canvas.drawString(self.left, self.height - 10 * self.mm, ' · '.join(filter(None, (
            name, self.document.title, self.document.subtitle)))[:110])
        canvas.restoreState()

    # --- Contenu ---

    def picture(self, file, width, height, turn=False):
        from reportlab.platypus import Image
        content = small_picture(file, 1800 if turn else 900)
        if content is None:
            return None
        if turn:
            from PIL import Image as Picture
            with Picture.open(content) as opened:
                if opened.width > opened.height * 1.1:  # un tracé en largeur remplit mieux la page tourné
                    turned = BytesIO()
                    opened.rotate(90, expand=True).save(turned, 'PNG')
                    turned.seek(0)
                    content = turned
            content.seek(0)
        return Image(content, width=width, height=height, kind='proportional', mask='auto')

    def title(self):
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT
        from reportlab.platypus import Spacer, Table
        size = self.base.fontSize
        parts = []
        if self.header:
            left = f"{self.document.patient_name}, {self.document.age}".strip(', ') if self.options['show_name'] else ''
            right = f"Le {self.document.day:%d/%m/%Y}" if self.options['show_date'] else ''
            if left or right:
                parts.append(Table([[self.paragraph(left, label='Patient') if left else '',
                                     self.paragraph(right, self.style(alignment=TA_RIGHT))]],
                                   colWidths=[(self.width - self.left - self.right) * part for part in (0.7, 0.3)],
                                   style=[('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                          ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
        parts.append(self.paragraph(self.document.title, self.style(
            alignment=TA_CENTER, fontName='Doc-Bold', fontSize=size + 3, leading=(size + 3) * 1.25, spaceAfter=2)))
        centered = self.style(alignment=TA_CENTER, spaceAfter=2, fontSize=size - 1)
        for text in filter(None, (self.document.subtitle, self.mention)):
            parts.append(self.paragraph(text, centered))
        return parts + [Spacer(1, 4 * self.mm)]

    def body(self):
        """Une liste rassemble ce qui ne se coupe pas entre deux pages."""
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT
        from reportlab.platypus import Table
        width = self.width - self.left - self.right
        for block in self.document.blocks:
            if block.kind == 'picture':
                continue
            if block.kind == 'text' and '☐' in block.text:
                yield self.check_boxes(block.text)
            elif block.kind == 'text':
                yield self.paragraph(block.text, self.style(
                    alignment=TA_CENTER if block.align == 'center' else 0,
                    fontName='Doc-Bold' if block.bold else 'Doc'), block.label)
            elif block.kind == 'heading':
                yield self.paragraph(block.text, self.style(
                    fontName='Doc-Bold', spaceBefore=4, spaceAfter=3, keepWithNext=1))
            elif block.kind == 'item':
                posology, instructions, quantity = block.cells
                row = Table([[self.paragraph(posology, self.style(spaceAfter=0)),
                              self.paragraph(instructions, self.style(alignment=TA_CENTER, spaceAfter=0)),
                              self.paragraph(quantity, self.style(alignment=TA_RIGHT, spaceAfter=0))]],
                            colWidths=[(width - 5 * self.mm) * part for part in (0.42, 0.33, 0.25)],
                            style=[('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 1),
                                   ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                                   ('BOTTOMPADDING', (0, 0), (-1, -1), self.base.fontSize)], hAlign='RIGHT')
                yield [self.paragraph(block.text, self.style(fontName='Doc-Bold', spaceAfter=0)), row]
            elif block.kind == 'table':
                rows = [[self.paragraph(cell, self.small) for cell in row] for row in block.cells]
                yield Table(rows, colWidths=[width * part for part in (0.32, 0.28, 0.22, 0.18)], repeatRows=1,
                            spaceAfter=3 * self.mm,
                            style=[('GRID', (0, 0), (-1, -1), 0.4, colors.grey), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                   ('BACKGROUND', (0, 0), (-1, 0), colors.whitesmoke),
                                   ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2)])

    def pictures(self):
        from reportlab.platypus import PageBreak
        width = self.width - self.left - self.right
        for block in self.document.blocks:
            if block.kind == 'picture':
                yield PageBreak()
                yield self.paragraph(block.text, self.style(fontName='Doc-Bold'))
                picture = self.picture(block.file, width, self.height - 50 * self.mm, turn=True)
                yield picture or self.paragraph("Image illisible : joignez le tracé à part.")

    def signed_body(self):
        """La signature reste avec la fin du texte : jamais seule sur une feuille."""
        from reportlab.platypus import KeepTogether, Paragraph
        parts = list(self.body())
        last = parts.pop() if parts and isinstance(parts[-1], (Paragraph, list)) else []
        parts = [KeepTogether(part) if isinstance(part, list) else part for part in parts]
        return [*parts, KeepTogether([*(last if isinstance(last, list) else [last]), *self.signature()])]

    def check_boxes(self, text):
        """La police n'a pas de case à cocher : elle est dessinée."""
        from reportlab.platypus import Table
        labels = [part.strip() for part in text.split('☐') if part.strip()]
        cells = [cell for label in labels for cell in ('', self.paragraph(label, self.style(spaceAfter=0)))]
        box, wide = 4 * self.mm, 45 * self.mm
        return Table([cells], colWidths=[box, wide] * len(labels), rowHeights=[box], hAlign='LEFT',
                     spaceBefore=3 * self.mm, spaceAfter=5 * self.mm,
                     style=[('BOX', (index, 0), (index, 0), 0.8, 'black') for index in range(0, len(cells), 2)]
                     + [('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 0),
                        ('BOTTOMPADDING', (0, 0), (-1, -1), 0)])

    def signature(self):
        from reportlab.lib.enums import TA_CENTER
        from reportlab.platypus import Spacer, Table
        mm = self.mm
        left = []
        if self.verify_url:
            left.append(self.qr_code())
        if self.code:
            left.append(self.paragraph(f"Code : {self.code}", self.small))
        center = self.style(alignment=TA_CENTER, spaceAfter=2)
        right = [self.paragraph(self.document.doctor_name, self.style(
            alignment=TA_CENTER, fontName='Doc-Bold', spaceAfter=2))] if self.document.doctor else []
        pictures = []
        if self.options['signature']:
            files = self.document.signature_files(self.user)
            pictures = [self.picture(file, 33 * mm if len(files) == 2 else 50 * mm, 24 * mm) for file in files]
            pictures = [picture for picture in pictures if picture]
        if pictures:
            right.append(Table([pictures], style=[('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                                                  ('LEFTPADDING', (0, 0), (-1, -1), 1), ('RIGHTPADDING', (0, 0), (-1, -1), 1)]))
        elif self.document.doctor or self.document.patient_signature:
            right += [self.paragraph(self.document.signature_label, center), Spacer(1, 18 * mm)]
        if not left and not right:
            return []
        width = self.width - self.left - self.right
        return [Spacer(1, 6 * mm), Table(
            [[left or '', right or '']], colWidths=[width * 0.4, width * 0.6],
            style=[('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                   ('RIGHTPADDING', (0, 0), (-1, -1), 0)])]

    def qr_code(self):
        from reportlab.graphics.barcode.qr import QrCodeWidget
        from reportlab.graphics.shapes import Drawing
        size = 24 * self.mm
        widget = QrCodeWidget(self.verify_url, barLevel='M')
        x1, y1, x2, y2 = widget.getBounds()
        drawing = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
        drawing.add(widget)
        return drawing

    def run(self):
        from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageTemplate
        mm = self.mm
        width = self.width - self.left - self.right
        top = 34 * mm if self.header else 58 * self.scale * mm
        bottom = 13 * mm

        def frame(name, start):
            return Frame(self.left, bottom, width, self.height - start - bottom, id=name,
                         leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

        output = BytesIO()
        template = BaseDocTemplate(
            output, pagesize=self.size, title=f"{self.document.title} {self.document.subtitle}".strip(),
            author=self.document.doctor_name or self.clinic.name or 'Medical Soft', creator='Medical Soft')
        template.addPageTemplates([
            PageTemplate(id='first', frames=[frame('first', top)], onPage=self.first_page),
            PageTemplate(id='later', frames=[frame('later', 15 * mm)], onPage=self.later_pages)])
        template.build([NextPageTemplate('later'), *self.title(), *self.signed_body(), *self.pictures()], canvasmaker=_numbered_canvas(self.right))
        return output.getvalue()


def _numbered_canvas(right):
    """Écrit « Page 1 / 2 », seulement quand il y a plusieurs pages."""
    from reportlab.pdfgen.canvas import Canvas

    class NumberedCanvas(Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            for number, state in enumerate(self._pages, start=1):
                self.__dict__.update(state)
                if len(self._pages) > 1:
                    self.setFont('Doc', 8)
                    self.drawRightString(self._pagesize[0] - right, 18, f"Page {number} / {len(self._pages)}")
                super().showPage()
            super().save()

    return NumberedCanvas
