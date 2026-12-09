"""Technical Bid Evaluation report (xlsx + pdf) with the nine fixed sections (D16).

Scores, ranks and labels are printed exactly as given. While the evaluation is provisional the
ranks are never shown (P13), whatever the input carries.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.exports._common import (
    COLOUR_NOTE,
    NOT_RANKED,
    PROVISIONAL_BANNER,
    SCORE_ROWS,
    TBE_SECTIONS,
    header_pairs,
)
from app.exports._pdf import AMBER, NOTICE_BG, RED, PdfBuilder
from app.exports._xlsx import AMBER_FILL, RED_FILL, SheetBuilder, add_sheet, new_workbook, to_bytes
from app.exports.compliance import CLARIFICATION_COLUMNS, DEVIATION_COLUMNS
from app.exports.types import TbeExportInput


@dataclass(frozen=True)
class _Table:
    headers: list[str]
    rows: list[list[str]]
    empty_text: str
    fill_columns: tuple[int, ...] = ()


def _title(data: TbeExportInput) -> str:
    return f"Technical Bid Evaluation – {data.header.equipment_tag}"


def _pairs(data: TbeExportInput) -> list[tuple[str, str]]:
    status = "Provisional (scores not confirmed)" if data.provisional else "Confirmed"
    return header_pairs(data.header) + [
        ("MDS revision", data.mds_revision_label),
        ("TBE state", data.state),
        ("Scores", status),
    ]


def _vendor_comparison(data: TbeExportInput) -> _Table:
    headers = ["Score"] + [v.vendor for v in data.vendors]
    rows: list[list[str]] = []
    for label, attribute in SCORE_ROWS:
        shown = f"{label} (provisional)" if data.provisional and attribute == "total" else label
        rows.append([shown] + [getattr(v, attribute) or "—" for v in data.vendors])
    ranks = [NOT_RANKED if data.provisional else (v.rank or "—") for v in data.vendors]
    rows.append(["Rank"] + ranks)
    return _Table(headers, rows, "No vendors evaluated.")


def _compliance_summary(data: TbeExportInput) -> _Table:
    headers = ["Requirement item"] + [v.vendor for v in data.vendors]
    rows = [[title] + [v.items.get(title, "—") for v in data.vendors] for title in data.item_titles]
    return _Table(
        headers, rows, "No requirement items.", tuple(range(1, len(data.vendors) + 1))
    )


def _major_deviations(data: TbeExportInput) -> _Table:
    rows = [
        [d.number, d.vendor, d.item, d.required, d.offered, d.description, d.severity, d.status]
        for d in data.major_deviations
    ]
    return _Table(list(DEVIATION_COLUMNS), rows, "No major deviations recorded.")


def _clarifications(data: TbeExportInput) -> _Table:
    rows = [
        [c.vendor, c.item, c.classification, c.question, c.status] for c in data.clarifications
    ]
    return _Table(list(CLARIFICATION_COLUMNS), rows, "No clarification questions recorded.", (2,))


def _config_tables(data: TbeExportInput) -> list[tuple[str, _Table]]:
    return [
        (
            "Score weights",
            _Table(
                ["Component", "Weight (%)"],
                [[k, v] for k, v in data.weights.items()],
                "No weights configured.",
            ),
        ),
        (
            "Severity weights",
            _Table(
                ["Severity", "Weight"],
                [[k, v] for k, v in data.severity_weights.items()],
                "No severity weights configured.",
            ),
        ),
        (
            "Completeness credit",
            _Table(
                ["Result", "Credit"],
                [[k, v] for k, v in data.completeness_credit.items()],
                "No completeness credits configured.",
                (0,),
            ),
        ),
    ]


def _missing_lines(data: TbeExportInput) -> list[str]:
    return list(data.missing_information) or ["No missing information recorded."]


def _approval_text(data: TbeExportInput) -> str:
    status = data.approval_status or "Not approved"
    return f"{status}\nTBE state: {data.state}"


# ---------------------------------------------------------------------------------------------
# xlsx
# ---------------------------------------------------------------------------------------------


def _xlsx_table(sheet: SheetBuilder, table: _Table) -> None:
    sheet.table(
        table.headers,
        table.rows,
        empty_text=table.empty_text,
        freeze=False,
        fill_columns=table.fill_columns,
    )


def tbe_xlsx(data: TbeExportInput) -> bytes:
    workbook = new_workbook()
    workbook.properties.title = _title(data)
    widths = [28.0] + [22.0] * max(7, len(data.vendors))
    sheet = SheetBuilder(add_sheet(workbook, "TBE report"), widths)
    sheet.title(_title(data))
    sheet.notice(data.technical_only_notice)
    if data.provisional:
        sheet.banner(PROVISIONAL_BANNER, fill=RED_FILL)
    sheet.ws.freeze_panes = f"A{sheet.row}"
    if data.provisional:
        for reason in data.provisional_reasons:
            sheet.notice(f"• {reason}", fill=AMBER_FILL)
    sheet.key_values(_pairs(data))
    sheet.text_block(COLOUR_NOTE)
    sheet.blank()

    sections = iter(TBE_SECTIONS)
    sheet.section(next(sections))
    _xlsx_table(sheet, _vendor_comparison(data))
    sheet.section(next(sections))
    _xlsx_table(sheet, _compliance_summary(data))
    sheet.section(next(sections))
    _xlsx_table(sheet, _major_deviations(data))
    sheet.section(next(sections))
    for line in _missing_lines(data):
        sheet.text_block(f"• {line}")
    sheet.section(next(sections))
    _xlsx_table(sheet, _clarifications(data))
    sheet.section(next(sections))
    sheet.notice(data.assumption_note, fill=AMBER_FILL)
    for line in data.formula_text:
        sheet.text_block(line)
    for name, table in _config_tables(data):
        sheet.label(name)
        _xlsx_table(sheet, table)
    sheet.section(next(sections))
    sheet.text_block(data.technical_summary or "No technical evaluation summary recorded.")
    sheet.section(next(sections))
    sheet.text_block(data.engineer_comments or "No engineer comments recorded.")
    sheet.section(next(sections))
    sheet.text_block(_approval_text(data))
    return to_bytes(workbook)


# ---------------------------------------------------------------------------------------------
# pdf
# ---------------------------------------------------------------------------------------------


def _pdf_table(pdf: PdfBuilder, table: _Table, fractions: list[float]) -> None:
    pdf.table(
        table.headers,
        table.rows,
        fractions,
        empty_text=table.empty_text,
        fill_columns=table.fill_columns,
    )


def _vendor_fractions(vendor_count: int) -> list[float]:
    if vendor_count == 0:
        return [1.0]
    return [0.28] + [0.72 / vendor_count] * vendor_count


def tbe_pdf(data: TbeExportInput) -> bytes:
    header = data.header
    header_line = (
        f"{header.project_code} · {header.equipment_tag} · TBE · MDS {data.mds_revision_label}"
        f" · state: {data.state}" + (" · PROVISIONAL" if data.provisional else "")
    )
    pdf = PdfBuilder(
        title=_title(data), header_line=header_line, footer_note=data.technical_only_notice
    )
    pdf.title(_title(data))
    pdf.boxed([data.technical_only_notice], background=NOTICE_BG)
    if data.provisional:
        reasons = [f"• {reason}" for reason in data.provisional_reasons]
        pdf.boxed([PROVISIONAL_BANNER, *reasons], background=RED, banner=True)
    pdf.key_values(_pairs(data))
    pdf.paragraph(COLOUR_NOTE)

    vendor_fractions = _vendor_fractions(len(data.vendors))
    sections = iter(TBE_SECTIONS)
    pdf.heading(next(sections))
    _pdf_table(pdf, _vendor_comparison(data), vendor_fractions)
    pdf.heading(next(sections))
    _pdf_table(pdf, _compliance_summary(data), vendor_fractions)
    pdf.heading(next(sections))
    _pdf_table(
        pdf, _major_deviations(data), [0.07, 0.1, 0.12, 0.12, 0.12, 0.25, 0.13, 0.09]
    )
    pdf.heading(next(sections))
    for line in _missing_lines(data):
        pdf.paragraph(f"• {line}")
    pdf.heading(next(sections))
    _pdf_table(pdf, _clarifications(data), [0.12, 0.15, 0.1, 0.5, 0.13])
    pdf.heading(next(sections))
    pdf.boxed([data.assumption_note], background=AMBER)
    for line in data.formula_text:
        pdf.paragraph(line)
    pdf.spacer()
    for name, table in _config_tables(data):
        pdf.subheading(name)
        _pdf_table(pdf, table, [0.3, 0.15])
    pdf.heading(next(sections))
    pdf.paragraph(data.technical_summary or "No technical evaluation summary recorded.")
    pdf.heading(next(sections))
    pdf.paragraph(data.engineer_comments or "No engineer comments recorded.")
    pdf.heading(next(sections))
    pdf.paragraph(_approval_text(data))
    return pdf.build()
