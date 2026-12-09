"""Deterministic PDF writers: text lines, ruled tables (text layer) and an image-only 'scan'."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from devtools.demo_data.layout import FieldRef, row_quote
from devtools.demo_data.scenario import ResolvedDocument, TableRow

GENERATOR_NAME = "DataSheet Pilot demo-data generator"
PAGE_W, PAGE_H = A4
MARGIN_X = 20 * mm
TOP_Y = PAGE_H - 22 * mm
FOOTER_Y = 14 * mm
LINE_STEP = 18
RED = colors.Color(0.75, 0, 0)
# The raster font has no en dash or superscript three; the 'scan' spells them plainly.
_RASTER_SAFE = str.maketrans({"–": "-", "³": "3"})

_TITLE = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=14, leading=18)
_BANNER = ParagraphStyle(
    "banner", fontName="Helvetica-Bold", fontSize=10, leading=14, textColor=RED
)
_BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14)


def _metadata(doc: ResolvedDocument, banner: str) -> dict[str, str]:
    return {
        "title": f"{doc.title} ({doc.file_name})",
        "author": GENERATOR_NAME,
        "subject": banner,
        "creator": GENERATOR_NAME,
    }


def write_pdf_lines(doc: ResolvedDocument, banner: str) -> tuple[bytes, dict[str, FieldRef]]:
    """One page of text lines; each scenario line becomes exactly one PDF text line."""
    buf = io.BytesIO()
    canvas = Canvas(buf, pagesize=A4, invariant=1)
    meta = _metadata(doc, banner)
    canvas.setTitle(meta["title"])
    canvas.setAuthor(meta["author"])
    canvas.setSubject(meta["subject"])
    canvas.setCreator(meta["creator"])

    refs: dict[str, FieldRef] = {}
    line_index = 0
    y = TOP_Y

    def draw(text: str, font: str, size: int, color: colors.Color = colors.black) -> None:
        nonlocal line_index
        if y < FOOTER_Y + 2 * LINE_STEP and y != FOOTER_Y:
            raise ValueError(f"{doc.path}: text does not fit on one page")
        canvas.setFillColor(color)
        canvas.setFont(font, size)
        canvas.drawString(MARGIN_X, y, text)
        line_index += 1

    draw(doc.title, "Helvetica-Bold", 14)
    y -= LINE_STEP + 4
    draw(banner, "Helvetica-Bold", 10, RED)
    y -= LINE_STEP
    if doc.subtitle:
        draw(doc.subtitle, "Helvetica", 10)
        y -= LINE_STEP
    for entry in doc.lines:
        y -= entry.gap_before * LINE_STEP
        if entry.field is not None:
            if entry.field in refs:
                raise ValueError(f"{doc.path}: field {entry.field} appears twice")
            refs[entry.field] = FieldRef(
                kind="pdf_text_line",
                location=f"p.1 line {line_index + 1}",
                quote=entry.text,
                details={"page": 1, "line_index": line_index},
            )
        bold = entry.style == "heading"
        draw(entry.text, "Helvetica-Bold" if bold else "Helvetica", 11 if bold else 10)
        y -= LINE_STEP
    y -= LINE_STEP
    for note in doc.notes:
        draw(note, "Helvetica-Oblique", 9)
        y -= LINE_STEP
    y = FOOTER_Y
    draw(f"{banner} · {doc.file_name}", "Helvetica-Oblique", 8, RED)
    canvas.showPage()
    canvas.save()
    return buf.getvalue(), refs


def _table_rows(doc: ResolvedDocument) -> list[TableRow]:
    return [r for r in [*doc.preamble, *doc.rows] if r.section is None]


def write_pdf_table(doc: ResolvedDocument, banner: str) -> tuple[bytes, dict[str, FieldRef]]:
    """Title lines plus one ruled Label | Value | Unit table (pdfplumber finds it by its grid)."""
    buf = io.BytesIO()
    template = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        invariant=1,
        **_metadata(doc, banner),
    )
    data_rows = _table_rows(doc)
    data: list[list[str]] = [list(doc.header)]
    refs: dict[str, FieldRef] = {}
    for row in data_rows:
        if row.field is not None:
            if row.field in refs:
                raise ValueError(f"{doc.path}: field {row.field} appears twice")
            row_index = len(data)
            refs[row.field] = FieldRef(
                kind="pdf_table_cell",
                location=f"p.1 table 1 r{row_index + 1} c2",
                quote=row_quote(row.label, row.value, row.unit),
                details={"page": 1, "table_index": 0, "row_index": row_index, "col_index": 1},
            )
        data.append([row.label or "", row.value or "", row.unit or ""])

    table = Table(data, colWidths=[62 * mm, 70 * mm, 24 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.85, 0.85, 0.85)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story: list = [Paragraph(escape(doc.title), _TITLE), Paragraph(escape(banner), _BANNER)]
    if doc.subtitle:
        story.append(Paragraph(escape(doc.subtitle), _BODY))
    story += [Spacer(1, 6 * mm), table, Spacer(1, 6 * mm)]
    story += [Paragraph(escape(note), _BODY) for note in doc.notes]

    def footer(canvas: Canvas, _template: SimpleDocTemplate) -> None:
        canvas.saveState()
        canvas.setFillColor(RED)
        canvas.setFont("Helvetica-Oblique", 8)
        canvas.drawString(MARGIN_X, FOOTER_Y, f"{banner} · {doc.file_name}")
        canvas.restoreState()

    template.build(story, onFirstPage=footer, onLaterPages=footer)
    if template.page != 1:
        raise ValueError(f"{doc.path}: table does not fit on one page")
    return buf.getvalue(), refs


def write_pdf_scanned(doc: ResolvedDocument, banner: str) -> tuple[bytes, dict[str, FieldRef]]:
    """An image-only page (no text layer) that looks like a scanned data sheet."""
    image = _render_scan_image(doc, banner)
    buf = io.BytesIO()
    canvas = Canvas(buf, pagesize=A4, invariant=1)
    meta = _metadata(doc, banner)
    canvas.setTitle(meta["title"])
    canvas.setAuthor(meta["author"])
    canvas.setSubject(meta["subject"])
    canvas.setCreator(meta["creator"])
    canvas.drawImage(ImageReader(image), 0, 0, width=PAGE_W, height=PAGE_H)
    canvas.showPage()
    canvas.save()
    return buf.getvalue(), {}


def _render_scan_image(doc: ResolvedDocument, banner: str) -> Image.Image:
    """Greyscale 120 dpi raster of the data sheet (pixels only; the PDF gets no text layer)."""
    width, height = 992, 1403  # A4 at 120 dpi
    image = Image.new("L", (width, height), color=246)
    pen = ImageDraw.Draw(image)

    def draw_text(xy: tuple[int, int], text: str, fill: int, font: ImageFont.FreeTypeFont) -> None:
        pen.text(xy, text.translate(_RASTER_SAFE), fill=fill, font=font)

    title_font = ImageFont.load_default(size=26)
    font = ImageFont.load_default(size=17)
    x0, y = 80, 70
    draw_text((x0, y), doc.title, 20, title_font)
    y += 44
    draw_text((x0, y), banner, 60, font)
    y += 34
    if doc.subtitle:
        draw_text((x0, y), doc.subtitle, 30, font)
        y += 34
    cols = [x0, x0 + 360, x0 + 680, width - 80]
    rows = [doc.header, *([r.label or "", r.value or "", r.unit or ""] for r in _table_rows(doc))]
    step = 30
    for cells in rows:
        for i, text in enumerate(cells):
            draw_text((cols[i] + 8, y + 6), text, 25, font)
        pen.line([(cols[0], y), (cols[-1], y)], fill=40, width=2)
        y += step
    pen.line([(cols[0], y), (cols[-1], y)], fill=40, width=2)
    top = y - step * len(rows)
    for x in cols:
        pen.line([(x, top), (x, y)], fill=40, width=2)
    y += 30
    for note in doc.notes:
        draw_text((x0, y), note, 40, font)
        y += 28
    draw_text((x0, height - 60), banner, 60, font)
    return image
