"""Unit normalisation with Pint (Decimal). Owner: build agent A1.

Entry points (signatures are a contract; services and other engines call these):
``normalise_quantity`` and ``convert``. Aliases, unit sets and ambiguous spellings live in
``config/units/aliases.yaml`` (DA-015); nothing here guesses a unit or a pressure basis.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.engines.schema import FieldDef
from app.engines.types import NormalisedQuantity, UnitPolicy
from app.engines.units import normalise as _normalise
from app.engines.units.config import UnitLookup, load_unit_config, unit_table
from app.engines.units.normalise import UnitConversionError
from app.engines.units.parsing import (
    NumberToken,
    canonical_number,
    find_numbers,
    parse_value,
    unit_after,
)
from app.engines.units.registry import PINT_VERSION, get_registry


def normalise_quantity(
    value_text: str, unit_text: str | None, field: FieldDef, policy: UnitPolicy, config_dir: Path
) -> NormalisedQuantity:
    """Parse ``value_text`` (verbatim) with ``unit_text`` (verbatim) for a quantity field and
    normalise to the field's unit-set canonical unit.
    Never guesses: ambiguous -> status ambiguous."""
    return _normalise.normalise_quantity(value_text, unit_text, field, policy, config_dir)


def convert(value: Decimal, from_unit: str, to_unit: str, config_dir: Path) -> Decimal:
    """Convert between unit strings known to the alias config (pressure: same basis only)."""
    return _normalise.convert(value, from_unit, to_unit, config_dir)


def lookup_unit(text: str, config_dir: Path) -> UnitLookup:
    """Classify a unit spelling: known unit, known-ambiguous spelling, or unknown."""
    return unit_table(config_dir).lookup(text)


__all__ = [
    "PINT_VERSION",
    "NumberToken",
    "UnitConversionError",
    "UnitLookup",
    "canonical_number",
    "convert",
    "display_unit",
    "find_numbers",
    "format_display",
    "get_registry",
    "load_unit_config",
    "lookup_unit",
    "normalise_quantity",
    "parse_value",
    "unit_after",
    "unit_table",
]

# Display formatting lives in app.engines.formatting (shared); re-exported here for convenience.
from app.engines.formatting import display_unit, format_display  # noqa: E402,F401
