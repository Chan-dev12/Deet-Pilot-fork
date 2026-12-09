from __future__ import annotations

from decimal import Decimal

from app.engines.ingestion import read_document
from tests.unit.ingestion.builders import pdf_bytes, xlsx_bytes


def test_xlsx_rows_cells_and_numbers() -> None:
    data = xlsx_bytes(
        [
            ["Equipment tag", "P-101"],
            ["Rated flow", 528, "USgpm"],
            ["Specific gravity", 0.98],
            [None, None],
            ["  Design pressure  ", 16.0, "bar g"],
        ]
    )
    doc = read_document(data, "xlsx")
    assert doc.file_kind == "xlsx" and doc.sheets == ["PDS"]
    assert [r.text for r in doc.rows] == [
        "Equipment tag | P-101",
        "Rated flow | 528 | USgpm",
        "Specific gravity | 0.98",
        "Design pressure | 16 | bar g",
    ]
    flow_value = doc.rows[1].cells[1]
    assert flow_value.text == "528"
    loc = flow_value.location
    assert (loc.kind, loc.sheet, loc.cell, loc.row_index, loc.col_index) == (
        "excel_cell", "PDS", "B2", 1, 1
    )
    assert loc.label() == "PDS!B2"
    assert doc.rows[3].sheet == "PDS"


def test_xlsx_merged_cells_resolve_to_top_left_without_duplicates() -> None:
    data = xlsx_bytes([["Pumped liquid", "Crude oil", None, "x"]], merges=("B1:C1",))
    doc = read_document(data, "xlsx")
    cells = doc.rows[0].cells
    assert [c.text for c in cells] == ["Pumped liquid", "Crude oil", "x"]
    assert [c.location.cell for c in cells] == ["A1", "B1", "D1"]


def test_pdf_tables_text_lines_and_scanned_page() -> None:
    data = pdf_bytes(
        ["PUMP DATA SHEET", "Seal plan: API Plan 53A"],
        table=[["Rated flow", "115", "m3/h"], ["Casing design", "radially split", ""]],
        blank_pages=1,
        lines_after=["Hydrostatic test: 1.5 x MAWP"],
    )
    doc = read_document(data, "pdf")
    assert doc.file_kind == "pdf" and doc.page_count == 2
    assert [r.text for r in doc.rows] == [
        "PUMP DATA SHEET",
        "Seal plan: API Plan 53A",
        "Rated flow | 115 | m3/h",
        "Casing design | radially split",
        "Hydrostatic test: 1.5 x MAWP",
    ]
    line = doc.rows[1].cells[0].location
    assert (line.kind, line.page, line.line_index) == ("pdf_text_line", 1, 1)
    assert line.bbox is not None and all(v == v.quantize(Decimal("0.01")) for v in line.bbox)
    cell = doc.rows[2].cells[1].location
    assert (cell.kind, cell.table_index, cell.row_index, cell.col_index) == (
        "pdf_table_cell", 0, 0, 1
    )
    assert cell.label() == "p.1 table 1 r1 c2"
    # empty table cells are skipped
    assert len(doc.rows[3].cells) == 2
    # the table text is not repeated as text lines
    assert sum("Rated flow" in r.text for r in doc.rows) == 1
    assert doc.scanned_pages == [2]
    assert doc.warnings == [
        "Page 2 has no text layer (scanned). OCR is not available in the MVP."
    ]
