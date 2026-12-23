"""Fichier Excel (.xlsx) écrit sans bibliothèque supplémentaire.

Les textes sont écrits comme des textes : Excel ne les exécute jamais comme des formules.
"""
import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.utils import timezone

CONTENT_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
RELATIONS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE = 'http://schemas.openxmlformats.org/package/2006'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
FORBIDDEN = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]')

# Styles des cellules : 0 texte, 1 titre, 2 date, 3 montant.
STYLES = (
    f'{XML}<styleSheet xmlns="{MAIN}"><numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs></styleSheet>')


def _cell(value, header=False):
    if value is None or value == '':
        return '<c/>'
    if isinstance(value, datetime):
        value = timezone.localtime(value).date() if timezone.is_aware(value) else value.date()
    if isinstance(value, date):
        return f'<c s="2"><v>{(value - date(1899, 12, 30)).days}</v></c>'
    if isinstance(value, Decimal):
        return f'<c s="3"><v>{value}</v></c>'
    if isinstance(value, int):
        return f'<c><v>{value}</v></c>'
    text = escape(FORBIDDEN.sub('', str(value)))
    return f'<c s="{int(header)}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def workbook(title, headers, rows):
    """Contenu d'un classeur d'une seule feuille."""
    lines = ['<row>' + ''.join(_cell(header, header=True) for header in headers) + '</row>']
    lines += ['<row>' + ''.join(_cell(value) for value in row) + '</row>' for row in rows]
    name = escape(re.sub(r'[\[\]:*?/\\]', ' ', title)[:31], {'"': '&quot;'})
    files = {
        '[Content_Types].xml': (
            f'{XML}<Types xmlns="{PACKAGE}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{CONTENT_TYPE}.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>'),
        '_rels/.rels': (
            f'{XML}<Relationships xmlns="{PACKAGE}/relationships">'
            f'<Relationship Id="rId1" Type="{RELATIONS}/officeDocument" Target="xl/workbook.xml"/></Relationships>'),
        'xl/workbook.xml': (
            f'{XML}<workbook xmlns="{MAIN}" xmlns:r="{RELATIONS}"><sheets>'
            f'<sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>'),
        'xl/_rels/workbook.xml.rels': (
            f'{XML}<Relationships xmlns="{PACKAGE}/relationships">'
            f'<Relationship Id="rId1" Type="{RELATIONS}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{RELATIONS}/styles" Target="styles.xml"/></Relationships>'),
        'xl/styles.xml': STYLES,
        'xl/worksheets/sheet1.xml': (
            f'{XML}<worksheet xmlns="{MAIN}"><cols><col min="1" max="{len(headers)}" width="18" customWidth="1"/></cols>'
            f'<sheetData>{"".join(lines)}</sheetData></worksheet>'),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path, content in files.items():
            archive.writestr(path, content)
    return buffer.getvalue()


def excel_response(filename, title, headers, rows):
    response = HttpResponse(workbook(title, headers, rows), content_type=CONTENT_TYPE)
    response['Content-Disposition'] = f'attachment; filename="{filename}-{timezone.localdate():%Y-%m-%d}.xlsx"'
    response['Cache-Control'] = 'no-store'
    return response
