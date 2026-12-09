"""Value parsing per value_type and candidate construction (shared by every extraction method)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.engines.extraction.confidence import score
from app.engines.extraction.config import ConfidenceConfig
from app.engines.schema import DesignationDef, ExpressionDef, FieldDef
from app.engines.types import (
    ExtractedCandidate,
    ExtractionMethod,
    NormalisedQuantity,
    SourceLocation,
    UnitPolicy,
)
from app.engines.units import normalise_quantity
from app.engines.units.config import unit_table
from app.engines.units.parsing import find_numbers, looks_like_range, parse_value, quantities_in

_COMBINE_SEP = re.compile(r"\s*(?:/|\+|&|\band\b)\s*", re.IGNORECASE)

STATUS_FLAGS = {
    "ambiguous": "ambiguous_unit",
    "unknown_unit": "unknown_unit",
    "incompatible": "incompatible_unit",
    "not_numeric": "not_numeric",
}


def parse_designation(defn: DesignationDef, text: str) -> str | None:
    """Canonical designation text, keeping combined codes: "Plan 11/53B" -> "Plan 11/53B"."""
    pattern = re.compile(defn.pattern)
    first = pattern.search(text)
    if first is None:
        return None
    codes = [first.group(1)]
    prefix = text[first.start() : first.start(1)]
    pos = first.end()
    while True:
        sep = _COMBINE_SEP.match(text, pos)
        if sep is None or sep.end() >= len(text):
            break
        rest = sep.end()
        full = pattern.match(text, rest)
        if full is not None:
            codes.append(full.group(1))
            pos = full.end()
            continue
        probe = pattern.match(prefix + text[rest:])
        if probe is None or probe.start(1) < len(prefix):
            break
        codes.append(probe.group(1))
        pos = rest + probe.end() - len(prefix)
    if defn.upper:
        codes = [c.upper() for c in codes]
    unique = list(dict.fromkeys(codes))
    return defn.format.format("/".join(unique))


def parse_expression(defn: ExpressionDef, text: str) -> tuple[Decimal, str] | None:
    """("1.5 × MAWP") -> (Decimal('1.5'), '1.5 × MAWP')."""
    match = re.search(defn.pattern, text)
    if match is None:
        return None
    try:
        multiplier = Decimal(match.group(1))
    except InvalidOperation:
        return None
    return multiplier, defn.format.format(match.group(1))


@dataclass
class ParsedField:
    original_value: str
    original_unit: str | None = None
    normalisation: NormalisedQuantity | None = None
    text_value: str | None = None
    expression_multiplier: Decimal | None = None
    flags: list[str] = field(default_factory=list)


def _quantity(
    fdef: FieldDef, value_text: str, unit_text: str | None, unit_hint: str | None,
    policy: UnitPolicy, config_dir: Path,
) -> ParsedField:
    table = unit_table(config_dir)
    embedded = parse_value(value_text, table)
    has_embedded_unit = embedded.unit is not None and embedded.unit.unit_text is not None
    unit = unit_text if unit_text else (None if has_embedded_unit else unit_hint)
    nq = normalise_quantity(value_text, unit, fdef, policy, config_dir)
    flags: list[str] = []
    if nq.status in STATUS_FLAGS:
        flags.append(
            "unit_missing" if nq.status == "ambiguous" and nq.original_unit is None
            else STATUS_FLAGS[nq.status]
        )
    if nq.status == "ambiguous" and nq.pressure_basis == "unspecified" and nq.original_unit:
        flags.append("ambiguous_pressure_basis")
    quantity = table.config.unit_sets[fdef.unit_set].quantity if fdef.unit_set else None
    same_dimension = [
        tok for tok, split in quantities_in(value_text, table)
        if split.lookup is not None and split.lookup.quantity == quantity
    ]
    if len(same_dimension) > 1 or looks_like_range(value_text):
        flags.append("multiple_values")
    return ParsedField(
        original_value=nq.original_value, original_unit=nq.original_unit, normalisation=nq,
        flags=flags,
    )


def parse_field_value(
    fdef: FieldDef, value_text: str, unit_text: str | None, unit_hint: str | None,
    label_text: str | None, policy: UnitPolicy, config_dir: Path,
) -> ParsedField:
    text = value_text.strip()
    if fdef.value_type == "quantity":
        return _quantity(fdef, text, unit_text, unit_hint, policy, config_dir)
    if fdef.value_type == "designation":
        assert fdef.designation is not None
        canonical = parse_designation(fdef.designation, text)
        if canonical is None and label_text:
            # "Seal plan | 53B": the code is stated by the label + value together
            canonical = parse_designation(fdef.designation, f"{label_text} {text}")
        flags = [] if canonical else ["designation_not_recognised"]
        return ParsedField(original_value=text, text_value=canonical, flags=flags)
    if fdef.value_type == "expression":
        assert fdef.expression is not None
        parsed = parse_expression(fdef.expression, text)
        if parsed is None:
            return ParsedField(original_value=text, flags=["expression_not_recognised"])
        return ParsedField(
            original_value=text, text_value=parsed[1], expression_multiplier=parsed[0]
        )
    if fdef.value_type == "integer":
        numbers = find_numbers(text)
        if len(numbers) != 1 or numbers[0].decimals:
            return ParsedField(original_value=text, flags=["not_numeric"])
        return ParsedField(original_value=text, text_value=numbers[0].text)
    return ParsedField(original_value=text, text_value=text or None)


def build_candidate(
    fdef: FieldDef, *, method: ExtractionMethod, value_text: str, unit_text: str | None,
    unit_hint: str | None, quote: str, label_text: str | None, location: SourceLocation,
    policy: UnitPolicy, config_dir: Path, confidence: ConfidenceConfig,
    extra_flags: tuple[str, ...] = (),
) -> ExtractedCandidate:
    parsed = parse_field_value(
        fdef, value_text, unit_text, unit_hint, label_text, policy, config_dir
    )
    flags = list(dict.fromkeys([*parsed.flags, *extra_flags]))
    value, factors, conf_flags = score(method, fdef.value_type, parsed.normalisation, flags,
                                       confidence)
    return ExtractedCandidate(
        field_key=fdef.key,
        display_name=fdef.name,
        original_value=parsed.original_value,
        original_unit=parsed.original_unit,
        quote=quote,
        label_text=label_text,
        location=location,
        extraction_method=method,
        normalisation=parsed.normalisation,
        text_value=parsed.text_value,
        expression_multiplier=parsed.expression_multiplier,
        confidence=value,
        confidence_factors=factors,
        flags=[*flags, *conf_flags],
    )


def is_clean(candidate: ExtractedCandidate) -> bool:
    """No parsing flag at all (used to choose between fields that share a label)."""
    return not [f for f in candidate.flags if f != "low_confidence"]
