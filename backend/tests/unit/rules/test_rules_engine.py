"""Validation (VAL-*) and derivation (DRV-*) rules: pass, fail, missing input, unit/basis."""

from __future__ import annotations

import shutil
from decimal import Decimal
from pathlib import Path

import pydantic
import pytest
import yaml

from app.engines.rules import propose_derivations, run_validation
from app.engines.schema import FieldSchema, load_field_schema
from app.engines.types import FieldValue, RuleResult

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"


@pytest.fixture(scope="module")
def schema() -> FieldSchema:
    return load_field_schema(CONFIG_DIR / "field_schema" / "centrifugal_pump.v1.yaml")


def q(
    key: str,
    value: str | None,
    unit: str,
    basis: str | None = None,
    precision: int | None = None,
    original: str | None = None,
    original_unit: str | None = None,
) -> FieldValue:
    return FieldValue(
        field_key=key,
        value_type="quantity",
        normalised_value=Decimal(value) if value is not None else None,
        normalised_unit=unit,
        pressure_basis=basis,
        original_value=original if original is not None else value,
        original_unit=original_unit or unit,
        precision=precision,
    )


def by_id(results: list[RuleResult], rule_id: str) -> list[RuleResult]:
    return [r for r in results if r.rule_id == rule_id]


def base_values() -> dict[str, FieldValue]:
    return {
        "rated_flow": q("rated_flow", "120", "m³/h", precision=0),
        "differential_head_rated": q("differential_head_rated", "85", "m"),
        "motor_rated_power": q("motor_rated_power", "30", "kW"),
        "design_pressure": q("design_pressure", "16", "bar", "gauge"),
        "discharge_pressure_rated": q("discharge_pressure_rated", "12", "bar", "gauge"),
        "suction_pressure_rated": q("suction_pressure_rated", "1.5", "bar", "gauge"),
        "operating_temperature": q("operating_temperature", "40", "°C"),
        "operating_temperature_max": q("operating_temperature_max", "60", "°C"),
        "design_temperature": q("design_temperature", "80", "°C"),
        "npsh_available": q("npsh_available", "2", "m"),
        "npsh_required": q("npsh_required", "5", "m"),
    }


def test_all_pass_and_proposed_rule_never_runs(schema: FieldSchema) -> None:
    results = run_validation(base_values(), schema, CONFIG_DIR)
    assert {r.outcome for r in results} == {"pass"}
    assert len(by_id(results, "VAL-POS-001")) == 4
    assert {r.rule_id for r in results} == {"VAL-POS-001", "VAL-DP-001", "VAL-TEMP-001",
                                           "VAL-SUCT-001"}
    assert not by_id(results, "VAL-NPSH-001")  # proposed (OQ-23): loaded, never executed
    dp = by_id(results, "VAL-DP-001")[0]
    assert dp.approval_status == "demo_assumption" and dp.reference == "DA-012"
    assert dp.message == (
        "Design pressure (casing) (16.00 bar g) is at least "
        "Discharge pressure (rated) (12.00 bar g)."
    )
    assert (dp.expected, dp.actual) == ("≥ 12.00 bar g", "16.00 bar g")


def test_positive_fail_absent_and_not_normalised(schema: FieldSchema) -> None:
    values = base_values()
    values["rated_flow"] = q("rated_flow", "0", "m³/h", precision=0)
    values["motor_rated_power"] = q("motor_rated_power", None, "kW", original="30")
    del values["differential_head_rated"]
    results = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-POS-001")
    outcome = {r.field_keys[0]: r for r in results}
    assert set(outcome) == {"rated_flow", "motor_rated_power", "design_pressure"}
    assert outcome["rated_flow"].outcome == "fail"
    assert outcome["rated_flow"].message == "Rated flow (0 m³/h) must be greater than zero."
    assert outcome["rated_flow"].severity == "error"
    assert outcome["motor_rated_power"].outcome == "not_evaluable"


def test_design_pressure_fail_missing_and_basis_mismatch(schema: FieldSchema) -> None:
    values = base_values()
    values["design_pressure"] = q("design_pressure", "10", "bar", "gauge")
    dp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-DP-001")[0]
    assert dp.outcome == "fail"
    assert dp.message == (
        "Design pressure (casing) (10.00 bar g) must be at least Discharge pressure (rated) "
        "(12.00 bar g)."
    )
    del values["discharge_pressure_rated"]
    dp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-DP-001")[0]
    assert dp.outcome == "not_evaluable"
    assert "Discharge pressure (rated) has no value" in dp.message
    values = base_values()
    values["design_pressure"] = q("design_pressure", "17", "bar", "absolute")
    dp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-DP-001")[0]
    assert dp.outcome == "not_evaluable"
    assert "pressure bases" in dp.message


def test_unit_mismatch_is_not_evaluable(schema: FieldSchema) -> None:
    values = base_values()
    values["design_pressure"] = q("design_pressure", "232", "psi", "gauge")
    dp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-DP-001")[0]
    assert dp.outcome == "not_evaluable"
    assert "same canonical unit" in dp.message


def test_temperature_fallback_and_warning(schema: FieldSchema) -> None:
    values = base_values()
    values["operating_temperature_max"] = q("operating_temperature_max", "90", "°C")
    temp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-TEMP-001")[0]
    assert (temp.outcome, temp.severity) == ("fail", "warning")
    assert temp.field_keys == ["operating_temperature_max", "design_temperature"]
    del values["operating_temperature_max"]
    temp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-TEMP-001")[0]
    assert temp.outcome == "pass"
    assert temp.field_keys == ["operating_temperature", "design_temperature"]
    del values["operating_temperature"]
    temp = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-TEMP-001")[0]
    assert temp.outcome == "not_evaluable"
    assert "Operating temperature (max) or Operating temperature (normal)" in temp.message


def test_suction_must_be_strictly_below_discharge(schema: FieldSchema) -> None:
    values = base_values()
    values["suction_pressure_rated"] = q("suction_pressure_rated", "12", "bar", "gauge")
    suct = by_id(run_validation(values, schema, CONFIG_DIR), "VAL-SUCT-001")[0]
    assert suct.outcome == "fail"
    assert suct.approval_status == "system_check"


def _copy_config(tmp_path: Path) -> Path:
    target = tmp_path / "config"
    shutil.copytree(CONFIG_DIR / "rules", target / "rules")
    return target


def _edit(path: Path, fn) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_disabled_rule_is_skipped(tmp_path: Path, schema: FieldSchema) -> None:
    config = _copy_config(tmp_path)
    _edit(config / "rules" / "validation.yaml",
          lambda d: d["rules"][1].update(enabled=False))
    ids = {r.rule_id for r in run_validation(base_values(), schema, config)}
    assert "VAL-DP-001" not in ids


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["rules"][0].update(check="no_such_check"),
        lambda d: d["rules"][0].update(id="BAD-001"),
        lambda d: d["rules"][1]["params"].update(operator="=="),
        lambda d: d["rules"].append(dict(d["rules"][0])),
    ],
)
def test_invalid_config_is_rejected(tmp_path: Path, schema: FieldSchema, mutate) -> None:
    config = _copy_config(tmp_path)
    _edit(config / "rules" / "validation.yaml", mutate)
    with pytest.raises((ValueError, pydantic.ValidationError)):
        run_validation(base_values(), schema, config)


def test_unknown_field_in_rule_is_rejected(tmp_path: Path, schema: FieldSchema) -> None:
    config = _copy_config(tmp_path)
    _edit(config / "rules" / "validation.yaml",
          lambda d: d["rules"][0]["params"].update(fields=["no_such_field"]))
    with pytest.raises(ValueError, match="unknown field"):
        run_validation(base_values(), schema, config)


# --- derivation ---------------------------------------------------------------------------------


def test_drv_flow_528_usgpm_proposes_120(schema: FieldSchema) -> None:
    values = {"rated_flow": q("rated_flow", "119.921845317", "m³/h", original="528",
                              original_unit="USgpm")}
    proposals = propose_derivations(values, schema, CONFIG_DIR)
    assert len(proposals) == 1
    p = proposals[0]
    assert p.rule_id == "DRV-FLOW-001" and p.field_key == "rated_flow"
    assert p.proposed_value == Decimal("120") and p.precision == 0
    assert p.proposed_display == "120 m³/h"
    assert p.explanation == (
        "528 USgpm = 119.92 m³/h; MDS value rounded to 0 dp (ROUND_HALF_UP) per DA-001"
    )
    assert p.assumption == "DA-001"


@pytest.mark.parametrize(
    "value",
    [
        q("rated_flow", "115", "m³/h", original="115", original_unit="m³/h"),
        q("rated_flow", "115", "m³/h", original="115", original_unit="m3/h"),
        q("rated_flow", None, "m³/h", original="528", original_unit="gpm"),
    ],
)
def test_drv_flow_not_proposed_without_conversion(schema: FieldSchema, value: FieldValue) -> None:
    assert propose_derivations({"rated_flow": value}, schema, CONFIG_DIR) == []


def test_drv_flow_no_value(schema: FieldSchema) -> None:
    assert propose_derivations({}, schema, CONFIG_DIR) == []
