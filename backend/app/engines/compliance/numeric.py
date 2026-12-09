"""Deterministic numeric checks: ``numeric_min`` and ``numeric_equal`` (Decimal, canonical unit)."""

from __future__ import annotations

from decimal import Decimal

from app.engines.compliance.config import CheckDef
from app.engines.compliance.context import (
    CheckContext,
    MethodResult,
    as_written,
    disagreeing,
    missing,
    requirement_missing,
    row_value_text,
    several_values,
)
from app.engines.formatting import display_unit, format_display, percent, plain
from app.engines.types import ExtractedCandidate, FieldValue, NormalisedQuantity

HUNDRED = Decimal(100)


def _stated_decimals(q: NormalisedQuantity) -> int:
    if q.stated_decimals is not None:
        return q.stated_decimals
    text = q.original_value.strip()
    return len(text.split(".", 1)[1]) if "." in text else 0


def _precision_half_width(q: NormalisedQuantity) -> Decimal | None:
    """Half-width of the offered value's stated-precision interval in the canonical unit, or None
    when no unit conversion took place (same unit, or an offset conversion such as °F -> °C)."""
    if q.value is None or q.normalised_value is None or q.value == 0:
        return None
    if q.conversion is not None and q.conversion.method in ("identity", "pint_offset"):
        return None
    factor = abs(q.normalised_value / q.value)
    if factor == 1:
        return None
    return Decimal("0.5") * Decimal(1).scaleb(-_stated_decimals(q)) * factor


class _Offer:
    """The first vendor candidate for the field, or why there is none."""

    def __init__(self, check: CheckDef, ctx: CheckContext) -> None:
        self.candidates = ctx.candidates_for(check.field_key)
        self.rows = [] if self.candidates else ctx.predicate_rows(check.evidence)
        self.candidate: ExtractedCandidate | None = self.candidates[0] if self.candidates else None


def _precheck(
    check: CheckDef, ctx: CheckContext, rule_text: str
) -> tuple[MethodResult | None, FieldValue | None, ExtractedCandidate | None]:
    """Common gates: requirement present, evidence present, offered value normalised and
    comparable. Returns (early result, requirement, candidate)."""
    field = ctx.field(check.field_key)
    req = ctx.requirement(check.field_key)
    if req is None or req.normalised_value is None:
        return requirement_missing(field, rule_text), None, None
    required = ctx.required_display(check.field_key)
    offer = _Offer(check, ctx)
    if offer.candidate is None:
        if not offer.rows:
            return missing(required, rule_text), None, None
        row = offer.rows[0]
        return (
            MethodResult(
                classification="unclear",
                reason="value_not_extracted",
                required_display=required,
                offered_display=row_value_text(row),
                explanation=f"The offer mentions the {field.name.lower()} but no value could be "
                "read; manual reading required",
                rule_text=rule_text,
                evidence=[ctx.row_evidence(r) for r in offer.rows],
                texts=[r.text for r in offer.rows],
            ),
            None,
            None,
        )
    if disagreeing(offer.candidates):
        return (
            several_values(
                ctx,
                field,
                required,
                rule_text,
                [as_written(c) for c in offer.candidates],
                [ctx.candidate_evidence(c) for c in offer.candidates],
                [c.quote for c in offer.candidates],
            ),
            None,
            None,
        )
    cand = offer.candidate
    base = MethodResult(
        classification="unclear",
        reason="unit_issue",
        required_display=required,
        offered_display=as_written(cand),
        explanation="",
        rule_text=rule_text,
        evidence=[ctx.candidate_evidence(cand)],
        texts=[cand.quote],
    )
    q = cand.normalisation
    if q is None or q.status != "ok" or q.normalised_value is None:
        status = q.status if q is not None else "not normalised"
        note = f": {q.note}" if q is not None and q.note else ""
        base.explanation = (
            f"Offered value {as_written(cand)} could not be normalised ({status}{note}); "
            "it is not compared"
        )
        return base, None, None
    if q.normalised_unit != req.normalised_unit:
        base.explanation = (
            f"Offered value {as_written(cand)} is in {q.normalised_unit}, the requirement in "
            f"{req.normalised_unit}; they are not compared"
        )
        return base, None, None
    if req.pressure_basis and q.pressure_basis and q.pressure_basis != req.pressure_basis:
        base.reason = "basis_mismatch"
        base.explanation = (
            f"Offered value {as_written(cand)} is {q.pressure_basis}, the requirement is "
            f"{req.pressure_basis}; no atmospheric reference is configured"
        )
        return base, None, None
    return None, req, cand


def numeric_min(check: CheckDef, ctx: CheckContext) -> MethodResult:
    tol = Decimal(str(check.params.get("tolerance_pct", "0")))
    offered_label = str(check.params.get("offered_label", "Offered value"))
    required_label = str(check.params.get("required_label", "the required value"))
    rule = "Rule: offered ≥ required" + (f" − {plain(tol)}%" if tol else "")
    early, req, cand = _precheck(check, ctx, rule)
    if early is not None:
        return early
    assert req is not None and cand is not None and cand.normalisation is not None
    q = cand.normalisation
    assert q.normalised_value is not None and req.normalised_value is not None
    offered, required = q.normalised_value, req.normalised_value
    threshold = required * (1 - tol / HUNDRED)
    result = MethodResult(
        classification="compliant",
        reason="meets_required",
        required_display=ctx.required_display(check.field_key),
        offered_display=as_written(cand),
        explanation=f"{offered_label} meets {required_label}",
        rule_text=rule,
        evidence=[ctx.candidate_evidence(cand)],
        texts=[cand.quote],
        value_found=True,
        details={"offered_normalised": plain(offered), "required_normalised": plain(required)},
    )
    if offered >= threshold:
        return result
    half_width = _precision_half_width(q)
    if half_width is not None and offered - half_width <= required <= offered + half_width:
        unit = display_unit(q.normalised_unit, q.pressure_basis)
        converted = format_display(offered, unit, 2)
        result.classification = "unclear"
        result.reason = "conversion_precision"
        result.explanation = (
            f"{offered_label} {as_written(cand)} ({converted}) is within conversion precision of "
            f"{required_label} {result.required_display}; the shortfall cannot be confirmed"
        )
        result.rule_text = f"{rule} (within conversion precision)"
        return result
    short = (required - offered) / required * HUNDRED
    result.classification = "deviating"
    result.reason = "below_required"
    result.explanation = f"{offered_label} is {percent(short, 2)}% below {required_label}"
    result.rule_text = f"{rule} ({percent(short, 1)}% short)"
    result.details["shortfall_pct"] = percent(short, 2)
    return result


def numeric_equal(check: CheckDef, ctx: CheckContext) -> MethodResult:
    offered_label = str(check.params.get("offered_label", "Offered value"))
    required_label = str(check.params.get("required_label", "the required value"))
    rule = "Rule: offered = required"
    early, req, cand = _precheck(check, ctx, rule)
    if early is not None:
        return early
    assert req is not None and cand is not None and cand.normalisation is not None
    offered, required = cand.normalisation.normalised_value, req.normalised_value
    assert offered is not None and required is not None
    required_shown = ctx.required_display(check.field_key)
    equal = offered == required
    result = MethodResult(
        classification="compliant" if equal else "deviating",
        reason="equal" if equal else "not_equal",
        required_display=required_shown,
        offered_display=as_written(cand),
        explanation=(
            f"{offered_label} matches {required_label}"
            if equal
            else f"{offered_label} {as_written(cand)} differs from {required_label} "
            f"{required_shown}"
        ),
        rule_text=rule,
        evidence=[ctx.candidate_evidence(cand)],
        texts=[cand.quote],
        value_found=True,
        details={"offered_normalised": plain(offered), "required_normalised": plain(required)},
    )
    if equal:
        return result
    # D27 stated-precision guard (review R4): "40 HP" is 29.83 kW, and 30 kW lies within the
    # precision the vendor stated, so the difference cannot be confirmed.
    half_width = _precision_half_width(cand.normalisation)
    if half_width is not None and abs(offered - required) <= half_width:
        unit = display_unit(cand.normalisation.normalised_unit, cand.normalisation.pressure_basis)
        converted = format_display(offered, unit, 2)
        result.classification = "unclear"
        result.reason = "conversion_precision"
        result.explanation = (
            f"{offered_label} {as_written(cand)} ({converted}) is within conversion precision of "
            f"{required_label} {required_shown}; the difference cannot be confirmed"
        )
        result.rule_text = f"{rule} (within conversion precision)"
    return result
