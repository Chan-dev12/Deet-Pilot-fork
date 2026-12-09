"""Compliance config: five active deck items (DA-005), severities (DA-009), proposed items."""

from __future__ import annotations

import shutil
from pathlib import Path

import pydantic
import pytest
import yaml

from app.engines import compliance
from app.engines.compliance.config import load_compliance_config
from tests.unit.compliance.p101_offers import (
    CONFIG_DIR,
    DOC,
    content,
    requirements,
    schema,
    vendor_b,
)


def test_five_active_items_in_order_with_severities() -> None:
    config = load_compliance_config(CONFIG_DIR)
    active = config.items.active_items()
    assert [(i.key, i.title, i.proposed_severity) for i in active] == [
        ("rated_flow", "Rated flow", "major"),
        ("seal_plan", "Mechanical seal", "major"),
        ("casing_material", "Casing material", "major"),
        ("hydrotest", "Hydrotest", "major"),
        ("motor", "Motor", "minor"),
    ]
    assert {i.approval_status for i in active} == {"demo_assumption"}
    assert [c.id for i in active for c in i.checks] == [
        "CMP-FLOW-001", "CMP-SEAL-001", "CMP-CASING-001", "CMP-HYDRO-001",
        "CMP-MOTOR-001", "CMP-MOTOR-002",
    ]


def _copy(tmp_path: Path) -> Path:
    shutil.copytree(CONFIG_DIR / "compliance", tmp_path / "compliance")
    return tmp_path


def _edit(path: Path, fn) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_proposed_item_does_not_run(tmp_path: Path) -> None:
    config_dir = _copy(tmp_path)
    _edit(config_dir / "compliance" / "items.yaml",
          lambda d: d["items"][4].update(approval_status="proposed"))
    candidates = vendor_b()
    items = compliance.evaluate_offer(requirements(), candidates, content(candidates), DOC,
                                      schema(), config_dir, None)
    assert [i.item_key for i in items] == [
        "rated_flow", "seal_plan", "casing_material", "hydrotest"
    ]
    assert "motor_rated_power" in compliance.not_checked_fields(schema(), config_dir)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["items"][0]["checks"][0].update(method="llm_guess"),
        lambda d: d["items"][0]["checks"][0].update(id="FLOW-1"),
        lambda d: d["items"][1]["checks"][0].update(id="CMP-FLOW-001"),
        lambda d: d["items"][0].update(proposed_severity="huge"),
    ],
)
def test_invalid_items_rejected(tmp_path: Path, mutate) -> None:
    config_dir = _copy(tmp_path)
    _edit(config_dir / "compliance" / "items.yaml", mutate)
    with pytest.raises((ValueError, pydantic.ValidationError)):
        load_compliance_config(config_dir)


def test_unknown_field_rejected(tmp_path: Path) -> None:
    config_dir = _copy(tmp_path)
    _edit(config_dir / "compliance" / "items.yaml",
          lambda d: d["items"][0]["checks"][0].update(field_key="no_such_field"))
    candidates = vendor_b()
    with pytest.raises(ValueError, match="unknown field"):
        compliance.evaluate_offer(requirements(), candidates, content(candidates), DOC,
                                  schema(), config_dir, None)
