"""Deterministic matcher on xlsx, pdf tables and pdf text lines."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.unit.extraction.helpers import by_key, one, run_pdf, run_text, run_xlsx


def test_xlsx_label_value_unit_cells() -> None:
    result = run_xlsx([["Rated flow", 528, "USgpm"], ["Equipment tag", "P-101"]])
    flow = one(result, "rated_flow")
    assert flow.extraction_method == "excel_cell"
    assert (flow.original_value, flow.original_unit) == ("528", "USgpm")
    assert flow.normalisation.normalised_value == Decimal("119.921845317")
    assert flow.location.label() == "PDS!B1"  # the VALUE cell
    assert flow.quote == "Rated flow | 528 | USgpm"
    assert flow.label_text == "Rated flow"
    assert flow.confidence == Decimal("0.97") and flow.flags == []
    assert one(result, "equipment_tag").text_value == "P-101"


@pytest.mark.parametrize(
    ("row", "unit"),
    [
        (["Rated flow (USgpm)", 528], "USgpm"),  # unit hint in the label
        (["Rated capacity, m3/h", 120], "m3/h"),  # second synonym, comma unit hint
        (["Rated flow", "m³/h", 120], "m³/h"),  # unit cell before the value
        (["Rated flow:", "120 m³/h"], "m³/h"),  # unit inside the value cell
    ],
)
def test_xlsx_unit_sources(row: list[object], unit: str) -> None:
    flow = one(run_xlsx([row]), "rated_flow")
    assert flow.original_unit == unit
    assert flow.normalisation.status == "ok"


def test_label_must_match_exactly_casing_design_is_not_casing_material() -> None:
    result = run_xlsx(
        [["Casing design:", "radially split"], ["Casing design pressure", 16, "bar g"]]
    )
    assert by_key(result, "casing_material") == []
    assert one(result, "casing_split").text_value == "radially split"
    dp = one(result, "design_pressure")
    assert (dp.normalisation.normalised_value, dp.normalisation.pressure_basis) == (
        Decimal(16), "gauge"
    )


def test_text_line_casing_design_and_longest_label() -> None:
    result = run_text(["Casing design: radially split", "Casing design pressure: 16 bar g"])
    assert by_key(result, "casing_material") == []
    assert one(result, "casing_split").text_value == "radially split"
    assert one(result, "design_pressure").original_value == "16"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Seal plan: API Plan 53A", "Plan 53A"),
        ("API 682 seal plan: API 682 Plan 53B", "Plan 53B"),
        ("Seal plan: Plan 11/53B", "Plan 11/53B"),
        ("Seal plan: plan 11 + plan 53b", "Plan 11/53B"),
    ],
)
def test_seal_plan_designation(line: str, expected: str) -> None:
    seal = one(run_text([line]), "seal_plan")
    assert seal.text_value == expected
    assert seal.extraction_method == "pdf_text_line"


def test_api_682_is_never_plan_68() -> None:
    seal = one(run_xlsx([["Seal plan", "API 682 Plan 53B"]]), "seal_plan")
    assert seal.text_value == "Plan 53B"


def test_designation_from_label_and_value_cells() -> None:
    seal = one(run_xlsx([["Seal plan", "53B"]]), "seal_plan")
    assert seal.text_value == "Plan 53B"


def test_designation_not_recognised() -> None:
    seal = one(run_text(["Seal plan: as per vendor standard"]), "seal_plan")
    assert seal.text_value is None
    assert "designation_not_recognised" in seal.flags
    assert seal.confidence == Decimal("0.54") and "low_confidence" in seal.flags


def test_hydrotest_expression() -> None:
    hydro = one(run_text(["Hydrostatic test: 1.5 × MAWP"]), "hydrotest_requirement")
    assert hydro.expression_multiplier == Decimal("1.5")
    assert hydro.text_value == "1.5 × MAWP"
    bad = one(run_text(["Hydrotest: per code"]), "hydrotest_requirement")
    assert bad.text_value is None and "expression_not_recognised" in bad.flags


def test_rated_flow_with_trailing_words() -> None:
    flow = one(run_text(["Rated flow: 115 m³/h at rated head"]), "rated_flow")
    assert (flow.original_value, flow.original_unit) == ("115", "m³/h")
    assert flow.normalisation.normalised_value == Decimal(115)
    assert "multiple_values" not in flow.flags


@pytest.mark.parametrize("value", ["100-120 m³/h", "120 m³/h (528 USgpm)"])
def test_multiple_values_flag(value: str) -> None:
    flow = one(run_text([f"Rated flow: {value}"]), "rated_flow")
    assert "multiple_values" in flow.flags
    assert flow.confidence_factors["multiple_values"] == Decimal("0.7")


def test_quantity_flags() -> None:
    result = run_xlsx(
        [["Rated flow", 528, "gpm"], ["Design pressure", "16 bar"], ["NPSH available", 6],
         ["Suction pressure", "see note"]]
    )
    assert "ambiguous_unit" in one(result, "rated_flow").flags
    dp = one(result, "design_pressure")
    assert "ambiguous_unit" in dp.flags and "ambiguous_pressure_basis" in dp.flags
    assert "unit_missing" in one(result, "npsh_available").flags
    suction = one(result, "suction_pressure_rated")
    assert "not_numeric" in suction.flags and suction.original_value == "see note"


def test_pdf_table_and_text_lines() -> None:
    result = run_pdf(
        ["Seal plan: API Plan 53A", "Hydrostatic test: 1.5 x MAWP"],
        table=[["Rated flow", "115", "m3/h"], ["Casing design", "radially split", ""]],
    )
    flow = one(result, "rated_flow")
    assert flow.extraction_method == "pdf_table_cell"
    assert flow.location.label() == "p.1 table 1 r1 c2"
    assert flow.normalisation.normalised_value == Decimal(115)
    assert one(result, "seal_plan").text_value == "Plan 53A"
    assert one(result, "hydrotest_requirement").expression_multiplier == Decimal("1.5")
    assert by_key(result, "casing_material") == []
    assert one(result, "casing_split").extraction_method == "pdf_table_cell"


def test_role_filters_fields() -> None:
    rows = [["Service", "Crude transfer"], ["Rated speed", 2950, "rpm"]]
    pds = run_xlsx(rows, role="pds")
    assert by_key(pds, "rated_speed") == [] and one(pds, "service_description")
    offer = run_xlsx(rows, role="vendor_offer")
    assert by_key(offer, "service_description") == [] and one(offer, "rated_speed")


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [(24, "bar g", "hydrotest_pressure"), ("1.5 × MAWP", None, "hydrotest_requirement")],
)
def test_shared_label_picks_the_field_that_reads_cleanly(value, unit, expected) -> None:
    row = ["Hydrostatic test pressure", value] + ([unit] if unit else [])
    result = run_xlsx([row], role="vendor_offer")
    assert [c.field_key for c in result.candidates] == [expected]


def test_missing_required_and_duplicates() -> None:
    result = run_xlsx(
        [["Rated flow", 120, "m³/h"], ["Rated capacity", 528, "USgpm"],
         ["Design pressure", 16, "bar g"], ["Casing design pressure", 18, "bar g"]]
    )
    assert "rated_flow" not in result.missing_required
    assert "equipment_tag" in result.missing_required
    assert "rated_speed" not in result.missing_required  # vendor-only field
    assert len(by_key(result, "rated_flow")) == 2
    assert [g.field_key for g in result.conflicts] == ["design_pressure"]
    assert result.conflicts[0].summary == (
        "Design pressure (casing): 16 bar g (PDS!B3) vs 18 bar g (PDS!B4)"
    )
    assert result.llm_used is False


def test_unit_cell_of_wrong_kind_is_incompatible() -> None:
    visc = one(run_xlsx([["Viscosity", 5, "cSt"]]), "viscosity_dynamic")
    assert visc.original_unit == "cSt"
    assert visc.normalisation.status == "incompatible" and "incompatible_unit" in visc.flags


def test_unknown_unit_cell_is_reported_not_dropped() -> None:
    flow = one(run_xlsx([["Rated flow", 120, "Nm3/h"]]), "rated_flow")
    assert flow.original_unit == "Nm3/h"
    assert flow.normalisation.status == "unknown_unit" and "unknown_unit" in flow.flags
