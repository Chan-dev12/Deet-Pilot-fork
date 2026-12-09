"""Shared ReportLab layout: landscape A4, header line, diagonal watermark, 'Page x of y'."""

from __future__ import annotations

import io
from collections.abc import Sequence
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    CondPageBreak,
    Flowable,
        Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.exports._common import CLASS_COLOURS
from app.exports._fonts import FontSet, get_fonts

PAGE = landscape(A4)
MARGIN = 12 * mm
USABLE_WIDTH = PAGE[0] - 2 * MARGIN
_GRID = colors.HexColor("#808080")
_HEADER_BG = colors.HexColor("#D9D9D9")
_GROUP_BG = colors.HexColor("#EDEDED")
RED = colors.HexColor("#C00000")
AMBER = colors.HexColor("#FFE699")
NOTICE_BG = colors.HexColor("#DDEBF7")


def _numbered_canvas(font: str) -> type[Canvas]:
    """Canvas that defers page output so every page can show 'Page x of y'."""

    class NumberedCanvas(Canvas):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._page_states: list[dict[str, Any]] = []

        def showPage(self) -> None:  # noqa: N802 (ReportLab API)
            self._page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._page_states)
            for state in self._page_states:
                self.__dict__.update(state)
                self.setFont(font, 8)
                self.setFillColor(colors.black)
                self.drawRightString(
                    PAGE[0] - MARGIN, 7 * mm, f"Page {self._pageNumber} of {total}"
                )
                Canvas.showPage(self)
            Canvas.save(self)

    return NumberedCanvas


class PdfBuilder:
    """Collects flowables for one landscape A4 report and renders it to bytes."""

    def __init__(
        self,
        *,
        title: str,
        header_line: str,
        footer_note: str,
        watermark: str | None = None,
    ) -> None:
        self.fonts: FontSet = get_fonts()
        self.doc_title = title
        self.header_line = header_line
        self.footer_note = footer_note
        self.watermark = watermark
        self.story: list[Flowable] = []
        regular, bold = self.fonts.regular, self.fonts.bold
        self.s_body = ParagraphStyle("body", fontName=regular, fontSize=9, leading=11.5)
        self.s_cell = ParagraphStyle("cell", fontName=regular, fontSize=7.5, leading=9.2)
        self.s_cell_bold = ParagraphStyle("cellb", parent=self.s_cell, fontName=bold)
        self.s_title = ParagraphStyle(
            "title", fontName=bold, fontSize=15, leading=19, spaceAfter=4
        )
        self.s_heading = ParagraphStyle(
            "heading", fontName=bold, fontSize=11.5, leading=14, spaceBefore=8, spaceAfter=4
        )
        self.s_sub = ParagraphStyle(
            "sub", fontName=bold, fontSize=9, leading=11.5, spaceBefore=4, spaceAfter=2
        )
        self.s_banner = ParagraphStyle(
            "banner", fontName=bold, fontSize=10.5, leading=13, textColor=colors.white
        )
        self.s_banner_body = ParagraphStyle(
            "bannerbody", fontName=regular, fontSize=9, leading=11.5, textColor=colors.white
        )
        self.s_notice = ParagraphStyle("notice", fontName=bold, fontSize=9.5, leading=12)

    # -- text ---------------------------------------------------------------------------------
    def text(self, value: str) -> str:
        """Font-safe, XML-escaped paragraph markup (newlines become line breaks)."""
        return escape(self.fonts.safe(value)).replace("\n", "<br/>")

    def para(self, value: str, style: ParagraphStyle | None = None) -> Paragraph:
        return Paragraph(self.text(value), style or self.s_body)

    # -- blocks -------------------------------------------------------------------------------
    def title(self, value: str) -> None:
        self.story.append(self.para(value, self.s_title))

    def heading(self, value: str) -> None:
        # Start a new page rather than leave a heading orphaned at the bottom of one.
        self.story.append(CondPageBreak(35 * mm))
        self.story.append(self.para(value, self.s_heading))

    def subheading(self, value: str) -> None:
        self.story.append(CondPageBreak(30 * mm))
        self.story.append(self.para(value, self.s_sub))

    def paragraph(self, value: str) -> None:
        self.story.append(self.para(value))

    def spacer(self, height: float = 4 * mm) -> None:
        self.story.append(Spacer(1, height))

    def boxed(
        self, lines: Sequence[str], *, background: colors.Color, banner: bool = False
    ) -> None:
        """Full-width box: first line bold (white on dark for banners), further lines plain."""
        first = self.s_banner if banner else self.s_notice
        rest = self.s_banner_body if banner else self.s_body
        cells = [[self.para(line, first if i == 0 else rest)] for i, line in enumerate(lines)]
        table = Table(cells, colWidths=[USABLE_WIDTH])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), background),
                    ("BOX", (0, 0), (-1, -1), 0.8, _GRID),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        self.story.append(table)
        self.spacer(2 * mm)

    def key_values(self, pairs: Sequence[tuple[str, str]]) -> None:
        rows = [[self.para(k, self.s_cell_bold), self.para(v, self.s_cell)] for k, v in pairs]
        table = Table(rows, colWidths=[0.16 * USABLE_WIDTH, 0.84 * USABLE_WIDTH])
        table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
                    ("BACKGROUND", (0, 0), (0, -1), _GROUP_BG),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        self.story.append(table)
        self.spacer(3 * mm)

    def table(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        fractions: Sequence[float],
        *,
        empty_text: str,
        fill_columns: Sequence[int] = (),
        groups: Sequence[tuple[str, Sequence[Sequence[str]]]] | None = None,
    ) -> None:
        """Bordered table with a repeating header row.

        ``groups`` (title, rows) renders bold full-width group rows; otherwise ``rows`` is used.
        Classification cells in ``fill_columns`` keep their text and get a fill colour.
        """
        widths = [f * USABLE_WIDTH for f in fractions]
        data: list[list[Paragraph | str]] = [[self.para(h, self.s_cell_bold) for h in headers]]
        commands: list[tuple[Any, ...]] = [
            ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
            ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]
        sections = list(groups) if groups is not None else [("", rows)]
        for group_title, group_rows in sections:
            if group_title:
                index = len(data)
                data.append([self.para(group_title, self.s_cell_bold)] + [""] * (len(headers) - 1))
                commands += [
                    ("SPAN", (0, index), (-1, index)),
                    ("BACKGROUND", (0, index), (-1, index), _GROUP_BG),
                ]
            for values in group_rows:
                index = len(data)
                data.append([self.para(v, self.s_cell) for v in values])
                for col in fill_columns:
                    label = values[col].strip().lower() if col < len(values) else ""
                    if label in CLASS_COLOURS:
                        fill = colors.HexColor("#" + CLASS_COLOURS[label])
                        commands.append(("BACKGROUND", (col, index), (col, index), fill))
        if len(data) == 1:
            data.append([self.para(empty_text, self.s_cell)] + [""] * (len(headers) - 1))
            commands.append(("SPAN", (0, 1), (-1, 1)))
        table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle(commands))
        self.story.append(table)
        self.spacer(3 * mm)

    # -- rendering ----------------------------------------------------------------------------
    def _decorate(self, canvas: Canvas, _doc: SimpleDocTemplate) -> None:
        fonts = self.fonts
        width, height = PAGE
        canvas.saveState()
        if self.watermark:
            canvas.setFillColor(colors.Color(0.80, 0.80, 0.80))
            canvas.setFont(fonts.bold, 44)
            canvas.translate(width / 2, height / 2)
            canvas.rotate(30)
            canvas.drawCentredString(0, 0, fonts.safe(self.watermark))
            canvas.rotate(-30)
            canvas.translate(-width / 2, -height / 2)
        canvas.setFont(fonts.regular, 8)
        canvas.setFillColor(colors.black)
        canvas.drawString(MARGIN, height - 8 * mm, fonts.safe(self.header_line))
        if self.watermark:
            canvas.setFont(fonts.bold, 8)
            canvas.setFillColor(RED)
            canvas.drawRightString(width - MARGIN, height - 8 * mm, fonts.safe(self.watermark))
        canvas.setStrokeColor(_GRID)
        canvas.setLineWidth(0.4)
        canvas.line(MARGIN, height - 9.5 * mm, width - MARGIN, height - 9.5 * mm)
        canvas.setFont(fonts.regular, 7.5)
        canvas.setFillColor(colors.black)
        canvas.drawString(MARGIN, 7 * mm, fonts.safe(self.footer_note))
        canvas.restoreState()

    def build(self) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=PAGE,
            leftMargin=MARGIN,
            rightMargin=MARGIN,
            topMargin=14 * mm,
            bottomMargin=13 * mm,
            title=self.fonts.safe(self.doc_title),
            author="DataSheet Pilot",
            creator="DataSheet Pilot",
            invariant=1,
        )
        doc.build(
            self.story,
            onFirstPage=self._decorate,
            onLaterPages=self._decorate,
            canvasmaker=_numbered_canvas(self.fonts.regular),
        )
        return buffer.getvalue()
