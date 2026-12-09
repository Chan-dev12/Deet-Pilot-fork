"""Compliance matrix and register xlsx writers."""

from __future__ import annotations

import io

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.exports import compliance_xlsx, registers_xlsx
from app.exports.types import DRAFT_WATERMARK, ComplianceExportInput, RegisterExportInput

DECK_CLARIFICATIONS = [
    "Please confirm 120 m³/h at rated head or submit a revised performance curve.",
    "Please confirm Plan 53B can be supplied, or justify Plan 53A.",
    "Please state the casing material and grade offered.",
    "Please state the hydrotest pressure in bar g.",
    "No clarification needed.",
]


def _rows(ws: Worksheet) -> list[list[object]]:
    return [[c.value for c in row] for row in ws.iter_rows()]


def _values(ws: Worksheet) -> list[str]:
    return [str(v) for row in _rows(ws) for v in row if v is not None]


def test_compliance_xlsx_matrix(compliance_input: ComplianceExportInput) -> None:
    data = compliance_xlsx(compliance_input)
    assert data
    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames == ["Compliance matrix", "Not checked"]
    ws = workbook["Compliance matrix"]
    values = _values(ws)
    assert "Vendor A" in values
    assert "VA-2026-017 rev 0" in values
    assert "Revision 1 (Engineer Approved)" in values
    assert "Pattern check (no AI)" in values
    assert DRAFT_WATERMARK not in values

    rows = _rows(ws)
    header_index = next(i for i, r in enumerate(rows) if r[0] == "Item")
    assert rows[header_index] == [
        "Item", "Required", "Offered", "Result", "Explanation", "Rule", "Evidence",
        "Clarification", "Review",
    ]
    assert ws.freeze_panes == f"A{header_index + 2}"
    body = rows[header_index + 1:header_index + 6]
    assert [r[3] for r in body] == ["Deviating", "Deviating", "Missing", "Unclear", "Compliant"]
    assert [r[7] for r in body] == DECK_CLARIFICATIONS
    assert body[0][4] == "Vendor flow is 4.17% below the required rated flow"
    assert body[0][5] == "Rule: offered ≥ required (4.2% short)"


def test_compliance_result_cells_have_text_and_distinct_fills(
    compliance_input: ComplianceExportInput,
) -> None:
    ws = load_workbook(io.BytesIO(compliance_xlsx(compliance_input)))["Compliance matrix"]
    fills: dict[str, str] = {}
    for row in ws.iter_rows(min_col=4, max_col=4):
        cell = row[0]
        if cell.value in {"Compliant", "Deviating", "Unclear", "Missing"}:
            fills[str(cell.value)] = str(cell.fill.fgColor.rgb)
    assert set(fills) == {"Compliant", "Deviating", "Unclear", "Missing"}
    assert len(set(fills.values())) == 4


def test_compliance_not_checked_sheet(compliance_input: ComplianceExportInput) -> None:
    ws = load_workbook(io.BytesIO(compliance_xlsx(compliance_input)))["Not checked"]
    rows = _rows(ws)
    assert ["Design temperature", "Not checked: no approved check configured"] in rows
    assert ["Bearing type", "Not checked: no approved check configured"] in rows


def test_registers_xlsx(registers_input: RegisterExportInput) -> None:
    data = registers_xlsx(registers_input)
    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames == ["Clarifications", "Deviation register"]
    clarifications = _values(workbook["Clarifications"])
    for question in DECK_CLARIFICATIONS[:4]:
        assert question in clarifications
    assert "Revision 1 (Engineer Approved)" in clarifications
    deviations = workbook["Deviation register"]
    rows = _rows(deviations)
    header_index = next(i for i, r in enumerate(rows) if r[0] == "No.")
    assert deviations.freeze_panes == f"A{header_index + 2}"
    assert rows[header_index + 1][:3] == ["DEV-001", "Vendor A", "Rated flow"]
    assert rows[header_index + 1][6] == "Major (proposed, DA-009)"


def test_registers_xlsx_empty_lists_say_so(registers_input: RegisterExportInput) -> None:
    empty = registers_input.model_copy(update={"clarifications": [], "deviations": []})
    workbook = load_workbook(io.BytesIO(registers_xlsx(empty)))
    assert "No clarification questions recorded." in _values(workbook["Clarifications"])
    assert "No deviations recorded." in _values(workbook["Deviation register"])
