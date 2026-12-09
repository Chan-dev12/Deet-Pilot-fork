"""Deterministic xlsx writer for label/value/unit tables (B = label, C = value, D = unit)."""

from __future__ import annotations

import io
import zipfile
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.writer.excel import ExcelWriter

from devtools.demo_data.layout import FieldRef, row_quote, to_cell_number
from devtools.demo_data.scenario import ResolvedDocument, TableRow

FIXED_DATETIME = datetime(2026, 1, 1, 0, 0, 0)  # naive = UTC for openpyxl core properties
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
GENERATOR_NAME = "DataSheet Pilot demo-data generator"

_THIN = Side(style="thin", color="808080")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_HEADER_FILL = PatternFill("solid", fgColor="D9D9D9")
_SECTION_FILL = PatternFill("solid", fgColor="EDEDED")
_BANNER_FONT = Font(bold=True, color="C00000")


def write_xlsx(doc: ResolvedDocument, banner: str) -> tuple[bytes, dict[str, FieldRef]]:
    """Render ``doc`` as one sheet. Returns the file bytes and the field locators."""
    wb = Workbook()
    ws = wb.active
    ws.title = doc.sheet
    refs: dict[str, FieldRef] = {}

    ws["A1"] = doc.title
    ws["A1"].font = Font(bold=True, size=14)
    ws.merge_cells("A1:E1")
    ws["A2"] = banner
    ws["A2"].font = _BANNER_FONT
    ws.merge_cells("A2:E2")

    row_no = 3
    for row in doc.preamble:
        _write_data_row(ws, row_no, row, doc.sheet, refs)
        row_no += 1

    if doc.header:
        for col, text in zip("BCD", doc.header, strict=True):
            cell = ws[f"{col}{row_no}"]
            cell.value = text
            cell.font = Font(bold=True)
            cell.fill = _HEADER_FILL
            cell.border = _BORDER
        row_no += 1

    for row in doc.rows:
        if row.section is not None:
            cell = ws[f"B{row_no}"]
            cell.value = row.section
            cell.font = Font(bold=True)
            cell.fill = _SECTION_FILL
            ws.merge_cells(f"B{row_no}:D{row_no}")
        else:
            _write_data_row(ws, row_no, row, doc.sheet, refs)
            for col in "BCD":
                ws[f"{col}{row_no}"].border = _BORDER
        row_no += 1

    row_no += 1
    for note in [*doc.notes, banner]:
        ws[f"A{row_no}"] = note
        ws[f"A{row_no}"].font = Font(italic=True)
        ws.merge_cells(f"A{row_no}:E{row_no}")
        row_no += 1

    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 36
    ws.column_dimensions["D"].width = 10
    for r in range(1, row_no):
        ws[f"C{r}"].alignment = Alignment(horizontal="left")

    props = wb.properties
    props.creator = GENERATOR_NAME
    props.lastModifiedBy = GENERATOR_NAME
    props.title = f"{doc.title} ({doc.file_name})"
    props.subject = banner
    props.description = banner
    props.created = FIXED_DATETIME
    props.modified = FIXED_DATETIME
    return _save_deterministic(wb), refs


def _write_data_row(
    ws: Worksheet, row_no: int, row: TableRow, sheet: str, refs: dict[str, FieldRef]
) -> None:
    ws[f"B{row_no}"] = row.label
    if row.value is not None:
        ws[f"C{row_no}"] = to_cell_number(row.value) if row.is_number else row.value
    if row.unit is not None:
        ws[f"D{row_no}"] = row.unit
    if row.field is None:
        return
    if row.field in refs:
        raise ValueError(f"field {row.field} appears twice in {sheet}")
    refs[row.field] = FieldRef(
        kind="excel_cell",
        location=f"{sheet}!C{row_no}",
        quote=row_quote(row.label, row.value, row.unit),
        details={
            "sheet": sheet,
            "cell": f"C{row_no}",
            "label_cell": f"B{row_no}",
            "unit_cell": f"D{row_no}" if row.unit is not None else None,
        },
    )


def _save_deterministic(wb: Workbook) -> bytes:
    """Save without the wall-clock 'modified' stamp and with fixed zip entry timestamps."""
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        ExcelWriter(wb, archive).save()
    out = io.BytesIO()
    with (
        zipfile.ZipFile(raw) as src,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst,
    ):
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = 0o644 << 16
            dst.writestr(fixed, src.read(info.filename))
    return out.getvalue()
