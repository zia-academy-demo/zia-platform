"""A tiny .xlsx writer: no third-party packages, so the nightly backup works on the live server as it is.

Sheets are (name, headers, rows); every cell is a string or a number. Text is written inline, so Arabic,
mixed Arabic/English and long notes all survive without a shared-strings table. Each sheet opens
right-to-left with the header row frozen and readable column widths.
"""
import io
import zipfile
from xml.sax.saxutils import escape

MAX_CELL = 32000


def col_letter(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _clean(v):
    s = str(v)
    s = "".join(ch for ch in s if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return s[:MAX_CELL]


def _cell(ref, value, style=0):
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        value = "نعم" if value else "لا"
    if isinstance(value, (int, float)):
        num = ("%d" % value) if float(value).is_integer() else ("%s" % round(float(value), 2))
        return '<c r="%s" s="%d"><v>%s</v></c>' % (ref, style, num)
    return '<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, escape(_clean(value)))


def _sheet_xml(headers, rows):
    widths = []
    for i, h in enumerate(headers):
        longest = len(str(h))
        for r in rows[:400]:
            if i < len(r) and r[i] is not None:
                longest = max(longest, min(len(str(r[i])), 60))
        widths.append(min(max(longest + 3, 10), 60))
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<sheetViews><sheetView rightToLeft="1" tabSelected="0" workbookViewId="0">',
           '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
           "<cols>"]
    for i, w in enumerate(widths, start=1):
        out.append('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, w))
    out.append("</cols><sheetData>")
    head = "".join(_cell(col_letter(i) + "1", h, 1) for i, h in enumerate(headers, start=1))
    out.append('<row r="1">%s</row>' % head)
    for n, row in enumerate(rows, start=2):
        cells = "".join(_cell(col_letter(i) + str(n), v) for i, v in enumerate(row, start=1))
        out.append('<row r="%d">%s</row>' % (n, cells))
    out.append("</sheetData></worksheet>")
    return "".join(out)


STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFF2E6EE"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border/></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def build(sheets):
    """sheets: list of (name, headers, rows). Returns the .xlsx bytes."""
    sheets = [s for s in sheets if s]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        overrides = "".join(
            '<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i
            for i in range(1, len(sheets) + 1))
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + overrides + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        entries = "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(s[0][:31]), i, i)
                          for i, s in enumerate(sheets, start=1))
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets>' + entries + "</sheets></workbook>")
        rels = "".join(
            '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i)
            for i in range(1, len(sheets) + 1))
        rels += ('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                 % (len(sheets) + 1))
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + rels + "</Relationships>")
        z.writestr("xl/styles.xml", STYLES)
        for i, (name, headers, rows) in enumerate(sheets, start=1):
            z.writestr("xl/worksheets/sheet%d.xml" % i, _sheet_xml(headers, rows))
    return buf.getvalue()
