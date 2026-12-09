"""MDS helpers: candidate choice, content hash, value display."""

from __future__ import annotations

from decimal import Decimal

from app.engines.mds import choose_candidate, content_sha256, value_display
from app.engines.types import ExtractedCandidate, FieldValue, SourceLocation


def cand(value: str, confidence: str) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key="rated_flow",
        display_name="Rated flow",
        original_value=value,
        quote=f"Rated flow {value}",
        location=SourceLocation(kind="excel_cell", sheet="Sheet1", cell="C14"),
        extraction_method="excel_cell",
        confidence=Decimal(confidence),
        confidence_factors={},
    )


def test_choose_candidate_prefers_role_then_confidence_then_first() -> None:
    assert choose_candidate([]) is None
    options = [
        (cand("1", "0.99"), "other"),
        (cand("2", "0.80"), "project_spec"),
        (cand("3", "0.70"), "pds"),
        (cand("4", "0.90"), "pds"),
    ]
    assert choose_candidate(options) == 3
    same = [(cand("1", "0.90"), "pds"), (cand("2", "0.90"), "pds")]
    assert choose_candidate(same) == 0
    ranked = [(cand("1", "0.95"), "other"), (cand("2", "0.50"), "material_spec")]
    assert choose_candidate(ranked) == 1


def test_content_sha256_is_stable_and_order_independent() -> None:
    a = {"field_key": "rated_flow", "normalised_value": Decimal("120"), "unit": "m³/h"}
    b = {"field_key": "seal_plan", "text_value": "Plan 53B"}
    digest = content_sha256([a, b])
    assert digest == content_sha256([b, a])
    assert len(digest) == 64
    changed = dict(a, normalised_value=Decimal("121"))
    assert content_sha256([changed, b]) != digest
    assert content_sha256([]) == content_sha256([])


def test_value_display_order() -> None:
    assert value_display(FieldValue(field_key="x", value_type="quantity",
                                    display_value="120 m³/h")) == "120 m³/h"
    pressure = FieldValue(field_key="design_pressure", value_type="quantity",
                          normalised_value=Decimal("16"), normalised_unit="bar",
                          pressure_basis="gauge", precision=2)
    assert value_display(pressure) == "16.00 bar g"
    assert value_display(FieldValue(field_key="s", value_type="designation",
                                    text_value="Plan 53B")) == "Plan 53B"
    assert value_display(FieldValue(field_key="s", value_type="text")) is None
