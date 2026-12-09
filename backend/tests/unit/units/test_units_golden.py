"""Golden conversions (hand-computed; exact Decimal compare at the stated digits)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.engines.schema import default_field_schema
from app.engines.types import UnitPolicy
from app.engines.units import convert, normalise_quantity

CONFIG = Path(__file__).resolve().parents[3] / "config"
SCHEMA = default_field_schema(str(CONFIG))


def _at(value: Decimal, expected: str) -> Decimal:
    """Round ``value`` to the decimals written in ``expected`` (HALF_UP) for an exact compare."""
    return value.quantize(Decimal(expected))


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [("528", "USgpm", "119.921845317"), ("530", "USgpm", "120.376094731")],
)
def test_usgpm_to_m3h(text: str, unit: str, expected: str) -> None:
    nq = normalise_quantity(text, unit, SCHEMA.field("rated_flow"), UnitPolicy(), CONFIG)
    assert nq.status == "ok"
    assert nq.normalised_value == Decimal(expected)
    assert nq.normalised_unit == "m³/h"
    assert nq.conversion is not None
    assert nq.conversion.factor_text == "1 USgpm = 0.22712470704 m³/h"
    assert nq.conversion.method == "pint_factor"
    assert nq.conversion.pint_version
    assert nq.original_value == text and nq.original_unit == unit
    assert nq.stated_decimals == 0


@pytest.mark.parametrize(
    ("value", "src", "dst", "expected"),
    [
        ("10", "bar g", "psig", "145.037737730"),
        ("40", "°C", "°F", "104"),
        ("100", "°C", "°F", "212"),
        ("30", "kW", "hp(mech)", "40.2306627"),
        ("2", "in", "mm", "50.8"),
        ("85", "m", "ft", "278.871391"),
        ("528", "US gpm", "m3/h", "119.921845317"),
        ("1", "cP", "mPa.s", "1"),
        ("1", "kg/cm2 g", "bar g", "0.980665"),
        ("1", "UKgpm", "l/min", "4.54609"),
    ],
)
def test_convert_golden(value: str, src: str, dst: str, expected: str) -> None:
    assert _at(convert(Decimal(value), src, dst, CONFIG), expected) == Decimal(expected)


def test_convert_returns_12_significant_digits() -> None:
    assert convert(Decimal("10"), "bar g", "psig", CONFIG) == Decimal("145.037737730")


def test_temperature_offset_record() -> None:
    nq = normalise_quantity("104", "°F", SCHEMA.field("design_temperature"), UnitPolicy(), CONFIG)
    assert nq.status == "ok"
    assert nq.normalised_value == Decimal("40")
    assert nq.conversion is not None and nq.conversion.method == "pint_offset"
    assert nq.conversion.factor_text.startswith("Δ1 °F = 0.555555555556 °C")


def test_hp_with_mechanical_policy() -> None:
    field = SCHEMA.field("motor_rated_power")
    policy = UnitPolicy(hp_means="mechanical")
    nq = normalise_quantity("40.2306627", "HP", field, policy, CONFIG)
    assert nq.status == "ok"
    assert _at(nq.normalised_value, "30.00000") == Decimal("30.00000")
    assert "hp_means=mechanical" in (nq.note or "")


def test_identity_and_split_unit() -> None:
    nq = normalise_quantity(
        "120 m³/h approx.", None, SCHEMA.field("rated_flow"), UnitPolicy(), CONFIG
    )
    assert nq.status == "ok"
    assert (nq.value, nq.normalised_value, nq.original_unit) == (Decimal(120), Decimal(120), "m³/h")
    assert nq.conversion is not None and nq.conversion.method == "identity"


def test_stated_decimals_and_thousands() -> None:
    nq = normalise_quantity(
        "1,234.50 l/min", None, SCHEMA.field("rated_flow"), UnitPolicy(), CONFIG
    )
    assert nq.status == "ok"
    assert nq.value == Decimal("1234.50") and nq.stated_decimals == 2
    assert nq.original_value == "1,234.50"
    assert nq.normalised_value == Decimal("74.07")


def test_gauge_pressure_ok_keeps_basis_separately() -> None:
    nq = normalise_quantity("16", "barg", SCHEMA.field("design_pressure"), UnitPolicy(), CONFIG)
    assert (nq.status, nq.normalised_unit, nq.pressure_basis) == ("ok", "bar", "gauge")
    psig = normalise_quantity("232", "psig", SCHEMA.field("design_pressure"), UnitPolicy(), CONFIG)
    assert psig.status == "ok" and psig.conversion is not None
    assert psig.conversion.factor_text == "1 psig = 0.0689475729317 bar g"


def test_glued_unit_and_percent_and_speed() -> None:
    power = normalise_quantity(
        "30kW", None, SCHEMA.field("motor_rated_power"), UnitPolicy(), CONFIG
    )
    assert (power.status, power.normalised_value) == ("ok", Decimal(30))
    eff = normalise_quantity("78%", None, SCHEMA.field("efficiency_rated"), UnitPolicy(), CONFIG)
    assert (eff.status, eff.normalised_unit) == ("ok", "%")
    speed = normalise_quantity(
        "2950 1/min", None, SCHEMA.field("rated_speed"), UnitPolicy(), CONFIG
    )
    assert (speed.status, speed.normalised_value, speed.normalised_unit) == (
        "ok", Decimal(2950), "rpm"
    )


def test_dimensionless_value_only() -> None:
    nq = normalise_quantity("0.98", None, SCHEMA.field("specific_gravity"), UnitPolicy(), CONFIG)
    assert (nq.status, nq.normalised_value, nq.normalised_unit) == ("ok", Decimal("0.98"), None)
    assert nq.stated_decimals == 2
