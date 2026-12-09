"""Mechanical Data Sheet exports (xlsx + pdf). Display strings are printed as given."""

from __future__ import annotations

from app.exports._common import (
    MDS_COLUMNS,
    VALIDATION_COLUMNS,
    assumption_rows,
    mds_groups,
    mds_pairs,
    mds_title,
    validation_rows,
)
from app.exports._pdf import AMBER, PdfBuilder
from app.exports._xlsx import AMBER_FILL, SheetBuilder, add_sheet, new_workbook, to_bytes
from app.exports.types import DRAFT_WATERMARK, MdsExportInput

_MDS_WIDTHS = (30, 22, 14, 22, 34, 16, 11, 40)
_MDS_FRACTIONS = (0.15, 0.11, 0.07, 0.11, 0.18, 0.09, 0.08, 0.21)
_VALIDATION_WIDTHS = (18, 12, 16, 90)
_VALIDATION_FRACTIONS = (0.14, 0.09, 0.12, 0.65)
_ASSUMPTION_WIDTHS = (14, 110)
_ASSUMPTION_FRACTIONS = (0.12, 0.88)

NO_VALIDATION = "No validation results recorded for this revision."
NO_ASSUMPTIONS = "No demo assumptions recorded for this revision."


def _start_sheet(builder: SheetBuilder, data: MdsExportInput, subtitle: str) -> None:
    if data.watermark:
        builder.banner(DRAFT_WATERMARK)
    builder.title(f"{mds_title(data)} – {subtitle}")
    builder.notice(data.template_label, fill=AMBER_FILL)
    builder.key_values(mds_pairs(data))
    builder.blank()


def mds_xlsx(data: MdsExportInput) -> bytes:
    workbook = new_workbook()
    workbook.properties.title = mds_title(data)

    sheet = SheetBuilder(add_sheet(workbook, "MDS"), _MDS_WIDTHS)
    _start_sheet(sheet, data, "Data sheet")
    sheet.table_header(MDS_COLUMNS)
    groups = mds_groups(data)
    if not groups:
        sheet.data_row(["No fields in this revision."] + [""] * (len(MDS_COLUMNS) - 1))
    for group_name, rows in groups:
        sheet.group_row(group_name)
        for values in rows:
            sheet.data_row(values, bold_first=True)

    validation = SheetBuilder(add_sheet(workbook, "Validation"), _VALIDATION_WIDTHS)
    _start_sheet(validation, data, "Validation")
    validation.table(VALIDATION_COLUMNS, validation_rows(data), empty_text=NO_VALIDATION)

    assumptions = SheetBuilder(add_sheet(workbook, "Demo assumptions"), _ASSUMPTION_WIDTHS)
    _start_sheet(assumptions, data, "Demo assumptions")
    assumptions.table(("Code", "Assumption"), assumption_rows(data), empty_text=NO_ASSUMPTIONS)
    return to_bytes(workbook)


def mds_pdf(data: MdsExportInput) -> bytes:
    header = data.header
    pdf = PdfBuilder(
        title=mds_title(data),
        header_line=(
            f"{header.project_code} · {header.equipment_tag} · MDS {data.revision_label}"
            f" · state: {data.state}"
        ),
        footer_note=f"{data.template_label} · {data.schema_label}",
        watermark=DRAFT_WATERMARK if data.watermark else None,
    )
    pdf.title(mds_title(data))
    pdf.boxed([data.template_label], background=AMBER)
    pdf.key_values(mds_pairs(data))

    pdf.heading("Data sheet")
    pdf.table(
        MDS_COLUMNS,
        [],
        _MDS_FRACTIONS,
        empty_text="No fields in this revision.",
        groups=mds_groups(data),
    )
    pdf.heading("Validation")
    pdf.table(
        VALIDATION_COLUMNS, validation_rows(data), _VALIDATION_FRACTIONS, empty_text=NO_VALIDATION
    )
    pdf.heading("Demo assumptions")
    pdf.table(
        ("Code", "Assumption"),
        assumption_rows(data),
        _ASSUMPTION_FRACTIONS,
        empty_text=NO_ASSUMPTIONS,
    )
    return pdf.build()
