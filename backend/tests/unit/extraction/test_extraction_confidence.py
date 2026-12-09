from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.engines.extraction.confidence import score
from app.engines.extraction.config import confidence_config
from app.engines.types import NormalisedQuantity

CONFIG = Path(__file__).resolve().parents[3] / "config"
CFG = confidence_config(CONFIG)


def _nq(status: str) -> NormalisedQuantity:
    return NormalisedQuantity(status=status, original_value="1", original_unit=None)


@pytest.mark.parametrize(
    ("method", "status", "flags", "expected", "low"),
    [
        ("excel_cell", "ok", [], "0.97", False),
        ("pdf_table_cell", "ok", [], "0.94", False),
        ("pdf_text_line", "ok", [], "0.90", False),
        ("pdf_text_line", "ambiguous", ["unit_missing"], "0.54", True),
        ("excel_cell", "ambiguous", ["ambiguous_unit"], "0.58", True),
        ("excel_cell", "incompatible", ["incompatible_unit"], "0.49", True),
        ("excel_cell", "not_numeric", ["not_numeric"], "0.39", True),
        ("excel_cell", "ok", ["multiple_values"], "0.68", True),
        ("pattern_fallback", "ok", [], "0.75", True),
        ("llm_structured", "ok", [], "0.72", True),
    ],
)
def test_quantity_confidence(method, status, flags, expected, low) -> None:
    value, factors, extra = score(method, "quantity", _nq(status), flags, CFG)
    assert value == Decimal(expected)
    assert factors["method_base"] == CFG.method_base[method]
    assert "unit_status" in factors and "multiple_values" in factors
    assert ("low_confidence" in extra) is low


def test_designation_not_recognised_factor() -> None:
    value, factors, _ = score("excel_cell", "designation", None,
                              ["designation_not_recognised"], CFG)
    assert value == Decimal("0.58") and factors["value_recognised"] == Decimal("0.6")


def test_threshold_from_config() -> None:
    assert CFG.low_confidence_threshold == Decimal("0.80")
    assert CFG.assumption == "DA-006"
