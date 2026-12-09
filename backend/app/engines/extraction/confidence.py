"""Deterministic confidence factor model (D7, DA-006). The only place a confidence is computed."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.engines.extraction.config import ConfidenceConfig
from app.engines.types import NormalisedQuantity

_Q = Decimal("0.01")


def _unit_key(normalisation: NormalisedQuantity, flags: list[str]) -> str:
    if normalisation.status == "ambiguous" and "unit_missing" in flags:
        return "missing"
    return normalisation.status


def score(
    method: str, value_type: str, normalisation: NormalisedQuantity | None, flags: list[str],
    config: ConfidenceConfig,
) -> tuple[Decimal, dict[str, Decimal], list[str]]:
    """(confidence, factors, extra flags). confidence = product of factors, 0.01 ROUND_HALF_UP."""
    if method not in config.method_base:
        raise ValueError(f"no confidence base configured for method {method!r}")
    factors: dict[str, Decimal] = {"method_base": config.method_base[method]}
    if value_type == "quantity" and normalisation is not None:
        factors["unit_status"] = config.unit_status[_unit_key(normalisation, flags)]
    if value_type in ("designation", "expression"):
        not_recognised = {"designation_not_recognised", "expression_not_recognised"} & set(flags)
        factors["value_recognised"] = config.value_not_recognised if not_recognised else Decimal(1)
    factors["multiple_values"] = (
        config.multiple_values if "multiple_values" in flags else Decimal(1)
    )
    product = Decimal(1)
    for factor in factors.values():
        product *= factor
    confidence = product.quantize(_Q, rounding=ROUND_HALF_UP)
    extra = ["low_confidence"] if confidence < config.low_confidence_threshold else []
    return confidence, factors, extra
