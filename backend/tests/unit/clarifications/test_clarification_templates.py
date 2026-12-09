"""Clarification templates: selection order, placeholders at approved precision, fallbacks."""

from __future__ import annotations

import shutil
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from app.engines.clarifications import generate
from app.engines.types import CheckOutcome, FieldValue, ItemOutcome

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"


def check(field_key: str, cls: str, required: str, offered: str, **details: str) -> CheckOutcome:
    return CheckOutcome(
        check_id="CMP-TEST-001",
        field_key=field_key,
        classification=cls,
        required_display=required,
        offered_display=offered,
        explanation="",
        rule_text="",
        method="deterministic",
        details=details,
    )


def item(key: str, title: str, cls: str, checks: list[CheckOutcome]) -> ItemOutcome:
    return ItemOutcome(
        item_key=key,
        title=title,
        order=1,
        classification=cls,
        required_display=", ".join(c.required_display for c in checks),
        offered_display=", ".join(c.offered_display for c in checks),
        explanation="",
        rule_text="",
        method="deterministic",
        checks=checks,
        evidence=[],
    )


REQS = {
    "rated_flow": FieldValue(field_key="rated_flow", value_type="quantity",
                             normalised_value=Decimal("119.921845317"), normalised_unit="m³/h",
                             precision=0),
    "hydrotest_requirement": FieldValue(field_key="hydrotest_requirement",
                                        value_type="expression",
                                        expression_multiplier=Decimal("1.5"),
                                        display_value="1.5 × MAWP"),
}


def test_requirement_printed_at_approved_precision() -> None:
    flow = item("rated_flow", "Rated flow", "deviating",
                [check("rated_flow", "deviating", "119.92 m³/h", "115 m³/h", reason="x")])
    text = generate(flow, REQS, CONFIG_DIR)
    assert text.text == (
        "Please confirm 120 m³/h at rated head or submit a revised performance curve."
    )
    assert text.template_id == "CLR-FLOW-001" and text.needed


def test_compliant_needs_no_clarification() -> None:
    ok = item("rated_flow", "Rated flow", "compliant",
              [check("rated_flow", "compliant", "120 m³/h", "120 m³/h")])
    text = generate(ok, REQS, CONFIG_DIR)
    assert (text.text, text.needed, text.template_id) == (
        "No clarification needed.", False, "CLR-NONE"
    )


def test_reason_specific_template_wins() -> None:
    hydro = item("hydrotest", "Hydrotest", "unclear",
                 [check("hydrotest_requirement", "unclear", "1.5 × MAWP", "30 bar g",
                        reason="mawp_missing")])
    assert generate(hydro, REQS, CONFIG_DIR).template_id == "CLR-HYDRO-002"
    hydro_default = item("hydrotest", "Hydrotest", "unclear",
                         [check("hydrotest_requirement", "unclear", "1.5 × MAWP", "standard",
                                reason="no_number")])
    text = generate(hydro_default, REQS, CONFIG_DIR)
    assert (text.template_id, text.text) == (
        "CLR-HYDRO-003", "Please state the hydrotest pressure in bar g."
    )


def test_missing_placeholder_falls_back_to_generic_template() -> None:
    seal = item("seal_plan", "Mechanical seal", "deviating",
                [check("seal_plan", "deviating", "Plan 53B", "Plan 53A", reason="code_mismatch")])
    text = generate(seal, {}, CONFIG_DIR)  # no required_code / offered_code details
    assert text.template_id == "CLR-GEN-002"
    assert text.text == (
        "Please confirm Plan 53B can be supplied for the mechanical seal, or justify Plan 53A."
    )


def test_unknown_item_uses_generic_templates() -> None:
    other = item("impeller", "Impeller material", "missing",
                 [check("impeller_material", "missing", "CF8M", "Not stated")])
    assert generate(other, {}, CONFIG_DIR).text == "Please state the impeller material offered."


def test_duplicate_selection_key_rejected(tmp_path: Path) -> None:
    target = tmp_path / "clarifications"
    shutil.copytree(CONFIG_DIR / "clarifications", target)
    path = target / "templates.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["templates"].append(dict(data["templates"][0], id="CLR-FLOW-009"))
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    ok = item("rated_flow", "Rated flow", "compliant",
              [check("rated_flow", "compliant", "120 m³/h", "120 m³/h")])
    with pytest.raises(ValueError, match="share"):
        generate(ok, REQS, tmp_path)
