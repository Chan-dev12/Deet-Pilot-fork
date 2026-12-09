"""Regression tests for the MVP code-review findings R1-R4 (see product-roadmap.md).

R1  material check: an unlisted grade next to the required one must not give COMPLIANT.
R2  hydrotest: a stated factor must not win over a contradicting test pressure / MAWP ratio.
R3  numeric, code, material and hydrotest checks: disagreeing offer values give UNCLEAR.
R4  numeric_equal: the D27 stated-precision guard ("40 hp" vs 30 kW).
"""

from __future__ import annotations

from app.engines import clarifications
from app.engines.compliance.config import load_compliance_config
from app.engines.compliance.textual import unlisted_grades
from tests.unit.compliance.p101_offers import (
    CONFIG_DIR,
    cand,
    casing,
    flow,
    motor,
    qty,
    requirements,
    seal,
)
from tests.unit.compliance.test_compliance_methods import evaluate, hydro_pressure, mawp


def stated_factor(factor: str, line: int = 4):
    text = f"{factor} × MAWP"
    return cand("hydrotest_requirement", text, f"Hydrotest: {text}", line, text_value=text,
                multiplier=factor)


def clarification(item) -> str:
    return clarifications.generate(item, requirements(), CONFIG_DIR).text


# --- R1: unlisted grades ------------------------------------------------------------------------


def test_r1_unlisted_grade_next_to_required_grade_is_unclear() -> None:
    item = evaluate([casing("A216 WCC, impeller WCB")])["casing_material"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "unlisted_grade"
    assert item.checks[0].details["unlisted_grade"] == "A216 WCC"
    assert "not in the configured grade list" in item.explanation
    assert clarification(item) == "Please state the casing material and grade offered."


def test_r1_bare_unlisted_grade_is_unclear() -> None:
    item = evaluate([casing("Casing WCC; impeller WCB")])["casing_material"]
    assert item.classification == "unclear"
    assert item.checks[0].details["unlisted_grade"] == "WCC"


def test_r1_listed_spellings_of_the_required_grade_stay_compliant() -> None:
    for text in ("ASTM A216 Gr. WCB", "ASTM A216 Gr.WCB", "A216 Gr WCB", "A216-WCB", "WCB",
                 "ASTM A216 WCB (casing)"):
        item = evaluate([casing(text)])["casing_material"]
        assert item.classification == "compliant", text


def test_r1_unlisted_grades_helper() -> None:
    materials = load_compliance_config(CONFIG_DIR).materials
    assert unlisted_grades("ASTM A216 Gr. WCB", materials) == []
    assert unlisted_grades("A216 WCB / A351 CF3M", materials) == ["A351 CF3M"]
    assert unlisted_grades("CD4MCuN impeller", materials) == ["CD4MCuN"]
    # Ordinary words and other designations are not grades.
    assert unlisted_grades("Casing material per datasheet, IP55 motor, Plan 53B", materials) == []


# --- R2: stated factor vs computed ratio --------------------------------------------------------


def test_r2_stated_factor_contradicted_by_pressure_ratio_is_unclear() -> None:
    item = evaluate([stated_factor("1.5"), hydro_pressure("50"), mawp("40")])["hydrotest"]
    assert item.classification == "unclear"
    check = item.checks[0]
    assert check.details["reason"] == "factor_ratio_conflict"
    assert check.details["ratio"] == "1.25"
    assert item.offered_display == "1.5 × MAWP; 50 bar g (1.25 × casing MAWP)"
    assert "the two statements disagree" in item.explanation
    assert len(item.evidence) == 3  # the factor, the test pressure and the MAWP
    assert clarification(item) == (
        "The offered hydrotest factor and test pressure disagree "
        "(1.5 × MAWP; 50 bar g (1.25 × casing MAWP)). "
        "Please confirm the hydrotest pressure and the casing MAWP in bar g."
    )


def test_r2_stated_factor_and_agreeing_ratio_stay_decided() -> None:
    ok = evaluate([stated_factor("1.5"), hydro_pressure("60"), mawp("40")])["hydrotest"]
    assert ok.classification == "compliant"
    assert ok.checks[0].details["ratio"] == "1.50"
    low = evaluate([stated_factor("1.3"), hydro_pressure("52"), mawp("40")])["hydrotest"]
    assert low.classification == "deviating"


def test_r2_stated_factor_still_decides_when_ratio_cannot_be_computed() -> None:
    item = evaluate([stated_factor("1.5"), hydro_pressure("60")])["hydrotest"]  # no MAWP
    assert item.classification == "compliant"
    assert "ratio" not in item.checks[0].details


# --- R3: disagreeing values ---------------------------------------------------------------------


def test_r3_two_different_flows_are_unclear() -> None:
    item = evaluate([flow("120", "m³/h", "120"), flow("110", "m³/h", "110", line=8)])["rated_flow"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "multiple_values"
    assert item.offered_display == "120 m³/h / 110 m³/h"
    assert len(item.evidence) == 2
    assert clarification(item) == (
        "The offer states different values for the rated flow (120 m³/h / 110 m³/h). "
        "Please confirm which one applies; the requirement is 120 m³/h."
    )


def test_r3_same_flow_in_two_units_is_not_a_disagreement() -> None:
    same = flow("120", "m³/h", "120", line=8, quote="Duty point: 120 m³/h")
    item = evaluate([flow("120", "m³/h", "120"), same])["rated_flow"]
    assert item.classification == "compliant"


def test_r3_multiple_values_flag_is_unclear() -> None:
    flagged = flow("115", "m³/h", "115", quote="Rated flow: 115 / 120 m³/h")
    flagged = flagged.model_copy(update={"flags": ["multiple_values"]})
    item = evaluate([flagged])["rated_flow"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "multiple_values"


def test_r3_two_different_seal_plans_are_unclear() -> None:
    item = evaluate([seal("Plan 53B"), seal("Plan 53A", line=9)])["seal_plan"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "multiple_values"
    assert item.offered_display == "Plan 53B / Plan 53A"


def test_r3_same_seal_plan_twice_is_compliant() -> None:
    item = evaluate([seal("Plan 53B"), seal("Plan 53B", line=9)])["seal_plan"]
    assert item.classification == "compliant"


def test_r3_two_different_casing_grades_are_unclear() -> None:
    item = evaluate([casing("ASTM A216 Gr. WCB"), casing("CF8M", line=10)])["casing_material"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "multiple_values"


def test_r3_disagreeing_hydrotest_values_are_unclear() -> None:
    factors = evaluate([stated_factor("1.5"), stated_factor("1.3", line=7)])["hydrotest"]
    assert factors.classification == "unclear"
    assert factors.checks[0].details["reason"] == "multiple_values"
    pressures = evaluate([hydro_pressure("60"), hydro_pressure("55", line=7), mawp("40")])
    assert pressures["hydrotest"].classification == "unclear"
    mawps = evaluate([hydro_pressure("60"), mawp("40"), mawp("45", line=9)])
    assert mawps["hydrotest"].classification == "unclear"


def test_r3_motor_power_disagreement_makes_the_item_unclear() -> None:
    extra = cand("motor_rated_power", "37", "Motor output: 37 kW", 9, unit="kW",
                 norm=qty("37", "kW", "37", "kW"))
    item = evaluate([*motor("30", "IP55"), extra])["motor"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "multiple_values"


# --- R4: numeric_equal precision guard ----------------------------------------------------------


def _motor_hp(hp: str, kw: str):
    norm = qty(hp, "hp", kw, "kW", factor_text="1 hp = 0.745699872 kW")
    power = cand("motor_rated_power", hp, f"Motor: {hp} hp, IP55", 5, unit="hp", norm=norm)
    ip = cand("motor_enclosure_ip", "IP55", f"Motor: {hp} hp, IP55", 5, text_value="IP55")
    return [power, ip]


def test_r4_40_hp_against_30_kw_is_unclear_not_deviating() -> None:
    item = evaluate(_motor_hp("40", "29.82799488"))["motor"]
    check = item.checks[0]
    assert check.classification == "unclear"
    assert check.details["reason"] == "conversion_precision"
    assert "within conversion precision" in check.explanation


def test_r4_clear_difference_in_another_unit_is_still_deviating() -> None:
    item = evaluate(_motor_hp("50", "37.2849936"))["motor"]
    assert item.checks[0].classification == "deviating"


def test_r4_same_unit_difference_is_not_softened() -> None:
    item = evaluate(motor("31", "IP55"))["motor"]
    assert item.checks[0].classification == "deviating"

