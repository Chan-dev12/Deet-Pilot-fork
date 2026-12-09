"""detect_conflicts across documents (DA-008: stated-precision intervals must overlap)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.engines.extraction import detect_conflicts
from app.engines.extraction.config import confidence_config
from app.engines.extraction.values import build_candidate
from app.engines.schema import default_field_schema
from app.engines.types import ExtractedCandidate, SourceLocation, UnitPolicy

CONFIG = Path(__file__).resolve().parents[3] / "config"
SCHEMA = default_field_schema(str(CONFIG))


def _cand(key: str, value: str, unit: str | None, cell: str) -> ExtractedCandidate:
    return build_candidate(
        SCHEMA.field(key), method="excel_cell", value_text=value, unit_text=unit, unit_hint=None,
        quote=value, label_text=None,
        location=SourceLocation(kind="excel_cell", sheet="S", cell=cell),
        policy=UnitPolicy(), config_dir=CONFIG, confidence=confidence_config(CONFIG),
    )


def test_usgpm_and_rounded_m3h_agree() -> None:
    a = _cand("rated_flow", "528", "USgpm", "B1")
    b = _cand("rated_flow", "120", "m³/h", "B2")
    assert detect_conflicts([a, b], SCHEMA) == []


def test_flow_disagreement() -> None:
    a = _cand("rated_flow", "120", "m³/h", "B1")
    b = _cand("rated_flow", "125", "m³/h", "B2")
    groups = detect_conflicts([a, b], SCHEMA)
    assert len(groups) == 1 and groups[0].candidate_indexes == [0, 1]


def test_stated_precision_matters() -> None:
    a = _cand("rated_flow", "120.0", "m³/h", "B1")  # 119.95 .. 120.05
    b = _cand("rated_flow", "120.4", "m³/h", "B2")  # 120.35 .. 120.45
    assert len(detect_conflicts([a, b], SCHEMA)) == 1
    c = _cand("rated_flow", "120", "m³/h", "B3")  # 119.5 .. 120.5
    assert detect_conflicts([a, c], SCHEMA) == []


def test_pressure_conflict_summary() -> None:
    a = _cand("design_pressure", "16", "bar g", "C30")
    b = _cand("design_pressure", "18", "bar g", "C31")
    groups = detect_conflicts([a, b], SCHEMA)
    assert groups[0].summary == "Design pressure (casing): 16 bar g (S!C30) vs 18 bar g (S!C31)"


def test_gauge_vs_psig_agree_after_conversion() -> None:
    a = _cand("design_pressure", "16", "bar g", "C30")  # 15.5 .. 16.5 bar
    b = _cand("design_pressure", "232", "psig", "C31")  # 15.96 .. 16.03 bar
    assert detect_conflicts([a, b], SCHEMA) == []


def test_temperature_uses_factor_only() -> None:
    a = _cand("design_temperature", "40", "°C", "A1")
    b = _cand("design_temperature", "104", "°F", "A2")
    assert detect_conflicts([a, b], SCHEMA) == []
    c = _cand("design_temperature", "106", "°F", "A3")  # 41.11 +/- 0.28 °C
    assert len(detect_conflicts([a, c], SCHEMA)) == 1


def test_unnormalised_quantities_compare_by_original_text() -> None:
    a = _cand("rated_flow", "528", "gpm", "B1")
    b = _cand("rated_flow", "528", "gpm", "B2")
    c = _cand("rated_flow", "120", "m³/h", "B3")
    assert detect_conflicts([a, b], SCHEMA) == []
    assert len(detect_conflicts([a, c], SCHEMA)) == 1


def test_text_and_designation_compare_canonically() -> None:
    a = _cand("casing_split", "Radially  split", None, "B1")
    b = _cand("casing_split", "radially split", None, "B2")
    assert detect_conflicts([a, b], SCHEMA) == []
    c = _cand("seal_plan", "API Plan 53B", None, "B3")
    d = _cand("seal_plan", "plan 53b", None, "B4")
    e = _cand("seal_plan", "Plan 53A", None, "B5")
    assert detect_conflicts([c, d], SCHEMA) == []
    assert detect_conflicts([c, e], SCHEMA)[0].field_key == "seal_plan"


def test_expression_compares_multiplier() -> None:
    a = _cand("hydrotest_requirement", "1.5 × MAWP", None, "B1")
    b = _cand("hydrotest_requirement", "1.50 x casing MAWP", None, "B2")
    assert a.expression_multiplier == Decimal("1.5")
    assert detect_conflicts([a, b], SCHEMA) == []
