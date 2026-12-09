"""Generic derivation checks (DRV-*): ``round_converted``. Proposals only (D10)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.engines.formatting import display_unit, format_display, round_half_up
from app.engines.rules.config import (
    RoundConvertedParams,
    RuleDef,
    load_rule_set,
    param_fields,
    parse_params,
)
from app.engines.schema import FieldSchema
from app.engines.types import DerivationProposal, FieldValue


def _parse_decimal(text: str | None) -> Decimal | None:
    if not text:
        return None
    try:
        return Decimal(text.strip().replace(",", ""))
    except InvalidOperation:
        return None


def _was_converted(value: FieldValue) -> bool:
    """True when the stored normalised value came from a conversion out of another unit."""
    if value.normalised_value is None or not value.original_unit or not value.normalised_unit:
        return False
    if value.original_unit.strip() == value.normalised_unit:
        return False
    original_number = _parse_decimal(value.original_value)
    # An identity conversion ("115 m3/h" spelling of m³/h) leaves the number unchanged.
    return original_number is None or original_number != value.normalised_value


def _round_converted(
    rule: RuleDef, params: RoundConvertedParams, values: dict[str, FieldValue]
) -> DerivationProposal | None:
    value = values.get(params.field)
    if value is None or not _was_converted(value):
        return None
    assert value.normalised_value is not None
    rounded = round_half_up(value.normalised_value, params.decimals)
    unit = display_unit(value.normalised_unit, value.pressure_basis)
    original = " ".join(p for p in (value.original_value, value.original_unit) if p)
    converted = format_display(value.normalised_value, unit, params.explanation_decimals)
    reference = f" per {rule.reference}" if rule.reference else ""
    explanation = (
        f"{original} = {converted}; MDS value rounded to {params.decimals} dp "
        f"({params.rounding}){reference}"
    )
    return DerivationProposal(
        rule_id=rule.id,
        field_key=params.field,
        proposed_value=rounded,
        precision=params.decimals,
        proposed_display=format_display(rounded, unit, params.decimals),
        explanation=explanation,
        assumption=rule.reference if rule.approval_status == "demo_assumption" else None,
    )


def run_derivation_rules(
    values: dict[str, FieldValue], schema: FieldSchema, config_dir: Path
) -> list[DerivationProposal]:
    rule_set = load_rule_set(config_dir, "derivation")
    known = schema.by_key()
    proposals: list[DerivationProposal] = []
    for rule in rule_set.rules:
        params = parse_params("derivation", rule)
        unknown = [key for key in param_fields(params) if key not in known]
        if unknown:
            raise ValueError(f"{rule.id}: unknown field keys {unknown}")
        if not rule.runnable:
            continue
        if isinstance(params, RoundConvertedParams):
            proposal = _round_converted(rule, params, values)
            if proposal is not None:
                proposals.append(proposal)
    return proposals
