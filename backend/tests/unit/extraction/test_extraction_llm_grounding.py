"""Grounded LLM path with the fake provider: token-level verification of every answer."""

from __future__ import annotations

from decimal import Decimal

from app.engines.types import LlmFieldAnswer
from tests.fakes import FakeLlmProvider
from tests.unit.extraction.helpers import by_key, one, run_text

LINES = [
    "PUMP DATA SHEET",
    "The rated flow shall be 120 m3/h at rated head",
    "Seal flush plan to API 682 Plan 53B",
    "Hydrostatic test to 1.5 x MAWP",
    "Equipment tag P-101",
]


def _answer(key: str, value: str, quote: str, anchor: str, unit: str | None = None):
    return LlmFieldAnswer(field_key=key, value_text=value, unit_text=unit, quote=quote,
                          anchor=anchor)


def test_rows_and_fields_sent_only_for_missing_fields() -> None:
    fake = FakeLlmProvider()
    result = run_text(["Rated flow: 120 m3/h", "Some other text"], provider=fake)
    rows, fields = fake.field_calls[0]
    assert rows == [("r0", "Rated flow: 120 m3/h"), ("r1", "Some other text")]
    keys = {f["key"] for f in fields}
    assert "rated_flow" not in keys and "seal_plan" in keys
    sample = next(f for f in fields if f["key"] == "seal_plan")
    assert set(sample) == {"key", "name", "labels", "value_type", "unit_set"}
    assert result.llm_used is True
    assert "Rule-based extraction (no AI)" not in " ".join(result.notes)


def test_grounded_quantity_accepted() -> None:
    fake = FakeLlmProvider([_answer("rated_flow", "120", "rated flow shall be 120 m3/h", "r1",
                                    "m3/h")])
    flow = one(run_text(LINES, provider=fake), "rated_flow")
    assert flow.extraction_method == "llm_structured"
    assert (flow.original_value, flow.original_unit) == ("120", "m3/h")
    assert flow.normalisation.normalised_value == Decimal(120)
    assert flow.quote == LINES[1]
    assert flow.location.line_index == 1
    assert flow.confidence == Decimal("0.72") and "low_confidence" in flow.flags


def test_partial_number_token_is_rejected() -> None:
    fake = FakeLlmProvider([_answer("rated_flow", "12", "120 m3/h", "r1", "m3/h")])
    result = run_text(LINES, provider=fake)
    assert by_key(result, "rated_flow") == []
    assert any("rated_flow" in n and "not a token" in n for n in result.notes)


def test_quote_must_be_verbatim_at_anchor() -> None:
    fake = FakeLlmProvider(
        [
            _answer("rated_flow", "120", "rated flow is 120 m3/h", "r1", "m3/h"),  # paraphrase
            _answer("rated_flow", "120", "rated flow shall be 120 m3/h", "r3", "m3/h"),  # wrong row
            _answer("rated_flow", "120", "rated flow shall be 120 m3/h", "r99", "m3/h"),  # no row
        ]
    )
    result = run_text(LINES, provider=fake)
    assert by_key(result, "rated_flow") == []
    assert sum("rejected" in n for n in result.notes) == 3


def test_label_synonym_must_be_in_row() -> None:
    fake = FakeLlmProvider([_answer("npsh_available", "120", "120 m3/h", "r1", "m3/h")])
    result = run_text(LINES, provider=fake)
    assert by_key(result, "npsh_available") == []
    assert any("no label synonym" in n for n in result.notes)


def test_unverified_unit_is_treated_as_missing() -> None:
    fake = FakeLlmProvider([_answer("rated_flow", "120", "rated flow shall be 120 m3/h", "r1",
                                    "USgpm")])
    result = run_text(LINES, provider=fake)
    flow = one(result, "rated_flow")
    assert flow.original_unit is None
    assert flow.normalisation.status == "ambiguous" and "unit_missing" in flow.flags
    assert any("not verified" in n for n in result.notes)


def test_unit_taken_from_document_when_model_gives_none() -> None:
    fake = FakeLlmProvider([_answer("rated_flow", "120", "rated flow shall be 120 m3/h", "r1")])
    flow = one(run_text(LINES, provider=fake), "rated_flow")
    assert flow.original_unit == "m3/h" and flow.normalisation.status == "ok"


def test_designation_and_expression_grounding() -> None:
    fake = FakeLlmProvider(
        [
            _answer("seal_plan", "Plan 53B", "API 682 Plan 53B", "r2"),
            _answer("hydrotest_requirement", "1.5 x MAWP", "1.5 x MAWP", "r3"),
        ]
    )
    result = run_text(LINES, provider=fake)
    assert one(result, "seal_plan").text_value == "Plan 53B"
    assert one(result, "hydrotest_requirement").expression_multiplier == Decimal("1.5")


def test_designation_not_in_quote_rejected() -> None:
    fake = FakeLlmProvider([_answer("seal_plan", "Plan 68", "API 682 Plan 53B", "r2")])
    result = run_text(LINES, provider=fake)
    assert by_key(result, "seal_plan") == []


def test_unrequested_field_rejected() -> None:
    fake = FakeLlmProvider([_answer("rated_flow", "120", "Rated flow: 120 m3/h", "r0", "m3/h")])
    result = run_text(["Rated flow: 120 m3/h"], provider=fake)
    assert len(by_key(result, "rated_flow")) == 1  # only the matcher's candidate
    assert any("not requested" in n for n in result.notes)


def test_provider_failure_falls_back_to_pattern_check() -> None:
    fake = FakeLlmProvider(error=RuntimeError("connection refused"))
    result = run_text(LINES, provider=fake)
    assert result.llm_used is False
    assert any("Local AI extraction failed" in n for n in result.notes)
    assert one(result, "rated_flow").extraction_method == "pattern_fallback"
