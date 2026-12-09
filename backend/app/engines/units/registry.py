"""The one Pint registry (Decimal magnitudes), built once per config directory."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import pint

from app.engines.units.config import unit_table

PINT_VERSION: str = pint.__version__


@lru_cache(maxsize=8)
def _registry(config_dir: str) -> pint.UnitRegistry:
    registry = pint.UnitRegistry(non_int_type=Decimal, autoconvert_offset_to_baseunit=False)
    for definition in unit_table(Path(config_dir)).config.pint_definitions:
        registry.define(definition)
    return registry


def get_registry(config_dir: Path) -> pint.UnitRegistry:
    return _registry(str(Path(config_dir).resolve()))


def pint_convert(value: Decimal, from_pint: str, to_pint: str, config_dir: Path) -> Decimal:
    """Exact-as-possible Decimal conversion through Pint (offset units handled by Pint)."""
    registry = get_registry(config_dir)
    result = registry.Quantity(value, from_pint).to(to_pint).magnitude
    if not isinstance(result, Decimal):  # pragma: no cover - guard against float leaks
        raise TypeError(f"Pint returned {type(result).__name__}, expected Decimal")
    return result
