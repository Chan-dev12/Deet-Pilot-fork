"""TBE xlsx / pdf writers: nine sections in order, technical-only notice, provisional handling."""

from __future__ import annotations

import io

from openpyxl import load_workbook

from app.exports import tbe_pdf, tbe_xlsx
from app.exports._fonts import get_fonts
from app.exports.types import TECHNICAL_ONLY, TbeExportInput

SECTIONS = [
    "1. Vendor comparison",
    "2. Compliance summary",
    "3. Major deviations",
    "4. Missing information",
    "5. Clarifications",
    "6. Configurable scores",
    "7. Technical evaluation summary",
    "8. Engineer comments",
    "9. Final approval status",
]
BANNER = "PROVISIONAL – scores not confirmed; vendors are not ranked"


def _xlsx_values(data: bytes) -> list[str]:
    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames == ["TBE report"]
    ws = workbook.worksheets[0]
    return [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]


def _rank_row(data: bytes) -> list[object]:
    ws = load_workbook(io.BytesIO(data)).worksheets[0]
    rows = [[c.value for c in row if c.value is not None] for row in ws.iter_rows()]
    return next(r for r in rows if r and r[0] == "Rank")


def _assert_in_order(text: str, needles: list[str]) -> None:
    position = -1
    for needle in needles:
        found = text.find(needle, position + 1)
        assert found > position, f"{needle!r} missing or out of order"
        position = found


def test_tbe_xlsx_sections_notice_and_provisional(tbe_provisional: TbeExportInput) -> None:
    data = tbe_xlsx(tbe_provisional)
    assert data
    values = _xlsx_values(data)
    assert [v for v in values if v in SECTIONS] == SECTIONS
    assert values.index(TECHNICAL_ONLY) < values.index(SECTIONS[0])
    assert BANNER in values
    assert "• 3 compliance results not confirmed" in values
    assert "• 2 severities not confirmed" in values
    assert _rank_row(data) == ["Rank", "Not ranked (provisional)", "Not ranked (provisional)"]
    assert "46.80" in values and "88.20" in values
    section_six = values[values.index(SECTIONS[5]):values.index(SECTIONS[6])]
    assert "Weights and formulas are demonstration assumptions (DA-010)" in section_six
    assert "TC = 100 · Σ w·[Compliant] / W" in section_six
    for label in ("Score weights", "Severity weights", "Completeness credit", "Unclear", "0.5"):
        assert label in section_six
    assert "No engineer comments recorded." in values


def test_tbe_xlsx_confirmed_shows_ranks(tbe_confirmed: TbeExportInput) -> None:
    values = _xlsx_values(tbe_xlsx(tbe_confirmed))
    assert BANNER not in values
    assert "Not ranked (provisional)" not in values
    assert _rank_row(tbe_xlsx(tbe_confirmed)) == ["Rank", "4", "1"]
    assert "Approved by appr1 at 2026-12-09\nTBE state: Approved" in values


def test_tbe_xlsx_classification_cells_keep_text_and_fill(tbe_confirmed: TbeExportInput) -> None:
    ws = load_workbook(io.BytesIO(tbe_xlsx(tbe_confirmed))).worksheets[0]
    cells = [c for row in ws.iter_rows() for c in row if c.value == "Deviating"]
    assert cells
    assert all(c.fill.fgColor.rgb.endswith("FFC7CE") for c in cells)


def test_tbe_pdf_sections_in_order_with_notice_and_banner(
    tbe_provisional: TbeExportInput, pdf_pages
) -> None:
    data = tbe_pdf(tbe_provisional)
    assert data.startswith(b"%PDF")
    pages = pdf_pages(data)
    text = "\n".join(pages)
    _assert_in_order(text, SECTIONS)
    first = pages[0]
    assert first.index("Technical evaluation only") < first.index(SECTIONS[0])
    assert BANNER in first
    assert "3 compliance results not confirmed" in first
    assert "Not ranked (provisional)" in text
    assert "Weights and formulas are demonstration assumptions (DA-010)" in text
    for number in range(1, len(pages) + 1):
        assert f"Page {number} of {len(pages)}" in pages[number - 1]
    if get_fonts().is_ttf:
        assert TECHNICAL_ONLY in first
        assert "120 m³/h" in text
        assert "Σ w·[Compliant]" in text


def test_tbe_pdf_confirmed_has_no_provisional_banner(
    tbe_confirmed: TbeExportInput, pdf_pages
) -> None:
    text = "\n".join(pdf_pages(tbe_pdf(tbe_confirmed)))
    assert "PROVISIONAL" not in text
    assert "Not ranked" not in text
    _assert_in_order(text, SECTIONS)
    assert "Approved by appr1" in text
