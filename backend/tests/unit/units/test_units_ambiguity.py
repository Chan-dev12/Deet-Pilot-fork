"""Ambiguous / incompatible / unknown units are never converted (P3, P5, DA-015)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.engines.schema import default_field_schema
from app.engines.types import UnitPolicy
from app.engines.units import UnitConversionError, convert, lookup_unit, normalise_quantity
from app.engines.units.parsing import find_numbers

CONFIG = Path(__file__).resolve().parents[3] / "config"
SCHEMA = default_field_schema(str(CONFIG))
NONE = UnitPolicy()


def _norm(value: str, unit: str | None, key: str, policy: UnitPolicy = NONE):
    return normalise_quantity(value, unit, SCHEMA.field(key), policy, CONFIG)


@pytest.mark.parametrize("unit", ["gpm", "GPM"])
def test_bare_gpm_is_ambiguous(unit: str) -> None:
    nq = _norm("528", unit, "rated_flow")
    assert nq.status == "ambiguous"
    assert nq.normalised_value is None and nq.conversion is None
    assert "gpm" in (nq.note or "")
    assert nq.value == Decimal(528)


@pytest.mark.parametrize("unit", ["HP", "hp", "bhp"])
def test_bare_hp_without_policy_is_ambiguous(unit: str) -> None:
    nq = _norm("30", unit, "motor_rated_power")
    assert nq.status == "ambiguous" and nq.normalised_value is None


@pytest.mark.parametrize(
    ("policy", "expected"),
    [("mechanical", "22.3709961475"), ("electrical", "22.38"), ("metric", "22.0649625")],
)
def test_hp_policy_choices(policy: str, expected: str) -> None:
    nq = _norm("30", "HP", "motor_rated_power", UnitPolicy(hp_means=policy))
    assert nq.status == "ok"
    assert nq.normalised_value.quantize(Decimal(expected)) == Decimal(expected)


def test_pressure_without_basis_on_gauge_field() -> None:
    nq = _norm("16 bar", None, "design_pressure")
    assert nq.status == "ambiguous"
    assert nq.pressure_basis == "unspecified"
    assert nq.normalised_value is None


def test_pressure_basis_mismatch_is_incompatible() -> None:
    nq = _norm("16 psia", None, "design_pressure")
    assert nq.status == "incompatible"
    assert "basis mismatch" in (nq.note or "")
    assert nq.normalised_value is None


def test_absolute_field_accepts_absolute_unit() -> None:
    nq = _norm("0.5", "bar a", "vapour_pressure")
    assert (nq.status, nq.pressure_basis) == ("ok", "absolute")


def test_differential_field_accepts_bare_bar() -> None:
    nq = _norm("3.5", "bar", "differential_pressure")
    assert (nq.status, nq.pressure_basis, nq.normalised_value) == (
        "ok", "differential", Decimal("3.5")
    )


def test_wrong_dimension_is_incompatible() -> None:
    nq = _norm("10", "m", "rated_flow")
    assert nq.status == "incompatible" and nq.normalised_value is None


def test_unknown_unit() -> None:
    nq = _norm("85 furlongs", None, "npsh_available")
    assert nq.status == "unknown_unit" and nq.original_unit == "furlongs"


def test_missing_unit_on_dimensional_quantity() -> None:
    nq = _norm("85", None, "npsh_available")
    assert nq.status == "ambiguous" and nq.note == "unit missing"
    assert nq.original_unit is None


@pytest.mark.parametrize("text", ["see note 3", "TBA", "-"])
def test_not_numeric(text: str) -> None:
    nq = _norm(text, "m", "npsh_available")
    assert nq.status == "not_numeric" and nq.value is None


def test_decimal_comma_is_ambiguous_number_format() -> None:
    nq = _norm("1,5", "m", "npsh_available")
    assert nq.status == "not_numeric"
    assert nq.note == "ambiguous number format"


def test_number_regex_is_boundary_aware() -> None:
    assert [t.text for t in find_numbers("P-101 IP55 Plan 53B 120 m3/h")] == ["120"]
    assert [t.text for t in find_numbers("100-120")] == ["100"]
    assert [t.text for t in find_numbers("1,234.5 and 7")] == ["1,234.5", "7"]
    assert find_numbers("1,5") == []


def test_lookup_kinds() -> None:
    assert lookup_unit("m3/h", CONFIG).kind == "unit"
    assert lookup_unit("M3/H", CONFIG).kind == "unit"  # case-insensitive where unambiguous
    assert lookup_unit("gpm", CONFIG).kind == "ambiguous"
    assert lookup_unit("c", CONFIG).kind == "unknown"  # one-letter spellings are exact only
    assert lookup_unit("(USgpm)", CONFIG).entry.name == "USgpm"


@pytest.mark.parametrize(
    ("src", "dst"),
    [("bar g", "psia"), ("bar", "psig"), ("gpm", "m3/h"), ("HP", "kW"), ("m", "kW"), ("xyz", "m")],
)
def test_convert_refuses(src: str, dst: str) -> None:
    with pytest.raises(UnitConversionError):
        convert(Decimal(1), src, dst, CONFIG)
