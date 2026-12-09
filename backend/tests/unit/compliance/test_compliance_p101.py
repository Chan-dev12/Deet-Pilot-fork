"""P-101 worked example: evaluate_offer + clarifications + TBE for vendors A-D (decision log §5)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.engines import clarifications, compliance, tbe
from app.engines.types import ItemOutcome, TbeItemInput
from tests.unit.compliance.p101_offers import (
    CONFIG_DIR,
    DOC,
    GENERAL_ROWS,
    content,
    requirements,
    schema,
    vendor_a,
    vendor_b,
    vendor_c,
    vendor_d,
)

C, D, U, M = "compliant", "deviating", "unclear", "missing"


def run(candidates) -> list[ItemOutcome]:
    return compliance.evaluate_offer(
        requirements(),
        candidates,
        content(candidates, GENERAL_ROWS),
        DOC,
        schema(),
        CONFIG_DIR,
        None,
    )


def clar(items: list[ItemOutcome]) -> list[str]:
    return [clarifications.generate(i, requirements(), CONFIG_DIR).text for i in items]


def total(items: list[ItemOutcome]) -> Decimal | None:
    inputs = [
        TbeItemInput(item_key=i.item_key, classification=i.classification,
                     severity=i.proposed_severity)
        for i in items
    ]
    return tbe.score(inputs, tbe.load_default_config(CONFIG_DIR)).total


def test_vendor_a_matches_deck() -> None:
    items = run(vendor_a())
    assert [i.item_key for i in items] == [
        "rated_flow", "seal_plan", "casing_material", "hydrotest", "motor"
    ]
    assert [i.title for i in items] == [
        "Rated flow", "Mechanical seal", "Casing material", "Hydrotest", "Motor"
    ]
    assert [i.classification for i in items] == [D, D, M, U, C]
    assert clar(items) == [
        "Please confirm 120 m³/h at rated head or submit a revised performance curve.",
        "Please confirm Plan 53B can be supplied, or justify Plan 53A.",
        "Please state the casing material and grade offered.",
        "Please state the hydrotest pressure in bar g.",
        "No clarification needed.",
    ]
    flow, seal, casing, hydro, motor = items
    assert flow.explanation == "Vendor flow is 4.17% below the required rated flow"
    assert flow.rule_text == "Rule: offered ≥ required (4.2% short)"
    assert (flow.required_display, flow.offered_display) == ("120 m³/h", "115 m³/h")
    assert flow.method == "deterministic"
    assert flow.proposed_severity == "major"
    assert flow.evidence[0].quote == "Rated flow at rated head: 115 m³/h"
    assert flow.evidence[0].document_name == DOC
    assert seal.explanation == "Offered Plan 53A differs from required Plan 53B"
    assert (seal.required_display, seal.offered_display) == ("Plan 53B", "Plan 53A")
    assert casing.explanation == "No evidence found in the offer"
    assert (casing.required_display, casing.offered_display) == (
        "ASTM A216 Gr. WCB", "Not stated"
    )
    assert casing.evidence == [] and casing.proposed_severity is None
    assert (hydro.required_display, hydro.offered_display) == (
        "1.5 × MAWP", "As per manufacturer's standard"
    )
    assert hydro.method == "pattern_fallback"
    assert hydro.checks[0].details["reason"] == "no_number"
    assert (motor.required_display, motor.offered_display) == ("30 kW, IP55", "30 kW, IP55")
    assert [c.check_id for c in motor.checks] == ["CMP-MOTOR-001", "CMP-MOTOR-002"]
    assert total(items) == Decimal("46.80")


def test_vendor_b() -> None:
    items = run(vendor_b())
    assert [i.classification for i in items] == [C, C, C, C, D]
    motor = items[4]
    assert motor.proposed_severity == "minor"
    assert motor.offered_display == "30 kW, IP54"
    assert motor.explanation == "Offered IP54 differs from required IP55"
    assert clar(items)[4] == (
        "Please confirm a 30 kW, IP55 motor can be supplied, or justify the offered 30 kW, IP54."
    )
    assert clar(items)[:4] == ["No clarification needed."] * 4
    assert total(items) == Decimal("88.20")


def test_vendor_c() -> None:
    items = run(vendor_c())
    assert [i.classification for i in items] == [C, C, D, U, C]
    flow, _, casing, hydro, _ = items
    assert flow.offered_display == "530 USgpm"
    assert flow.explanation == "Vendor flow meets the required rated flow"
    assert flow.rule_text == "Rule: offered ≥ required"
    assert casing.explanation == (
        "Offered ASTM A351 Gr. CF8M differs from required ASTM A216 Gr. WCB"
    )
    assert hydro.checks[0].details["reason"] == "mawp_missing"
    assert hydro.explanation == (
        "Hydrotest pressure stated (30 bar g) but casing MAWP not stated; "
        "the 1.5 × MAWP factor cannot be verified"
    )
    texts = clar(items)
    assert texts[2] == (
        "Please confirm ASTM A216 Gr. WCB can be supplied for the casing, "
        "or justify ASTM A351 Gr. CF8M."
    )
    assert texts[3] == (
        "Please state the casing MAWP in bar g so that the 1.5 × MAWP hydrotest requirement "
        "can be verified."
    )
    assert total(items) == Decimal("74.40")


def test_vendor_d_hedged_and_vague() -> None:
    items = run(vendor_d())
    assert [i.classification for i in items] == [U, U, U, C, C]
    flow, seal, casing, _, _ = items
    assert flow.checks[0].details["hedge"] == "approx"
    assert flow.method == "pattern_fallback"
    assert seal.checks[0].details["hedge"] == "or equivalent"
    assert casing.checks[0].details["reason"] == "no_grade"
    assert clar(items)[:3] == [
        "Please confirm the rated flow offered at rated head is at least 120 m³/h, "
        "without qualification.",
        "Please confirm Plan 53B will be supplied without alternatives.",
        "Please state the casing material and grade offered.",
    ]
    assert total(items) == Decimal("64.00")


@pytest.mark.parametrize("vendor", [vendor_a, vendor_b, vendor_c, vendor_d])
def test_clarification_needed_flag(vendor) -> None:
    items = run(vendor())
    for item in items:
        text = clarifications.generate(item, requirements(), CONFIG_DIR)
        assert text.needed is (item.classification != C)
        assert text.template_id.startswith("CLR-")


def test_not_checked_fields() -> None:
    keys = compliance.not_checked_fields(schema(), CONFIG_DIR)
    checked = {"rated_flow", "seal_plan", "casing_material", "hydrotest_requirement",
               "motor_rated_power", "motor_enclosure_ip"}
    assert not checked & set(keys)
    assert "design_pressure" in keys and "equipment_tag" in keys
    assert "casing_mawp" not in keys  # vendor-only fields are not MDS fields
    mds_keys = [f.key for f in schema().mds_fields()]
    assert keys == [k for k in mds_keys if k not in checked]
