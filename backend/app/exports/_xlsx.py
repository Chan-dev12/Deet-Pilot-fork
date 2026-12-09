"""Shared openpyxl layout helpers: banner rows, header blocks, bordered wrapped tables."""

from __future__ import annotations

import io
import math
from collections.abc import Sequence

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.exports._common import CLASS_COLOURS

_THIN = Side(style="thin", color="808080")
BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTRE = Alignment(wrap_text=True, vertical="center", horizontal="center")

RED_FILL = PatternFill("solid", fgColor="C00000")
AMBER_FILL = PatternFill("solid", fgColor="FFE699")
NOTICE_FILL = PatternFill("solid", fgColor="DDEBF7")
HEADER_FILL = PatternFill("solid", fgColor="D9D9D9")
GROUP_FILL = PatternFill("solid", fgColor="EDEDED")

_LINE_HEIGHT = 15.0  # points per wrapped text line at 10-11 pt


def class_fill(label: str) -> PatternFill | None:
    """Fill colour for a classification label; the label text is always written as well."""
    colour = CLASS_COLOURS.get(label.strip().lower())
    return PatternFill("solid", fgColor=colour) if colour else None


def _lines(text: str, width: float) -> int:
    chars_per_line = max(1.0, width * 1.15)
    return sum(max(1, math.ceil(len(part) / chars_per_line)) for part in text.split("\n"))


class SheetBuilder:
    """Writes one worksheet top-to-bottom, tracking the current row."""

    def __init__(self, ws: Worksheet, widths: Sequence[float]) -> None:
        self.ws = ws
        self.widths = list(widths)
        self.ncols = len(self.widths)
        self.row = 1
        for index, width in enumerate(self.widths, start=1):
            ws.column_dimensions[get_column_letter(index)].width = width
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    # -- low level ---------------------------------------------------------------------------
    @staticmethod
    def put(cell: Cell, value: str) -> None:
        """Write text as a literal string (never a formula) without illegal control characters."""
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
        cell.data_type = "s"

    def _merged(self, text: str, *, start_col: int = 1) -> Cell:
        cell = self.ws.cell(row=self.row, column=start_col)
        self.put(cell, text)
        if self.ncols > start_col:
            self.ws.merge_cells(
                start_row=self.row, start_column=start_col, end_row=self.row, end_column=self.ncols
            )
        return cell

    def _height(self, texts: Sequence[tuple[str, float]], minimum: float = _LINE_HEIGHT) -> None:
        lines = max((_lines(text, width) for text, width in texts), default=1)
        self.ws.row_dimensions[self.row].height = max(minimum, lines * _LINE_HEIGHT)

    # -- blocks ------------------------------------------------------------------------------
    def blank(self) -> None:
        self.row += 1

    def banner(self, text: str, fill: PatternFill = RED_FILL, colour: str = "FFFFFF") -> None:
        cell = self._merged(text)
        cell.font = Font(bold=True, size=14, color=colour)
        cell.fill = fill
        cell.alignment = CENTRE
        self._height([(text, sum(self.widths) * 0.75)], minimum=26)
        self.row += 1

    def title(self, text: str) -> None:
        cell = self._merged(text)
        cell.font = Font(bold=True, size=14)
        cell.alignment = Alignment(vertical="center")
        self.ws.row_dimensions[self.row].height = 22
        self.row += 1

    def notice(self, text: str, fill: PatternFill = NOTICE_FILL) -> None:
        cell = self._merged(text)
        cell.font = Font(bold=True, size=11)
        cell.fill = fill
        cell.alignment = WRAP
        cell.border = BORDER
        self._height([(text, sum(self.widths))])
        self.row += 1

    def section(self, text: str) -> None:
        cell = self._merged(text)
        cell.font = Font(bold=True, size=12)
        self.ws.row_dimensions[self.row].height = 20
        self.row += 1

    def label(self, text: str) -> None:
        cell = self._merged(text)
        cell.font = Font(bold=True)
        self.row += 1

    def text_block(self, text: str) -> None:
        cell = self._merged(text)
        cell.alignment = WRAP
        self._height([(text, sum(self.widths))])
        self.row += 1

    def key_values(self, pairs: Sequence[tuple[str, str]]) -> None:
        value_width = sum(self.widths[1:]) if self.ncols > 1 else self.widths[0]
        for label, value in pairs:
            label_cell = self.ws.cell(row=self.row, column=1)
            self.put(label_cell, label)
            label_cell.font = Font(bold=True)
            label_cell.alignment = WRAP
            value_cell = self._merged(value, start_col=2) if self.ncols > 1 else label_cell
            value_cell.alignment = WRAP
            self._height([(value, value_width), (label, self.widths[0])])
            self.row += 1

    # -- tables ------------------------------------------------------------------------------
    def table_header(self, headers: Sequence[str], *, freeze: bool = True) -> None:
        for index, text in enumerate(headers, start=1):
            cell = self.ws.cell(row=self.row, column=index)
            self.put(cell, text)
            cell.font = Font(bold=True)
            cell.fill = HEADER_FILL
            cell.border = BORDER
            cell.alignment = CENTRE
        self._height(list(zip(headers, self.widths, strict=False)))
        if freeze:
            self.ws.freeze_panes = f"A{self.row + 1}"
            self.ws.print_title_rows = f"{self.row}:{self.row}"
        self.row += 1

    def group_row(self, text: str) -> None:
        for index in range(1, self.ncols + 1):
            cell = self.ws.cell(row=self.row, column=index)
            cell.fill = GROUP_FILL
            cell.border = BORDER
        cell = self._merged(text)
        cell.font = Font(bold=True)
        self.row += 1

    def data_row(
        self,
        values: Sequence[str],
        fills: dict[int, PatternFill | None] | None = None,
        bold_first: bool = False,
    ) -> None:
        for index, text in enumerate(values, start=1):
            cell = self.ws.cell(row=self.row, column=index)
            self.put(cell, text)
            cell.border = BORDER
            cell.alignment = WRAP
            fill = (fills or {}).get(index - 1)
            if fill is not None:
                cell.fill = fill
                cell.font = Font(bold=True)
            if bold_first and index == 1:
                cell.font = Font(bold=True)
        self._height(list(zip(values, self.widths, strict=False)))
        self.row += 1

    def table(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        *,
        empty_text: str,
        freeze: bool = True,
        fill_columns: Sequence[int] = (),
    ) -> None:
        """Header row + bordered rows; ``fill_columns`` get a classification fill (text kept)."""
        self.table_header(headers, freeze=freeze)
        if not rows:
            self.data_row([empty_text] + [""] * (len(headers) - 1))
            return
        for values in rows:
            fills = {col: class_fill(values[col]) for col in fill_columns if col < len(values)}
            self.data_row(values, fills)


def new_workbook() -> Workbook:
    workbook = Workbook()
    workbook.properties.creator = "DataSheet Pilot"
    return workbook


def add_sheet(workbook: Workbook, title: str) -> Worksheet:
    """First call renames the default sheet; later calls append new sheets."""
    sheet = workbook.active
    if len(workbook.worksheets) == 1 and sheet is not None and sheet.max_row == 1 and (
        sheet.title == "Sheet" and sheet["A1"].value is None
    ):
        sheet.title = title
        return sheet
    return workbook.create_sheet(title)


def to_bytes(workbook: Workbook) -> bytes:
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
