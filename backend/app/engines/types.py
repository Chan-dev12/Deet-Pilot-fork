"""Shared DTOs for the pure engines (the contract between engines, services, exports and tests).

Rules:
* Engineering numbers are ``Decimal``; never float.
* Every DTO is a frozen Pydantic model, so it serialises to JSON for storage
  (``model_dump(mode="json")``).
* Engines import only this module, ``app.engines.schema``, each other, and the standard library /
  pint / openpyxl / pdfplumber / yaml / httpx (LLM provider).
  Never SQLAlchemy, FastAPI or app.models.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------------------------------------------------------------------------------------------
# Ingestion: one row model for xlsx and text PDF
# ---------------------------------------------------------------------------------------------

LocationKind = Literal["excel_cell", "pdf_table_cell", "pdf_text_line"]


class SourceLocation(_Frozen):
    kind: LocationKind
    sheet: str | None = None  # xlsx
    cell: str | None = None  # xlsx A1 reference of the cell (top-left of a merged range)
    page: int | None = None  # pdf, 1-based
    bbox: tuple[Decimal, Decimal, Decimal, Decimal] | None = (
        None  # pdf points (x0, top, x1, bottom)
    )
    table_index: int | None = None  # pdf table on the page, 0-based
    row_index: int | None = None  # 0-based row in sheet/table
    col_index: int | None = None  # 0-based column
    line_index: int | None = None  # pdf text line on the page, 0-based

    def label(self) -> str:
        """Human-readable locator: 'Sheet1!C14', 'p.2 table 1 r3 c2', 'p.1 line 14'."""
        if self.kind == "excel_cell":
            return f"{self.sheet}!{self.cell}"
        if self.kind == "pdf_table_cell":
            return (
                f"p.{self.page} table {(self.table_index or 0) + 1} "
                f"r{(self.row_index or 0) + 1} c{(self.col_index or 0) + 1}"
            )
        return f"p.{self.page} line {(self.line_index or 0) + 1}"


class Cell(_Frozen):
    text: str  # verbatim cell text (stripped of surrounding whitespace)
    location: SourceLocation


class Row(_Frozen):
    """A logical row: an xlsx sheet row, a pdf table row, or a pdf text line (one cell)."""

    cells: list[Cell]
    text: str  # cells joined with " | " (pdf text line: the line itself)
    sheet: str | None = None
    page: int | None = None


class DocumentContent(_Frozen):
    file_kind: Literal["xlsx", "pdf"]
    rows: list[Row]
    page_count: int | None = None
    sheets: list[str] = Field(default_factory=list)
    scanned_pages: list[int] = Field(
        default_factory=list
    )  # pages with no text layer (OCR deferred)
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------------------------

NormalisationStatus = Literal[
    "ok", "ambiguous", "unknown_unit", "incompatible", "not_numeric", "not_applicable"
]


class ConversionRecord(_Frozen):
    from_value: Decimal
    from_unit: str  # as written
    to_unit: str  # canonical display unit, e.g. "m³/h"
    factor_text: str  # human-readable, e.g. "1 USgpm = 0.22712470704 m³/h"
    method: Literal["pint_factor", "pint_offset", "identity"]
    pint_version: str
    result_full: Decimal  # unrounded (12 significant digits, ROUND_HALF_EVEN)


class NormalisedQuantity(_Frozen):
    status: NormalisationStatus
    original_value: str
    original_unit: str | None
    value: Decimal | None = None  # parsed number as written
    normalised_value: Decimal | None = None  # 12 significant digits, ROUND_HALF_EVEN
    normalised_unit: str | None = None  # canonical display unit
    pressure_basis: Literal["gauge", "absolute", "differential", "unspecified"] | None = None
    stated_decimals: int | None = None  # decimals written in the original (for agreement intervals)
    conversion: ConversionRecord | None = None
    note: str | None = None  # why ambiguous / incompatible etc.


class UnitPolicy(_Frozen):
    """Project-level unit conventions (DA-015). Empty = conservative defaults."""

    hp_means: Literal["mechanical", "electrical", "metric"] | None = None


# ---------------------------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------------------------

ExtractionMethod = Literal[
    "excel_cell",
    "pdf_table_cell",
    "pdf_text_line",
    "llm_structured",
    "pattern_fallback",
    "rule_derivation",
    "manual_entry",
]
DocumentRole = Literal["pds", "project_spec", "material_spec", "vendor_offer", "other"]


class ExtractedCandidate(_Frozen):
    field_key: str
    display_name: str
    original_value: str  # verbatim value text from the source
    original_unit: str | None = None  # verbatim unit text (None if none written)
    quote: str  # verbatim source text that contains the value (row text / line)
    label_text: str | None = None  # the label as written in the source, if matched
    location: SourceLocation  # where the VALUE is
    extraction_method: ExtractionMethod
    normalisation: NormalisedQuantity | None = None  # quantity fields only
    text_value: str | None = None  # canonical text / designation ("Plan 53B", "IP55", "1.5 × MAWP")
    expression_multiplier: Decimal | None = None  # expression fields ("1.5" of "1.5 × MAWP")
    confidence: Decimal  # 0..1, 2 dp, from the factor model
    confidence_factors: dict[str, Decimal]
    flags: list[str] = Field(default_factory=list)  # e.g. ambiguous_unit, low_confidence, hedged


class ConflictGroup(_Frozen):
    field_key: str
    candidate_indexes: list[int]  # indexes into the candidate list given to detection
    summary: str  # e.g. "Design pressure: 16 bar g (PDS_P-101.xlsx Sheet1!C30) vs 18 bar g (...)"


class ExtractionResult(_Frozen):
    candidates: list[ExtractedCandidate]
    missing_required: list[str]  # required field keys with no candidate
    conflicts: list[ConflictGroup]
    llm_used: bool
    notes: list[str] = Field(default_factory=list)


class LlmFieldAnswer(_Frozen):
    field_key: str
    value_text: str  # verbatim
    unit_text: str | None = None
    quote: str  # verbatim quote from the provided text
    anchor: str  # row/line id given to the model, e.g. "r12"


class LlmClauseAnswer(_Frozen):
    classification: Literal["compliant", "deviating", "unclear", "missing"]
    quote: str
    anchor: str
    rationale: str


class LlmProvider(Protocol):
    """Injected into engines. Production: Ollama. Tests: fakes under tests/ only."""

    name: str
    model: str

    def extract_fields(
        self, rows: list[tuple[str, str]], fields: list[dict]
    ) -> list[LlmFieldAnswer]: ...

    def classify_clause(
        self, requirement: str, evidence_rows: list[tuple[str, str]]
    ) -> LlmClauseAnswer | None: ...


# ---------------------------------------------------------------------------------------------
# Rules (validation + derivation)
# ---------------------------------------------------------------------------------------------


class FieldValue(_Frozen):
    """A field value as the rules / compliance engines see it (from the MDS or an offer)."""

    field_key: str
    value_type: str
    normalised_value: Decimal | None = None
    normalised_unit: str | None = None
    pressure_basis: str | None = None
    text_value: str | None = None
    expression_multiplier: Decimal | None = None
    original_value: str | None = None
    original_unit: str | None = None
    precision: int | None = None
    display_value: str | None = None  # e.g. "120 m³/h"


class RuleResult(_Frozen):
    rule_id: str
    rule_version: int
    severity: Literal["error", "warning", "info"]
    outcome: Literal["pass", "fail", "not_evaluable"]
    field_keys: list[str]
    message: str
    expected: str | None = None
    actual: str | None = None
    approval_status: str
    reference: str | None = None


class DerivationProposal(_Frozen):
    rule_id: str
    field_key: str
    proposed_value: Decimal
    precision: int
    proposed_display: str  # e.g. "120 m³/h"
    explanation: str  # e.g. "528 USgpm = 119.92 m³/h; MDS rounds to 0 dp (ROUND_HALF_UP, DA-001)"
    assumption: str | None = None  # DA code


# ---------------------------------------------------------------------------------------------
# Compliance
# ---------------------------------------------------------------------------------------------

Classification = Literal["compliant", "deviating", "unclear", "missing"]
Severity = Literal["minor", "major", "critical"]


class Evidence(_Frozen):
    quote: str
    location: SourceLocation
    document_name: str | None = None


class CheckOutcome(_Frozen):
    check_id: str  # e.g. CMP-FLOW-001
    field_key: str
    classification: Classification
    required_display: str
    offered_display: str
    explanation: str
    rule_text: str  # e.g. "Rule: offered ≥ required (4.2% short)"
    method: Literal["deterministic", "lexicon", "llm", "pattern_fallback"]
    evidence: list[Evidence] = Field(default_factory=list)
    details: dict[str, str] = Field(default_factory=dict)


class ItemOutcome(_Frozen):
    item_key: str  # e.g. rated_flow, seal_plan, casing_material, hydrotest, motor
    title: str
    order: int
    classification: Classification  # worst of checks
    required_display: str
    offered_display: str
    explanation: str
    rule_text: str
    method: str
    checks: list[CheckOutcome]
    evidence: list[Evidence]
    proposed_severity: Severity | None = None  # only when deviating (DA-009)


class ClarificationText(_Frozen):
    item_key: str
    template_id: str
    text: str
    needed: bool


# ---------------------------------------------------------------------------------------------
# TBE
# ---------------------------------------------------------------------------------------------


class TbeItemInput(_Frozen):
    item_key: str
    classification: Classification
    severity: Severity | None = None  # deviating items only
    importance: Decimal = Decimal("1")


class TbeConfig(_Frozen):
    weight_technical_compliance: Decimal
    weight_deviation: Decimal
    weight_completeness: Decimal
    severity_weights: dict[str, Decimal]  # minor/major/critical
    completeness_credit: dict[str, Decimal]  # compliant/deviating/unclear/missing


class TbeScoreResult(_Frozen):
    evaluable: bool
    technical_compliance: Decimal | None
    deviation_score: Decimal | None
    completeness: Decimal | None
    total: Decimal | None
    explanation: list[str]  # human-readable derivation of every number
