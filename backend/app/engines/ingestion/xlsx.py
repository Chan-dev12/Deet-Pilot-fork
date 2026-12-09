"""xlsx -> rows (openpyxl, cached values, merged ranges resolved to their top-left cell).

Numeric cells are read as the sheet SHOWS them (P1: the quote is what the engineer sees): a
cell stored as 0.85 with format ``0%`` reads "85%", 1.5 with ``0.00`` reads "1.50" (the stated
precision is kept, D27), 119.921845317 with ``0`` reads "120". Only plain fixed-decimal / percent
formats are interpreted. When the displayed number differs from the stored one (rounding by the
format), or the format is one this reader does not interpret, the document gets a warning naming
the cells so the values are checked by an engineer (P3); the stored value is never silently
replaced by a guess.
"""

from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.engines.formatting import plain
from app.engines.ingestion.detect import check_xlsx_archive
from app.engines.types import Cell, DocumentContent, Row, SourceLocation

# One section of a number format that this reader reproduces exactly: integer digits ending in
# '0' (optional ',' grouping), optional fixed decimals ('.00'), optional trailing '%'.
_SIMPLE_SECTION = re.compile(r"^(?P<int>[#0,]*0)(?:\.(?P<dec>0+))?(?P<pct>%)?$")
_LISTED_CELLS = 10


def cell_text(value: object) -> str:
    """Verbatim text of a cached cell value (no float arithmetic)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return plain(Decimal(repr(value)))
    if isinstance(value, Decimal):
        return plain(value)
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    return str(value).strip()


@dataclass(frozen=True)
class NumericDisplay:
    """How a numeric cell reads. ``text`` is what the sheet shows (or the stored value when the
    format is not interpreted); ``stored`` is the stored value, verbatim."""

    text: str
    stored: str
    interpreted: bool  # False: the number format was not reproduced; ``text`` is the stored value

    @property
    def differs(self) -> bool:
        """The displayed NUMBER differs from the stored one (rounded by the format)."""
        if not self.interpreted:
            return False
        shown = Decimal(self.text.replace(",", "").rstrip("%"))
        if self.text.endswith("%"):
            shown = shown.scaleb(-2)
        return shown != Decimal(self.stored)


def _stored_decimal(value: int | float | Decimal) -> Decimal:
    if isinstance(value, float):
        return Decimal(repr(value))
    return Decimal(value)


def _format_section(value: Decimal, section: str) -> str | None:
    m = _SIMPLE_SECTION.fullmatch(section)
    if m is None:
        return None
    int_part, decimals, pct = m.group("int"), len(m.group("dec") or ""), bool(m.group("pct"))
    scaled = value.scaleb(2) if pct else value
    # Excel rounds half away from zero (Decimal ROUND_HALF_UP), on the decimal value.
    rounded = scaled.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    if value < 0 and rounded == 0:
        return None  # "-0" vs "0" display is not reproduced; read the stored value instead
    whole, _, frac = format(abs(rounded), "f").partition(".")
    if "," in int_part:
        whole = format(int(whole), ",")
    else:
        whole = whole.zfill(int_part.count("0"))
    text = whole + ("." + frac if decimals else "")
    if value < 0:
        text = "-" + text
    return text + ("%" if pct else "")


def numeric_display(value: int | float | Decimal, number_format: str | None) -> NumericDisplay:
    """The text a numeric cell shows under its number format (simple formats only)."""
    stored_value = _stored_decimal(value)
    stored = plain(stored_value)
    fmt = (number_format or "General").strip()
    if fmt.casefold() == "general":
        return NumericDisplay(stored, stored, True)
    if '"' in fmt or "\\" in fmt:  # quoted literals / escapes may hide ';' or units
        return NumericDisplay(stored, stored, False)
    sections = fmt.split(";")
    if stored_value < 0 and len(sections) > 1:
        return NumericDisplay(stored, stored, False)  # custom negative section
    if stored_value == 0 and len(sections) > 2:
        return NumericDisplay(stored, stored, False)  # custom zero section
    text = _format_section(stored_value, sections[0].strip())
    if text is None:
        return NumericDisplay(stored, stored, False)
    return NumericDisplay(text, stored, True)


def _listed(items: list[str]) -> str:
    shown = ", ".join(items[:_LISTED_CELLS])
    more = len(items) - _LISTED_CELLS
    return shown + (f" and {more} more" if more > 0 else "")


def read_xlsx(data: bytes) -> DocumentContent:
    check_xlsx_archive(data, "workbook")
    workbook = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    rows: list[Row] = []
    warnings: list[str] = []
    try:
        for sheet in workbook.worksheets:
            if sheet.sheet_state != "visible":
                warnings.append(f"Sheet '{sheet.title}' is hidden; its cells were read as well.")
            covered: set[tuple[int, int]] = set()
            for merged in sheet.merged_cells.ranges:
                for r in range(merged.min_row, merged.max_row + 1):
                    for c in range(merged.min_col, merged.max_col + 1):
                        if (r, c) != (merged.min_row, merged.min_col):
                            covered.add((r, c))
            rounded: list[str] = []
            uninterpreted: list[str] = []
            for sheet_row in sheet.iter_rows():
                cells: list[Cell] = []
                for cell in sheet_row:
                    if cell.row is None or cell.column is None:
                        continue
                    if (cell.row, cell.column) in covered:
                        continue
                    ref = f"{get_column_letter(cell.column)}{cell.row}"
                    value = cell.value
                    if isinstance(value, int | float | Decimal) and not isinstance(value, bool):
                        shown = numeric_display(value, cell.number_format)
                        text = shown.text
                        if not shown.interpreted:
                            uninterpreted.append(f"{ref} (format '{cell.number_format}')")
                        elif shown.differs:
                            rounded.append(f"{ref} (shows '{shown.text}', stores {shown.stored})")
                    else:
                        text = cell_text(value)
                    if not text:
                        continue
                    location = SourceLocation(
                        kind="excel_cell",
                        sheet=sheet.title,
                        cell=ref,
                        row_index=cell.row - 1,
                        col_index=cell.column - 1,
                    )
                    cells.append(Cell(text=text, location=location))
                if cells:
                    rows.append(
                        Row(cells=cells, text=" | ".join(c.text for c in cells), sheet=sheet.title)
                    )
            if rounded:
                warnings.append(
                    f"Sheet '{sheet.title}': the number format rounds the stored value in "
                    f"{_listed(rounded)}. The displayed value was read; check it against the "
                    "stored value before relying on it."
                )
            if uninterpreted:
                warnings.append(
                    f"Sheet '{sheet.title}': the number format of {_listed(uninterpreted)} is not "
                    "interpreted. The stored value was read and may differ from what the sheet "
                    "shows; check it."
                )
        sheets = [ws.title for ws in workbook.worksheets]
    finally:
        workbook.close()
    return DocumentContent(file_kind="xlsx", rows=rows, sheets=sheets, warnings=warnings)
