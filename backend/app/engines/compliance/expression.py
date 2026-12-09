"""Deterministic ``expression_ratio`` check (e.g. hydrotest ≥ 1.5 × MAWP, DA-003)."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.engines.compliance.config import CheckDef
from app.engines.compliance.context import (
    CheckContext,
    MethodResult,
    as_written,
    missing,
    requirement_missing,
    row_value_text,
)
from app.engines.formatting import plain, round_half_up
from app.engines.schema import ExpressionDef
from app.engines.types import Evidence, ExtractedCandidate


def parse_multiplier(texts: list[str | None], expression: ExpressionDef) -> Decimal | None:
    for text in texts:
        if not text:
            continue
        match = re.search(expression.pattern, text)
        if match:
            try:
                return Decimal(match.group(1))
            except InvalidOperation:
                continue
    return None


def _factor_result(
    multiplier: Decimal,
    required_multiplier: Decimal,
    offered: str,
    required: str,
    evidence: Evidence,
    quote: str,
    rule: str,
) -> MethodResult:
    ok = multiplier >= required_multiplier
    verb = "meets" if ok else "is below"
    return MethodResult(
        classification="compliant" if ok else "deviating",
        reason="factor_ok" if ok else "factor_below",
        required_display=required,
        offered_display=offered,
        explanation=f"Offered factor {offered} {verb} the required {required}",
        rule_text=rule,
        evidence=[evidence],
        texts=[quote],
        value_found=True,
        details={"offered_factor": plain(multiplier)},
    )


def _ratio_result(
    check: CheckDef,
    ctx: CheckContext,
    pressure: ExtractedCandidate,
    reference: ExtractedCandidate | None,
    required_multiplier: Decimal,
    required: str,
    rule: str,
) -> MethodResult:
    p_label = str(check.params.get("pressure_label", "Test pressure"))
    r_label = str(check.params.get("reference_label", "reference pressure"))
    decimals = int(check.params.get("ratio_decimals", 2))
    used = [pressure] + ([reference] if reference else [])
    result = MethodResult(
        classification="unclear",
        reason="unit_issue",
        required_display=required,
        offered_display=as_written(pressure),
        explanation="",
        rule_text=rule,
        evidence=[ctx.candidate_evidence(c) for c in used],
        texts=[c.quote for c in used],
    )
    pq = pressure.normalisation
    if pq is None or pq.status != "ok" or pq.normalised_value is None:
        result.explanation = f"{p_label} {as_written(pressure)} could not be normalised"
        return result
    result.value_found = True
    if reference is None:
        result.reason = "mawp_missing"
        result.explanation = (
            f"{p_label} stated ({as_written(pressure)}) but {r_label} not stated; "
            f"the {required} factor cannot be verified"
        )
        return result
    rq = reference.normalisation
    if rq is None or rq.status != "ok" or rq.normalised_value is None or rq.normalised_value <= 0:
        result.explanation = f"{r_label} {as_written(reference)} could not be normalised"
        return result
    if rq.normalised_unit != pq.normalised_unit or rq.pressure_basis != pq.pressure_basis:
        result.reason = "basis_mismatch"
        result.explanation = (
            f"{p_label} {as_written(pressure)} and {r_label} {as_written(reference)} are not on "
            "the same unit and pressure basis; the ratio is not computed"
        )
        return result
    ratio = pq.normalised_value / rq.normalised_value
    ok = ratio >= required_multiplier
    ratio_text = format(round_half_up(ratio, decimals), "f")
    result.classification = "compliant" if ok else "deviating"
    result.reason = "ratio_ok" if ok else "ratio_below"
    result.offered_display = f"{as_written(pressure)} ({ratio_text} × {r_label})"
    result.explanation = (
        f"{p_label} {as_written(pressure)} is {ratio_text} × {r_label} "
        f"{as_written(reference)}, which {'meets' if ok else 'is below'} the required {required}"
    )
    result.details["ratio"] = ratio_text
    return result


def expression_ratio(check: CheckDef, ctx: CheckContext) -> MethodResult:
    field = ctx.field(check.field_key)
    if field.expression is None:
        raise ValueError(f"{check.id}: field {field.key} has no expression definition")
    req = ctx.requirement(check.field_key)
    required_multiplier = req.expression_multiplier if req else None
    rule = "Rule: offered factor ≥ required factor"
    if req is None or required_multiplier is None:
        return requirement_missing(field, rule)
    required = ctx.required_display(check.field_key)
    rule = f"Rule: test pressure ≥ {required}"

    # (i) a stated factor ("1.5 × MAWP")
    stated = ctx.candidates_for(check.field_key)
    for cand in stated:
        texts = [cand.original_value, cand.text_value, cand.quote]
        multiplier = cand.expression_multiplier or parse_multiplier(texts, field.expression)
        if multiplier is not None:
            offered = field.expression.format.format(plain(multiplier))
            return _factor_result(
                multiplier,
                required_multiplier,
                offered,
                required,
                ctx.candidate_evidence(cand),
                cand.quote,
                rule,
            )

    # (ii)/(iii) test pressure, with or without the reference pressure (MAWP)
    pressure_field = check.params.get("pressure_field")
    reference_field = check.params.get("reference_field") or field.expression.reference_field
    pressures = ctx.candidates_for(pressure_field) if pressure_field else []
    if pressures:
        references = ctx.candidates_for(reference_field)
        reference = references[0] if references else None
        return _ratio_result(
            check, ctx, pressures[0], reference, required_multiplier, required, rule
        )

    # (iv) hydrotest text without a number, from a candidate or a predicate row
    if stated:
        cand = stated[0]
        offered = cand.original_value.strip()
        evidence = [ctx.candidate_evidence(cand)]
        quotes = [cand.quote]
    else:
        rows = ctx.predicate_rows(check.evidence)
        if not rows:
            return missing(required, rule)  # (v)
        for row in rows:
            multiplier = parse_multiplier([row.text], field.expression)
            if multiplier is not None:
                offered = field.expression.format.format(plain(multiplier))
                return _factor_result(
                    multiplier,
                    required_multiplier,
                    offered,
                    required,
                    ctx.row_evidence(row),
                    row.text,
                    rule,
                )
        offered = row_value_text(rows[0])
        evidence = [ctx.row_evidence(r) for r in rows]
        quotes = [r.text for r in rows]
    return MethodResult(
        classification="unclear",
        reason="no_number",
        required_display=required,
        offered_display=offered,
        explanation=f"{field.name} stated without a test pressure or factor (\"{offered}\")",
        rule_text=rule,
        evidence=evidence,
        texts=quotes,
    )
