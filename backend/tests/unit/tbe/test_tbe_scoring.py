"""TBE scoring (D16, DA-010): deck fixtures A-D, validation, not-evaluable cases, explanations."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.engines.tbe import load_default_config, score, validate_config
from app.engines.types import TbeConfig, TbeItemInput

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"
KEYS = ["rated_flow", "seal_plan", "casing_material", "hydrotest", "motor"]


def items(*specs: str) -> list[TbeItemInput]:
    """'D:major', 'C', 'U', 'M' ..."""
    names = {"C": "compliant", "D": "deviating", "U": "unclear", "M": "missing"}
    out = []
    for key, spec in zip(KEYS, specs, strict=True):
        cls, _, sev = spec.partition(":")
        out.append(TbeItemInput(item_key=key, classification=names[cls], severity=sev or None))
    return out


@pytest.fixture(scope="module")
def config() -> TbeConfig:
    return load_default_config(CONFIG_DIR)


def test_default_config(config: TbeConfig) -> None:
    assert config.weight_technical_compliance == Decimal("50")
    assert config.weight_deviation == Decimal("30")
    assert config.weight_completeness == Decimal("20")
    assert config.severity_weights == {
        "critical": Decimal("1.0"), "major": Decimal("0.6"), "minor": Decimal("0.3")
    }
    assert config.completeness_credit["unclear"] == Decimal("0.5")
    assert validate_config(config) == []


@pytest.mark.parametrize(
    ("specs", "expected"),
    [
        (("D:major", "D:major", "M", "U", "C"), ("20.00", "76.00", "70.00", "46.80")),
        (("C", "C", "C", "C", "D:minor"), ("80.00", "94.00", "100.00", "88.20")),
        (("C", "C", "D:major", "U", "C"), ("60.00", "88.00", "90.00", "74.40")),
        (("U", "U", "U", "C", "C"), ("40.00", "100.00", "70.00", "64.00")),
    ],
    ids=["A", "B", "C", "D"],
)
def test_deck_fixtures(config: TbeConfig, specs, expected) -> None:
    result = score(items(*specs), config)
    assert result.evaluable
    got = (result.technical_compliance, result.deviation_score, result.completeness, result.total)
    assert tuple(str(v) for v in got) == expected


def test_explanation_shows_formulas(config: TbeConfig) -> None:
    result = score(items("D:major", "D:major", "M", "U", "C"), config)
    assert "TC = 100 × 1/5 = 20.00 [compliant: motor]" in result.explanation
    assert (
        "DS = 100 × (1 − (0.6 + 0.6)/5) = 76.00 [deviating: rated_flow major, seal_plan major]"
        in result.explanation
    )
    assert "CO = 100 × (1 + 1 + 0 + 0.5 + 1)/5 = 70.00" in result.explanation
    assert "TOTAL = (50 × 20.00 + 30 × 76.00 + 20 × 70.00)/100 = 46.80" in result.explanation


def test_importance_weights_items(config: TbeConfig) -> None:
    inputs = [
        TbeItemInput(item_key="a", classification="compliant", importance=Decimal("3")),
        TbeItemInput(item_key="b", classification="deviating", severity="major"),
    ]
    result = score(inputs, config)
    assert result.technical_compliance == Decimal("75.00")
    assert result.deviation_score == Decimal("85.00")  # 100 × (1 − 0.6/4)
    assert "DS = 100 × (1 − 0.6/4) = 85.00 [deviating: b major]" in result.explanation
    assert "CO = 100 × (3×1 + 1)/4 = 100.00" in result.explanation


def test_weights_must_sum_to_100(config: TbeConfig) -> None:
    bad = config.model_copy(update={"weight_completeness": Decimal("25")})
    errors = validate_config(bad)
    assert any("sum to 100" in e for e in errors)
    result = score(items("C", "C", "C", "C", "C"), bad)
    assert not result.evaluable and result.total is None


def test_ranges_and_keys_validated(config: TbeConfig) -> None:
    bad = config.model_copy(update={
        "weight_technical_compliance": Decimal("-10"),
        "weight_deviation": Decimal("90"),
        "severity_weights": {"minor": Decimal("1.5"), "major": Decimal("0.6")},
        "completeness_credit": {**config.completeness_credit, "unclear": Decimal("2")},
    })
    errors = validate_config(bad)
    assert any("technical_compliance" in e for e in errors)
    assert any("Severity weights must have exactly" in e for e in errors)
    assert any("Severity weight minor" in e for e in errors)
    assert any("Completeness credit unclear" in e for e in errors)


def test_zero_weight_is_not_evaluable(config: TbeConfig) -> None:
    result = score([], config)
    assert not result.evaluable
    assert result.technical_compliance is None and result.total is None
    zero = [TbeItemInput(item_key="a", classification="compliant", importance=Decimal("0"))]
    assert not score(zero, config).evaluable


def test_deviating_without_severity_is_not_evaluable(config: TbeConfig) -> None:
    result = score([TbeItemInput(item_key="a", classification="deviating")], config)
    assert not result.evaluable
    assert "without a severity" in result.explanation[0]


def test_invalid_config_file_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "tbe").mkdir()
    text = (CONFIG_DIR / "tbe" / "default.yaml").read_text(encoding="utf-8")
    (tmp_path / "tbe" / "default.yaml").write_text(
        text.replace('completeness: "20"', 'completeness: "10"'), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="sum to 100"):
        load_default_config(tmp_path)
