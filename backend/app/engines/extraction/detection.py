"""Conflict detection (D8, DA-008). Never resolves: it only groups disagreeing candidates.

Quantities agree iff their stated-precision intervals overlap after normalisation: the half-width is
0.5 x 10^-stated_decimals in the ORIGINAL unit, converted by the same factor (offset units: the
factor only). Values that could not be normalised compare by their original text. Text, designation
and expression values compare canonical text, case- and whitespace-insensitively.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.engines.schema import FieldSchema
from app.engines.types import ConflictGroup, ExtractedCandidate, NormalisedQuantity

_FACTOR = re.compile(r"=\s*(-?\d+(?:\.\d+)?)")
_HALF = Decimal("0.5")


def _fold(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


def conversion_factor(nq: NormalisedQuantity) -> Decimal:
    """Slope of the conversion recorded on the quantity (1 for identity / no conversion)."""
    record = nq.conversion
    if record is None or record.method == "identity":
        return Decimal(1)
    match = _FACTOR.search(record.factor_text)
    if match is None:
        raise ValueError(f"cannot read conversion factor from {record.factor_text!r}")
    try:
        return abs(Decimal(match.group(1)))
    except InvalidOperation as exc:  # pragma: no cover - regex guarantees a number
        raise ValueError(record.factor_text) from exc


def interval(nq: NormalisedQuantity) -> tuple[Decimal, Decimal]:
    assert nq.normalised_value is not None
    decimals = nq.stated_decimals or 0
    half = _HALF * Decimal(10) ** -decimals * conversion_factor(nq)
    return nq.normalised_value - half, nq.normalised_value + half


def _comparable(nq: NormalisedQuantity | None) -> bool:
    return nq is not None and nq.status == "ok" and nq.normalised_value is not None


def _original_text(candidate: ExtractedCandidate) -> str:
    return _fold(f"{candidate.original_value} {candidate.original_unit or ''}")


def values_agree(a: ExtractedCandidate, b: ExtractedCandidate, value_type: str) -> bool:
    if value_type == "quantity":
        na, nb = a.normalisation, b.normalisation
        if _comparable(na) and _comparable(nb):
            assert na is not None and nb is not None
            if na.normalised_unit != nb.normalised_unit or na.pressure_basis != nb.pressure_basis:
                return False
            lo_a, hi_a = interval(na)
            lo_b, hi_b = interval(nb)
            return lo_a <= hi_b and lo_b <= hi_a
        return _original_text(a) == _original_text(b)
    if value_type == "expression" and a.expression_multiplier is not None and (
        b.expression_multiplier is not None
    ):
        return a.expression_multiplier == b.expression_multiplier
    return _fold(a.text_value or a.original_value) == _fold(b.text_value or b.original_value)


def shown_value(candidate: ExtractedCandidate) -> str:
    if candidate.original_unit:
        return f"{candidate.original_value} {candidate.original_unit}"
    return candidate.original_value


def conflict_groups(
    candidates: list[ExtractedCandidate], schema: FieldSchema, location_prefix: str = ""
) -> list[ConflictGroup]:
    """One group per field whose candidates do not all agree pairwise."""
    by_field: dict[str, list[int]] = {}
    for i, candidate in enumerate(candidates):
        by_field.setdefault(candidate.field_key, []).append(i)
    fields = schema.by_key()
    groups: list[ConflictGroup] = []
    for key, indexes in by_field.items():
        if len(indexes) < 2:
            continue
        value_type = fields[key].value_type if key in fields else "text"
        agree = all(
            values_agree(candidates[i], candidates[j], value_type)
            for n, i in enumerate(indexes)
            for j in indexes[n + 1 :]
        )
        if agree:
            continue
        name = candidates[indexes[0]].display_name
        parts = [
            f"{shown_value(candidates[i])} ({location_prefix}{candidates[i].location.label()})"
            for i in indexes
        ]
        groups.append(
            ConflictGroup(field_key=key, candidate_indexes=indexes,
                          summary=f"{name}: " + " vs ".join(parts))
        )
    return groups
