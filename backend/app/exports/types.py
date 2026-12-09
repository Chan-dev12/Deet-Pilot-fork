"""Input DTOs for the export writers. Services build these from the DB; writers return bytes.

All values are pre-formatted display strings (the writers never compute engineering numbers).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

DRAFT_WATERMARK = "DRAFT – NOT FOR VENDOR RELEASE"
DEMO_TEMPLATE_LABEL = "DEMONSTRATION TEMPLATE – not an industry-approved standard"
TECHNICAL_ONLY = "Technical evaluation only — not a commercial selection"


class _M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ExportHeader(_M):
    project_code: str
    project_name: str
    equipment_tag: str
    service: str | None = None
    generated_at: str  # ISO timestamp (UTC)
    generated_by: str  # username


class MdsExportField(_M):
    group_name: str
    display_name: str
    display_value: str  # "" when missing
    status: str  # Populated / Missing / Not applicable / Conflict
    original: str  # verbatim original value + unit, "" if none
    source: str  # "PDS_P-101.xlsx · Sheet1!C14" or "Manual entry (user, reason)"
    method: str  # extraction_method label
    confidence: str  # "0.95" or ""
    notes: str  # derivation, demo assumption, N/A reason


class MdsExportInput(_M):
    header: ExportHeader
    revision_label: str  # "Draft 1" / "Revision 1 (Engineer Approved)"
    state: str
    watermark: bool  # True unless the revision is approved AND issued for enquiry
    template_label: str = DEMO_TEMPLATE_LABEL
    schema_label: str
    content_sha256: str | None = None
    approved_by: str | None = None
    approved_at: str | None = None
    fields: list[MdsExportField]
    validation: list[dict[str, str]] = Field(
        default_factory=list
    )  # rule_id, severity, outcome, message
    demo_assumptions: list[dict[str, str]] = Field(default_factory=list)  # code, text


class ComplianceExportRow(_M):
    item: str
    required: str
    offered: str
    classification: str  # Compliant / Deviating / Unclear / Missing
    explanation: str
    rule: str
    evidence: str  # "VendorA_Offer.pdf · p.1 line 7: “Seal plan: Plan 53A”" or "No evidence found"
    clarification: str
    review: str  # "Unreviewed" / "Confirmed by eng1" / "Overridden by eng1: <reason>"


class ComplianceExportInput(_M):
    header: ExportHeader
    vendor_name: str
    offer_reference: str
    mds_revision_label: str
    analysis_mode: str  # "Local AI (model)" or "Pattern check (no AI)"
    rows: list[ComplianceExportRow]
    not_checked: list[str] = Field(default_factory=list)  # field display names not checked


class ClarificationExportRow(_M):
    vendor: str
    item: str
    classification: str
    question: str
    status: str


class DeviationExportRow(_M):
    number: str  # "DEV-001"
    vendor: str
    item: str
    required: str
    offered: str
    description: str
    severity: str  # "Major (confirmed)" / "Major (proposed, DA-009)"
    status: str


class RegisterExportInput(_M):
    header: ExportHeader
    mds_revision_label: str
    clarifications: list[ClarificationExportRow] = Field(default_factory=list)
    deviations: list[DeviationExportRow] = Field(default_factory=list)


class TbeVendorColumn(_M):
    vendor: str
    technical_compliance: str
    deviation_score: str
    completeness: str
    total: str
    rank: str  # "" while provisional
    items: dict[str, str]  # item title -> classification label


class TbeExportInput(_M):
    header: ExportHeader
    mds_revision_label: str
    state: str  # Draft / Submitted / Approved
    provisional: bool
    provisional_reasons: list[str] = Field(default_factory=list)
    weights: dict[str, str]  # "Technical compliance" -> "50"
    severity_weights: dict[str, str]
    completeness_credit: dict[str, str]
    assumption_note: str  # "Weights and formulas are demonstration assumptions (DA-010)"
    item_titles: list[str]
    vendors: list[TbeVendorColumn]
    major_deviations: list[DeviationExportRow] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)  # "Vendor A: Casing material"
    clarifications: list[ClarificationExportRow] = Field(default_factory=list)
    technical_summary: str = ""
    engineer_comments: str = ""
    approval_status: str = ""  # "Approved by appr1 at ..." / "Not approved"
    formula_text: list[str] = Field(default_factory=list)
    technical_only_notice: str = TECHNICAL_ONLY
