"""Shared state and result types for the compliance check methods."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.engines.compliance.config import CheckDef, ComplianceConfig, EvidencePredicate
from app.engines.compliance.lexicon import matches_predicate
from app.engines.mds.display import value_display
from app.engines.schema import FieldDef, FieldSchema
from app.engines.types import (
    Classification,
    DocumentContent,
    Evidence,
    ExtractedCandidate,
    FieldValue,
    Row,
)

NOT_STATED = "Not stated"
NO_EVIDENCE = "No evidence found in the offer"


@dataclass(frozen=True)
class CheckContext:
    requirements: dict[str, FieldValue]
    candidates: list[ExtractedCandidate]
    content: DocumentContent
    document_name: str
    schema: FieldSchema
    config: ComplianceConfig

    def field(self, key: str) -> FieldDef:
        return self.schema.field(key)

    def candidates_for(self, field_key: str) -> list[ExtractedCandidate]:
        """Vendor candidates for the field, in document order (the extraction order)."""
        return [c for c in self.candidates if c.field_key == field_key]

    def predicate_rows(self, predicate: EvidencePredicate) -> list[Row]:
        return [r for r in self.content.rows if r.cells and matches_predicate(r.text, predicate)]

    def candidate_evidence(self, candidate: ExtractedCandidate) -> Evidence:
        return Evidence(
            quote=candidate.quote, location=candidate.location, document_name=self.document_name
        )

    def row_evidence(self, row: Row) -> Evidence:
        return Evidence(
            quote=row.text, location=row.cells[-1].location, document_name=self.document_name
        )

    def requirement(self, field_key: str) -> FieldValue | None:
        return self.requirements.get(field_key)

    def required_display(self, field_key: str) -> str:
        value = self.requirements.get(field_key)
        shown = value_display(value, self.field(field_key)) if value else None
        return shown or NOT_STATED


@dataclass
class MethodResult:
    classification: Classification
    reason: str
    required_display: str
    offered_display: str
    explanation: str
    rule_text: str
    evidence: list[Evidence] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)  # verbatim quotes scanned by the lexicon
    details: dict[str, str] = field(default_factory=dict)
    value_found: bool = False  # a value / code / grade / number was read from the evidence


@dataclass(frozen=True)
class Source:
    """One piece of offer evidence for a text-like check (a candidate or a predicate row)."""

    value_texts: list[str]  # texts to parse, most specific first
    offered_text: str  # what the vendor wrote, as shown in the matrix
    quote: str
    evidence: Evidence


def as_written(candidate: ExtractedCandidate) -> str:
    """Offered value as written: '115 m³/h', '530 USgpm', '30 bar g'."""
    value = candidate.original_value.strip()
    unit = (candidate.original_unit or "").strip()
    if not unit or value.endswith(unit):
        return value
    return f"{value} {unit}"


def row_value_text(row: Row) -> str:
    """The value part of a row: the last non-empty cell, or the text after the first ':'."""
    cells = [c.text.strip() for c in row.cells if c.text.strip()]
    if len(cells) > 1:
        return cells[-1]
    text = row.text.strip()
    if ":" in text:
        return text.split(":", 1)[1].strip() or text
    return text


def sources_for(check: CheckDef, ctx: CheckContext) -> list[Source]:
    """Candidates for the check's field; when there are none, rows matching the predicate."""
    candidates = ctx.candidates_for(check.field_key)
    if candidates:
        return [
            Source(
                value_texts=[t for t in (c.original_value, c.text_value, c.quote) if t],
                offered_text=c.original_value.strip() or (c.text_value or ""),
                quote=c.quote,
                evidence=ctx.candidate_evidence(c),
            )
            for c in candidates
        ]
    return [
        Source(
            value_texts=[row_value_text(r), r.text],
            offered_text=row_value_text(r),
            quote=r.text,
            evidence=ctx.row_evidence(r),
        )
        for r in ctx.predicate_rows(check.evidence)
    ]


def reading(candidate: ExtractedCandidate) -> tuple[object, ...]:
    """What a candidate says, for comparing candidates: the normalised quantity when there is one,
    otherwise the value and unit as written."""
    q = candidate.normalisation
    if q is not None and q.status == "ok" and q.normalised_value is not None:
        return ("normalised", q.normalised_value, q.normalised_unit, q.pressure_basis)
    return ("as_written", candidate.original_value.strip(), (candidate.original_unit or "").strip())


def disagreeing(candidates: list[ExtractedCandidate]) -> bool:
    """True when the offer states more than one different value for the field, or a single
    statement holds several values (extraction flag ``multiple_values``). Review R3."""
    if any("multiple_values" in c.flags for c in candidates):
        return True
    return len({reading(c) for c in candidates}) > 1


def several_values(
    ctx: CheckContext,
    field: FieldDef,
    required: str,
    rule_text: str,
    offered: list[str],
    evidence: list[Evidence],
    texts: list[str],
) -> MethodResult:
    """UNCLEAR: the offer gives several different values; no one of them is picked (P3, P4)."""
    shown = list(dict.fromkeys(o for o in offered if o))
    return MethodResult(
        classification="unclear",
        reason="multiple_values",
        required_display=required,
        offered_display=" / ".join(shown) or NOT_STATED,
        explanation=f"The offer states different values for the {field.name.lower()} "
        f"({'; '.join(shown)}); the offered value cannot be confirmed",
        rule_text=rule_text,
        evidence=evidence,
        texts=texts,
        value_found=True,
    )


def missing(required: str, rule_text: str) -> MethodResult:
    return MethodResult(
        classification="missing",
        reason="not_stated",
        required_display=required,
        offered_display=NOT_STATED,
        explanation=NO_EVIDENCE,
        rule_text=rule_text,
    )


def requirement_missing(field: FieldDef, rule_text: str) -> MethodResult:
    return MethodResult(
        classification="unclear",
        reason="requirement_missing",
        required_display=NOT_STATED,
        offered_display=NOT_STATED,
        explanation=f"The approved MDS has no usable value for {field.name}; "
        "the check cannot be evaluated",
        rule_text=rule_text,
    )
