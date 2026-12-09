"""Shared, format-independent pieces of the export writers (labels, header lines, colours)."""

from __future__ import annotations

from app.exports.types import ExportHeader, MdsExportInput

# Classification label (lower case) -> fill colour (hex RGB). Colour is a visual aid only: the
# label text is always printed next to / inside the coloured cell.
CLASS_COLOURS: dict[str, str] = {
    "compliant": "C6EFCE",
    "deviating": "FFC7CE",
    "unclear": "FFEB9C",
    "missing": "D9D9D9",
}

NOT_CHECKED_TEXT = "Not checked: no approved check configured"
PROVISIONAL_BANNER = "PROVISIONAL – scores not confirmed; vendors are not ranked"
NOT_RANKED = "Not ranked (provisional)"
COLOUR_NOTE = "Result colours are a visual aid only; the result text is authoritative."

TBE_SECTIONS: tuple[str, ...] = (
    "1. Vendor comparison",
    "2. Compliance summary",
    "3. Major deviations",
    "4. Missing information",
    "5. Clarifications",
    "6. Configurable scores",
    "7. Technical evaluation summary",
    "8. Engineer comments",
    "9. Final approval status",
)

SCORE_ROWS: tuple[tuple[str, str], ...] = (
    ("Technical compliance", "technical_compliance"),
    ("Deviation score", "deviation_score"),
    ("Completeness", "completeness"),
    ("Total", "total"),
)


def or_dash(value: str | None) -> str:
    return value if value else "—"


def header_pairs(header: ExportHeader) -> list[tuple[str, str]]:
    return [
        ("Project", f"{header.project_code} – {header.project_name}"),
        ("Equipment tag", header.equipment_tag),
        ("Service", header.service or "Not stated"),
        ("Generated", f"{header.generated_at} by {header.generated_by}"),
    ]


def mds_pairs(data: MdsExportInput) -> list[tuple[str, str]]:
    """Header block of every MDS export: project, revision, approval and template labels."""
    pairs = header_pairs(data.header)
    pairs.insert(3, ("Revision", f"{data.revision_label} (state: {data.state})"))
    if data.approved_by or data.approved_at:
        pairs.append(
            ("Approved", f"{or_dash(data.approved_by)} at {or_dash(data.approved_at)}")
        )
    if data.content_sha256:
        pairs.append(("Content sha256", data.content_sha256))
    pairs.append(("Field schema", data.schema_label))
    release = (
        "Draft – not for vendor release"
        if data.watermark
        else "Issued for enquiry (no draft watermark)"
    )
    pairs.append(("Release status", release))
    return pairs


def mds_title(data: MdsExportInput) -> str:
    return f"Mechanical Data Sheet – {data.header.equipment_tag} – {data.revision_label}"


def mds_groups(data: MdsExportInput) -> list[tuple[str, list[list[str]]]]:
    """Fields grouped by group name, keeping the first-seen group order of the input."""
    groups: dict[str, list[list[str]]] = {}
    for item in data.fields:
        groups.setdefault(item.group_name, []).append(
            [
                item.display_name,
                item.display_value or "—",
                item.status,
                item.original,
                item.source,
                item.method,
                item.confidence,
                item.notes,
            ]
        )
    return list(groups.items())


MDS_COLUMNS = ("Field", "Value", "Status", "Original", "Source", "Method", "Confidence", "Notes")
VALIDATION_COLUMNS = ("Rule", "Severity", "Outcome", "Message")


def validation_rows(data: MdsExportInput) -> list[list[str]]:
    return [
        [r.get("rule_id", ""), r.get("severity", ""), r.get("outcome", ""), r.get("message", "")]
        for r in data.validation
    ]


def assumption_rows(data: MdsExportInput) -> list[list[str]]:
    return [[a.get("code", ""), a.get("text", "")] for a in data.demo_assumptions]
