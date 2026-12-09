"""Compliance matrix (xlsx) and the clarification / deviation registers (xlsx)."""

from __future__ import annotations

from app.exports._common import COLOUR_NOTE, NOT_CHECKED_TEXT, header_pairs
from app.exports._xlsx import SheetBuilder, add_sheet, new_workbook, to_bytes
from app.exports.types import ComplianceExportInput, RegisterExportInput

COMPLIANCE_COLUMNS = (
    "Item",
    "Required",
    "Offered",
    "Result",
    "Explanation",
    "Rule",
    "Evidence",
    "Clarification",
    "Review",
)
_COMPLIANCE_WIDTHS = (20, 18, 18, 13, 36, 26, 40, 40, 24)
CLARIFICATION_COLUMNS = ("Vendor", "Item", "Result", "Question", "Status")
_CLARIFICATION_WIDTHS = (18, 22, 13, 80, 16)
DEVIATION_COLUMNS = (
    "No.",
    "Vendor",
    "Item",
    "Required",
    "Offered",
    "Description",
    "Severity",
    "Status",
)
_DEVIATION_WIDTHS = (11, 16, 20, 20, 20, 50, 24, 14)


def _compliance_pairs(data: ComplianceExportInput) -> list[tuple[str, str]]:
    return header_pairs(data.header) + [
        ("Vendor", data.vendor_name),
        ("Offer reference", data.offer_reference),
        ("MDS revision", data.mds_revision_label),
        ("Analysis mode", data.analysis_mode),
    ]


def compliance_xlsx(data: ComplianceExportInput) -> bytes:
    workbook = new_workbook()
    title = f"Compliance matrix – {data.header.equipment_tag} – {data.vendor_name}"
    workbook.properties.title = title

    matrix = SheetBuilder(add_sheet(workbook, "Compliance matrix"), _COMPLIANCE_WIDTHS)
    matrix.title(title)
    matrix.notice(
        f"Vendor: {data.vendor_name} · Offer: {data.offer_reference} · "
        f"MDS: {data.mds_revision_label} · Analysis mode: {data.analysis_mode}"
    )
    matrix.key_values(_compliance_pairs(data))
    matrix.text_block(COLOUR_NOTE)
    matrix.blank()
    rows = [
        [
            row.item,
            row.required,
            row.offered,
            row.classification,
            row.explanation,
            row.rule,
            row.evidence,
            row.clarification,
            row.review,
        ]
        for row in data.rows
    ]
    matrix.table(
        COMPLIANCE_COLUMNS, rows, empty_text="No requirement items checked.", fill_columns=(3,)
    )

    not_checked = SheetBuilder(add_sheet(workbook, "Not checked"), (40, 60))
    not_checked.title(f"Fields not checked – {data.header.equipment_tag} – {data.vendor_name}")
    not_checked.key_values(_compliance_pairs(data))
    not_checked.blank()
    not_checked.table(
        ("Field", "Status"),
        [[name, NOT_CHECKED_TEXT] for name in data.not_checked],
        empty_text="No unchecked fields listed.",
    )
    return to_bytes(workbook)


def registers_xlsx(data: RegisterExportInput) -> bytes:
    workbook = new_workbook()
    tag = data.header.equipment_tag
    workbook.properties.title = f"Clarifications and deviation register – {tag}"
    pairs = header_pairs(data.header) + [("MDS revision", data.mds_revision_label)]

    clarifications = SheetBuilder(add_sheet(workbook, "Clarifications"), _CLARIFICATION_WIDTHS)
    clarifications.title(f"Clarification questions – {tag}")
    clarifications.key_values(pairs)
    clarifications.blank()
    clarifications.table(
        CLARIFICATION_COLUMNS,
        [[c.vendor, c.item, c.classification, c.question, c.status] for c in data.clarifications],
        empty_text="No clarification questions recorded.",
        fill_columns=(2,),
    )

    deviations = SheetBuilder(add_sheet(workbook, "Deviation register"), _DEVIATION_WIDTHS)
    deviations.title(f"Deviation register – {tag}")
    deviations.key_values(pairs)
    deviations.blank()
    deviations.table(
        DEVIATION_COLUMNS,
        [
            [d.number, d.vendor, d.item, d.required, d.offered, d.description, d.severity, d.status]
            for d in data.deviations
        ],
        empty_text="No deviations recorded.",
    )
    return to_bytes(workbook)
