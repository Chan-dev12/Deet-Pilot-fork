"""MDS xlsx / pdf writers."""

from __future__ import annotations

import io

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.exports import mds_pdf, mds_xlsx
from app.exports._fonts import get_fonts
from app.exports.types import DEMO_TEMPLATE_LABEL, DRAFT_WATERMARK, MdsExportInput


def _values(ws: Worksheet) -> list[str]:
    return [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]


def test_mds_xlsx_draft_has_sheets_header_and_banner_on_every_sheet(
    mds_draft: MdsExportInput,
) -> None:
    data = mds_xlsx(mds_draft)
    assert data
    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames == ["MDS", "Validation", "Demo assumptions"]
    for ws in workbook.worksheets:
        assert ws["A1"].value == DRAFT_WATERMARK
        assert ws["A1"].fill.fgColor.rgb.endswith("C00000")
        values = _values(ws)
        assert DEMO_TEMPLATE_LABEL in values
        assert mds_draft.schema_label in values
        assert "TG-DEMO – Techgium demonstration project" in values
        assert "P-101" in values
        assert "Cooling water transfer" in values
        assert "2026-12-09T10:00:00Z by eng1" in values
        assert "Draft 1 (state: draft)" in values


def test_mds_xlsx_field_table_is_grouped_and_frozen(mds_draft: MdsExportInput) -> None:
    ws = load_workbook(io.BytesIO(mds_xlsx(mds_draft)))["MDS"]
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    header_index = next(i for i, r in enumerate(rows) if r[0] == "Field")
    assert rows[header_index] == [
        "Field", "Value", "Status", "Original", "Source", "Method", "Confidence", "Notes"
    ]
    assert ws.freeze_panes == f"A{header_index + 2}"
    assert rows[header_index + 1][0] == "General information"
    assert ws.cell(row=header_index + 2, column=1).font.bold
    flow = next(r for r in rows if r[0] == "Rated flow")
    assert flow[1:4] == ["120 m³/h", "Populated", "528 USgpm"]
    assert "DA-001" in flow[7]
    missing = next(r for r in rows if r[0] == "Motor enclosure")
    assert missing[1:3] == ["—", "Missing"]


def test_mds_xlsx_validation_and_assumptions(mds_draft: MdsExportInput) -> None:
    workbook = load_workbook(io.BytesIO(mds_xlsx(mds_draft)))
    validation = _values(workbook["Validation"])
    assert "VAL-DP-001" in validation
    assert "Design pressure ≥ rated discharge pressure" in validation
    assert "DA-001" in _values(workbook["Demo assumptions"])


def test_mds_xlsx_issued_has_no_banner_and_shows_approval(mds_issued: MdsExportInput) -> None:
    workbook = load_workbook(io.BytesIO(mds_xlsx(mds_issued)))
    for ws in workbook.worksheets:
        values = _values(ws)
        assert DRAFT_WATERMARK not in values
        assert "Revision 1 (Engineer Approved) (state: approved)" in values
        assert "appr1 at 2026-12-09T09:30:00Z" in values
        assert mds_issued.content_sha256 in values
        assert DEMO_TEMPLATE_LABEL in values


def test_mds_xlsx_text_is_never_a_formula(mds_draft: MdsExportInput) -> None:
    field = mds_draft.fields[0].model_copy(update={"display_value": "=HYPERLINK(\"x\")"})
    data = mds_draft.model_copy(update={"fields": [field]})
    ws = load_workbook(io.BytesIO(mds_xlsx(data)))["MDS"]
    cell = next(c for row in ws.iter_rows() for c in row if c.value == '=HYPERLINK("x")')
    assert cell.data_type == "s"


def test_mds_pdf_draft_has_watermark_on_every_page(
    mds_draft: MdsExportInput, pdf_pages, pdf_rotated
) -> None:
    many = [mds_draft.fields[1]] * 80  # force several pages
    data = mds_pdf(mds_draft.model_copy(update={"fields": mds_draft.fields + many}))
    assert data.startswith(b"%PDF")
    pages = pdf_pages(data)
    assert len(pages) > 1
    watermark_glyphs = DRAFT_WATERMARK.replace(" ", "")
    for number, (text, rotated) in enumerate(zip(pages, pdf_rotated(data), strict=True), 1):
        assert DRAFT_WATERMARK in text  # header line
        assert rotated.replace(" ", "") == watermark_glyphs  # diagonal watermark
        assert f"Page {number} of {len(pages)}" in text
    first = pages[0]
    assert DEMO_TEMPLATE_LABEL in first
    assert "Rated flow" in first
    assert "Validation" in "".join(pages)
    assert "Demo assumptions" in "".join(pages)


def test_mds_pdf_issued_has_no_watermark(mds_issued: MdsExportInput, pdf_pages, pdf_rotated):
    data = mds_pdf(mds_issued)
    pages = pdf_pages(data)
    text = "\n".join(pages)
    assert DRAFT_WATERMARK not in text
    assert all(not rotated for rotated in pdf_rotated(data))
    assert "Revision 1 (Engineer Approved)" in text
    assert "appr1" in text
    for number, page in enumerate(pages, 1):
        assert f"Page {number} of {len(pages)}" in page
    if get_fonts().is_ttf:
        assert "120 m³/h" in text
        assert DEMO_TEMPLATE_LABEL in text


def test_mds_pdf_is_deterministic(mds_issued: MdsExportInput) -> None:
    assert mds_pdf(mds_issued) == mds_pdf(mds_issued)
