"""Pattern fallback (no AI): generic label regex for fields still missing."""

from __future__ import annotations

from decimal import Decimal

from tests.unit.extraction.helpers import by_key, one, run_text, run_xlsx

LINES = [
    "PUMP DATA SHEET",
    "The rated flow shall be 120 m3/h at rated head",
    "Seal flush plan to API 682 Plan 53B",
    "Hydrostatic test to 1.5 x MAWP",
    "Equipment tag P-101",
    "Pumps shall be suitable for continuous service.",
    "Liquid: Crude oil",
]


def test_fallback_reads_numbers_codes_and_expressions() -> None:
    result = run_text(LINES)
    assert result.llm_used is False
    assert "Rule-based extraction (no AI)" in " ".join(result.notes)
    flow = one(result, "rated_flow")
    assert flow.extraction_method == "pattern_fallback"
    assert flow.normalisation.normalised_value == Decimal(120)
    assert flow.confidence == Decimal("0.75") and "low_confidence" in flow.flags
    assert one(result, "seal_plan").text_value == "Plan 53B"
    assert one(result, "hydrotest_requirement").expression_multiplier == Decimal("1.5")


def test_fallback_text_fields_need_explicit_separator() -> None:
    result = run_text(LINES)
    assert one(result, "pumped_liquid").extraction_method == "pdf_text_line"  # the matcher
    assert by_key(result, "service_description") == []  # "continuous service." is no value
    assert by_key(result, "equipment_tag") == []  # no ':' after the label


def test_fallback_prefers_longest_label() -> None:
    result = run_text(["Casing design pressure 16 bar g and more"])
    dp = one(result, "design_pressure")
    assert dp.label_text == "Casing design pressure"
    assert by_key(result, "casing_split") == []


def test_fallback_locates_value_cell_in_xlsx_row() -> None:
    result = run_xlsx([["Note", "NPSH available is 6.5 m"]])
    npsh = one(result, "npsh_available")
    assert npsh.extraction_method == "pattern_fallback"
    assert npsh.location.cell == "B1"
    assert npsh.normalisation.normalised_value == Decimal("6.5")


def test_fallback_skips_values_it_cannot_read() -> None:
    result = run_text(["The rated flow is to be confirmed by the vendor"])
    assert by_key(result, "rated_flow") == []
