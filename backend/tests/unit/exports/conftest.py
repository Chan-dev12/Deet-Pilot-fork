"""Realistic P-101 export inputs (worked example, decision log §5) and PDF/xlsx reading helpers."""

from __future__ import annotations

import io
from collections.abc import Callable

import pdfplumber
import pytest

from app.exports.types import (
    ClarificationExportRow,
    ComplianceExportInput,
    ComplianceExportRow,
    DeviationExportRow,
    ExportHeader,
    MdsExportField,
    MdsExportInput,
    RegisterExportInput,
    TbeExportInput,
    TbeVendorColumn,
)

HEADER = ExportHeader(
    project_code="TG-DEMO",
    project_name="Techgium demonstration project",
    equipment_tag="P-101",
    service="Cooling water transfer",
    generated_at="2026-12-09T10:00:00Z",
    generated_by="eng1",
)

ITEMS = ["Rated flow", "Seal", "Casing", "Hydrotest", "Motor"]

VENDOR_A_ROWS = [
    ComplianceExportRow(
        item="Rated flow",
        required="120 m³/h",
        offered="115 m³/h",
        classification="Deviating",
        explanation="Vendor flow is 4.17% below the required rated flow",
        rule="Rule: offered ≥ required (4.2% short)",
        evidence="VendorA_Offer.pdf · p.1 line 5: “Rated capacity: 115 m³/h”",
        clarification=(
            "Please confirm 120 m³/h at rated head or submit a revised performance curve."
        ),
        review="Unreviewed",
    ),
    ComplianceExportRow(
        item="Seal",
        required="Plan 53B",
        offered="Plan 53A",
        classification="Deviating",
        explanation="Offered seal plan differs from the required plan",
        rule="Rule: seal plan must match",
        evidence="VendorA_Offer.pdf · p.1 line 7: “Seal plan: Plan 53A”",
        clarification="Please confirm Plan 53B can be supplied, or justify Plan 53A.",
        review="Confirmed by eng1",
    ),
    ComplianceExportRow(
        item="Casing",
        required="ASTM A216 Gr. WCB",
        offered="",
        classification="Missing",
        explanation="No casing material stated in the offer",
        rule="Rule: material must match",
        evidence="No evidence found",
        clarification="Please state the casing material and grade offered.",
        review="Unreviewed",
    ),
    ComplianceExportRow(
        item="Hydrotest",
        required="1.5 × MAWP",
        offered="As per standard",
        classification="Unclear",
        explanation="Hydrotest pressure not stated as a value",
        rule="Rule: test factor ≥ 1.5 (DA-003)",
        evidence="VendorA_Offer.pdf · p.2 line 3: “Hydrotest: as per standard”",
        clarification="Please state the hydrotest pressure in bar g.",
        review="Unreviewed",
    ),
    ComplianceExportRow(
        item="Motor",
        required="30 kW, IP55",
        offered="30 kW, IP55",
        classification="Compliant",
        explanation="Motor rating and enclosure match",
        rule="Rule: kW equal, IP code exact (DA-004)",
        evidence="VendorA_Offer.pdf · p.2 line 9: “Motor: 30 kW, IP55”",
        clarification="No clarification needed.",
        review="Unreviewed",
    ),
]

DEVIATIONS = [
    DeviationExportRow(
        number="DEV-001",
        vendor="Vendor A",
        item="Rated flow",
        required="120 m³/h",
        offered="115 m³/h",
        description="Vendor flow is 4.17% below the required rated flow",
        severity="Major (proposed, DA-009)",
        status="Open",
    ),
    DeviationExportRow(
        number="DEV-002",
        vendor="Vendor A",
        item="Seal",
        required="Plan 53B",
        offered="Plan 53A",
        description="Offered seal plan differs from the required plan",
        severity="Major (proposed, DA-009)",
        status="Open",
    ),
]

CLARIFICATIONS = [
    ClarificationExportRow(
        vendor="Vendor A",
        item=row.item,
        classification=row.classification,
        question=row.clarification,
        status="Draft",
    )
    for row in VENDOR_A_ROWS
    if row.classification != "Compliant"
]


def _field(group: str, name: str, value: str, **extra: str) -> MdsExportField:
    base = {
        "group_name": group,
        "display_name": name,
        "display_value": value,
        "status": "Populated",
        "original": value,
        "source": "PDS_P-101.xlsx · Sheet1!C10",
        "method": "excel_cell",
        "confidence": "0.95",
        "notes": "",
    }
    base.update(extra)
    return MdsExportField(**base)


def make_mds(*, watermark: bool) -> MdsExportInput:
    approved = {} if watermark else {
        "approved_by": "appr1",
        "approved_at": "2026-12-09T09:30:00Z",
        "content_sha256": "9f2c" + "0" * 60,
    }
    return MdsExportInput(
        header=HEADER,
        revision_label="Draft 1" if watermark else "Revision 1 (Engineer Approved)",
        state="draft" if watermark else "approved",
        watermark=watermark,
        schema_label="Centrifugal pump field schema v1.0.0 (demonstration, configurable, "
        "not exhaustive)",
        fields=[
            _field("General information", "Equipment tag", "P-101"),
            _field(
                "Hydraulic performance",
                "Rated flow",
                "120 m³/h",
                original="528 USgpm",
                method="rule_derivation",
                notes="528 USgpm = 119.92 m³/h; MDS rounds to 0 dp (ROUND_HALF_UP, DA-001)",
            ),
            _field(
                "Materials of construction",
                "Casing material",
                "ASTM A216 Gr. WCB",
                source="MaterialSpec_P-101.pdf · p.1 line 4",
                method="pdf_text_line",
                notes="DA-002",
            ),
            _field(
                "Testing and inspection",
                "Hydrotest requirement",
                "1.5 × MAWP",
                method="pdf_text_line",
            ),
            _field(
                "Driver and motor",
                "Motor enclosure",
                "",
                status="Missing",
                original="",
                source="",
                method="",
                confidence="",
            ),
        ],
        validation=[
            {
                "rule_id": "VAL-DP-001",
                "severity": "error",
                "outcome": "pass",
                "message": "Design pressure ≥ rated discharge pressure",
            }
        ],
        demo_assumptions=[
            {"code": "DA-001", "text": "Rated flow rounded to 0 dp, ROUND_HALF_UP."},
        ],
        **approved,
    )


def make_compliance() -> ComplianceExportInput:
    return ComplianceExportInput(
        header=HEADER,
        vendor_name="Vendor A",
        offer_reference="VA-2026-017 rev 0",
        mds_revision_label="Revision 1 (Engineer Approved)",
        analysis_mode="Pattern check (no AI)",
        rows=VENDOR_A_ROWS,
        not_checked=["Design temperature", "Bearing type"],
    )


def make_registers() -> RegisterExportInput:
    return RegisterExportInput(
        header=HEADER,
        mds_revision_label="Revision 1 (Engineer Approved)",
        clarifications=CLARIFICATIONS,
        deviations=DEVIATIONS,
    )


def _vendor(name: str, items: list[str], scores: tuple[str, str, str, str], rank: str) -> (
    TbeVendorColumn
):
    return TbeVendorColumn(
        vendor=name,
        technical_compliance=scores[0],
        deviation_score=scores[1],
        completeness=scores[2],
        total=scores[3],
        rank=rank,
        items=dict(zip(ITEMS, items, strict=True)),
    )


def make_tbe(*, provisional: bool) -> TbeExportInput:
    vendor_a = [r.classification for r in VENDOR_A_ROWS]
    return TbeExportInput(
        header=HEADER,
        mds_revision_label="Revision 1 (Engineer Approved)",
        state="Draft" if provisional else "Approved",
        provisional=provisional,
        provisional_reasons=["3 compliance results not confirmed", "2 severities not confirmed"]
        if provisional
        else [],
        weights={"Technical compliance": "50", "Deviation": "30", "Completeness": "20"},
        severity_weights={"Critical": "1.0", "Major": "0.6", "Minor": "0.3"},
        completeness_credit={
            "Compliant": "1",
            "Deviating": "1",
            "Unclear": "0.5",
            "Missing": "0",
        },
        assumption_note="Weights and formulas are demonstration assumptions (DA-010)",
        item_titles=ITEMS,
        vendors=[
            _vendor("Vendor A", vendor_a, ("20.00", "76.00", "70.00", "46.80"), "4"),
            _vendor(
                "Vendor B",
                ["Compliant", "Compliant", "Compliant", "Unclear", "Compliant"],
                ("80.00", "100.00", "90.00", "88.20"),
                "1",
            ),
        ],
        major_deviations=DEVIATIONS,
        missing_information=["Vendor A: Casing material"],
        clarifications=CLARIFICATIONS,
        technical_summary="Vendor B meets four of five items; hydrotest pressure is unclear.",
        engineer_comments="",
        approval_status="Not approved" if provisional else "Approved by appr1 at 2026-12-09",
        formula_text=[
            "TC = 100 · Σ w·[Compliant] / W",
            "DS = 100 · (1 − Σ(Deviating) w·sev / W)",
            "CO = 100 · Σ w·credit / W",
            "TOTAL = Σ weight × score / 100",
        ],
    )


def _is_rotated(obj: dict) -> bool:
    """A character drawn with a rotated text matrix (the diagonal watermark)."""
    matrix = obj.get("matrix")
    return obj.get("object_type") == "char" and matrix is not None and abs(matrix[1]) > 1e-6


def _upright_text(data: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return [
            page.filter(lambda obj: not _is_rotated(obj)).extract_text() or ""
            for page in pdf.pages
        ]


def _rotated_text(data: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return ["".join(c["text"] for c in page.chars if _is_rotated(c)) for page in pdf.pages]


@pytest.fixture
def pdf_pages() -> Callable[[bytes], list[str]]:
    """Horizontal text per page (the diagonal watermark characters are left out)."""
    return _upright_text


@pytest.fixture
def pdf_rotated() -> Callable[[bytes], list[str]]:
    """Diagonal (non-upright) characters per page, concatenated."""
    return _rotated_text


@pytest.fixture
def mds_draft() -> MdsExportInput:
    return make_mds(watermark=True)


@pytest.fixture
def mds_issued() -> MdsExportInput:
    return make_mds(watermark=False)


@pytest.fixture
def compliance_input() -> ComplianceExportInput:
    return make_compliance()


@pytest.fixture
def registers_input() -> RegisterExportInput:
    return make_registers()


@pytest.fixture
def tbe_provisional() -> TbeExportInput:
    return make_tbe(provisional=True)


@pytest.fixture
def tbe_confirmed() -> TbeExportInput:
    return make_tbe(provisional=False)
