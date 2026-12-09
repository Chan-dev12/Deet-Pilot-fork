"""Decimal helpers and display formatting shared by every engine (pure)."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal

STORE_CONTEXT = Context(prec=12, rounding=ROUND_HALF_EVEN)

BASIS_SUFFIX = {"gauge": " g", "absolute": " a"}


def to_store(value: Decimal) -> Decimal:
    """Normalised values are stored at 12 significant digits, ROUND_HALF_EVEN (D4)."""
    return STORE_CONTEXT.plus(value)


def round_half_up(value: Decimal, decimals: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def plain(value: Decimal) -> str:
    """Decimal -> plain string without exponent or trailing zeros ('120', '119.921845317')."""
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def display_unit(unit: str | None, pressure_basis: str | None = None) -> str | None:
    """Canonical unit plus pressure basis marker: ('bar', 'gauge') -> 'bar g'."""
    if unit is None:
        return None
    return unit + BASIS_SUFFIX.get(pressure_basis or "", "")


def format_number(value: Decimal, precision: int | None) -> str:
    if precision is None:
        return plain(value)
    return format(round_half_up(value, precision), "f")


def format_display(value: Decimal, unit: str | None, precision: int | None) -> str:
    """(Decimal('119.921845317'), 'm³/h', 0) -> '120 m³/h' (ROUND_HALF_UP)."""
    number = format_number(value, precision)
    return f"{number} {unit}" if unit else number


def percent(value: Decimal, decimals: int) -> str:
    return format(round_half_up(value, decimals), "f")
