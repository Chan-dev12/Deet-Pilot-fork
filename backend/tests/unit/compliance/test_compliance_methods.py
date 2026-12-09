"""Compliance decision-tree edge cases: lexicon, predicates, precision guard, codes, materials,
hydrotest ratio, LLM precedence."""

from __future__ import annotations

from decimal import Decimal

from app.engines import clarifications, compliance
from app.engines.compliance.config import EvidencePredicate
from app.engines.compliance.lexicon import contains, matches_predicate
from app.engines.types import (
    ExtractedCandidate,
    ItemOutcome,
    LlmClauseAnswer,
    LlmFieldAnswer,
    NormalisedQuantity,
)
from tests.unit.compliance.p101_offers import (
    CONFIG_DIR,
    DOC,
    cand,
    casing,
    content,
    flow,
    motor,
    qty,
    requirements,
    schema,
    seal,
)


def evaluate(
    candidates: list[ExtractedCandidate], rows: list[str] = (), provider=None
) -> dict[str, ItemOutcome]:
    items = compliance.evaluate_offer(
        requirements(), candidates, content(candidates, list(rows)), DOC, schema(), CONFIG_DIR,
        provider,
    )
    return {i.item_key: i for i in items}


def hydro_pressure(value: str, line: int = 4, basis: str = "gauge") -> ExtractedCandidate:
    unit = "bar g" if basis == "gauge" else "bar a"
    return cand("hydrotest_pressure", value, f"Hydrotest pressure: {value} {unit}", line,
                unit=unit, norm=qty(value, unit, value, "bar", basis=basis))


def mawp(value: str, line: int = 6, basis: str = "gauge") -> ExtractedCandidate:
    unit = "bar g" if basis == "gauge" else "bar a"
    return cand("casing_mawp", value, f"Casing MAWP: {value} {unit}", line, unit=unit,
                norm=qty(value, unit, value, "bar", basis=basis))


# --- rated flow ---------------------------------------------------------------------------------


def test_flow_precision_guard_528_usgpm_is_unclear() -> None:
    item = evaluate([flow("528", "USgpm", "119.921845317",
                          factor_text="1 USgpm = 0.22712470704 m³/h")])["rated_flow"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "conversion_precision"
    assert "within conversion precision" in item.explanation
    assert item.offered_display == "528 USgpm"


def test_flow_same_unit_small_shortfall_is_deviating() -> None:
    item = evaluate([flow("119.9", "m³/h", "119.9")])["rated_flow"]
    assert item.classification == "deviating"
    assert item.explanation == "Vendor flow is 0.08% below the required rated flow"
    assert item.rule_text == "Rule: offered ≥ required (0.1% short)"


def test_flow_ambiguous_unit_is_unclear() -> None:
    norm = NormalisedQuantity(status="ambiguous", original_value="528", original_unit="gpm",
                              value=Decimal("528"), note="bare gpm is ambiguous")
    c = cand("rated_flow", "528", "Rated flow: 528 gpm", 1, unit="gpm", norm=norm)
    item = evaluate([c])["rated_flow"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "unit_issue"
    assert "bare gpm is ambiguous" in item.explanation


def test_flow_row_without_candidate_is_unclear_and_unrelated_row_is_missing() -> None:
    item = evaluate([], ["Rated flow: see attached curve"])["rated_flow"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "value_not_extracted"
    assert item.evidence[0].quote == "Rated flow: see attached curve"
    assert evaluate([], ["Minimum flow: 30 m³/h"])["rated_flow"].classification == "missing"


def test_flow_missing_clarification() -> None:
    item = evaluate([])["rated_flow"]
    assert item.classification == "missing"
    text = clarifications.generate(item, requirements(), CONFIG_DIR).text
    assert text == "Please state the rated flow offered at rated head in m³/h."


# --- seal plan ----------------------------------------------------------------------------------


def test_seal_negation_is_deviating() -> None:
    item = evaluate([seal("Plan 53B", quote="Seal plan: Plan 53B not included")])["seal_plan"]
    assert item.classification == "deviating"
    assert item.checks[0].details["reason"] == "explicit_exclusion"
    assert item.proposed_severity == "major"
    text = clarifications.generate(item, requirements(), CONFIG_DIR)
    assert text.template_id == "CLR-GEN-001"
    assert text.text == (
        "The offer excludes the mechanical seal. Please confirm Plan 53B can be supplied."
    )


def test_combined_seal_plan_is_deviating_with_oq22_note() -> None:
    item = evaluate([seal("Plan 11/53B")])["seal_plan"]
    assert item.classification == "deviating"
    assert item.offered_display == "Plan 11/53B"
    assert "OQ-22" in item.explanation
    text = clarifications.generate(item, requirements(), CONFIG_DIR).text
    assert text == "Please confirm Plan 53B can be supplied, or justify Plan 11/53B."


def test_seal_from_predicate_row_and_predicate_requires_both_keywords() -> None:
    assert evaluate([], ["Seal plan: Plan 53A"])["seal_plan"].classification == "deviating"
    assert evaluate([], ["API Plan 53B seal system"])["seal_plan"].classification == "compliant"
    item = evaluate([], ["Mechanical seal: single cartridge"])["seal_plan"]
    assert item.classification == "missing"


def test_seal_row_without_code_is_unclear_and_blanket_row_is_missing() -> None:
    item = evaluate([], ["Seal plan: per seal vendor recommendation"])["seal_plan"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "no_code"
    text = clarifications.generate(item, requirements(), CONFIG_DIR).text
    assert text == "Please confirm Plan 53B will be supplied without alternatives."
    blanket = evaluate([], ["Seal plan: fully compliant with specification"])["seal_plan"]
    assert blanket.classification == "missing"
    assert "blanket" in blanket.explanation


# --- casing material ----------------------------------------------------------------------------


def test_casing_split_row_is_not_material_evidence() -> None:
    item = evaluate([], ["Casing design: radially split"])["casing_material"]
    assert item.classification == "missing"


def test_casing_aliases_and_rows() -> None:
    assert evaluate([casing("A216-WCB")])["casing_material"].classification == "compliant"
    assert evaluate([casing("WCB")])["casing_material"].classification == "compliant"
    row_item = evaluate([], ["Casing material: ASTM A216 Grade WCB"])["casing_material"]
    assert row_item.classification == "compliant"
    assert row_item.offered_display == "ASTM A216 Grade WCB"
    assert evaluate([casing("CF8")])["casing_material"].classification == "deviating"


def test_casing_hedge_and_unknown() -> None:
    hedged = evaluate([casing("ASTM A216 Gr. WCB or equivalent")])["casing_material"]
    assert hedged.classification == "unclear"
    unknown = evaluate([casing("Bronze")])["casing_material"]
    assert unknown.classification == "unclear"
    assert unknown.checks[0].details["reason"] == "not_recognised"


# --- hydrotest ----------------------------------------------------------------------------------


def test_hydrotest_ratio_compliant_and_deviating() -> None:
    ok = evaluate([hydro_pressure("60"), mawp("40")])["hydrotest"]
    assert ok.classification == "compliant"
    assert ok.checks[0].details["ratio"] == "1.50"
    low = evaluate([hydro_pressure("55"), mawp("40")])["hydrotest"]
    assert low.classification == "deviating"
    assert low.checks[0].details["ratio"] == "1.38"
    assert clarifications.generate(low, requirements(), CONFIG_DIR).text == (
        "Please confirm the hydrotest will be performed at 1.5 × MAWP, "
        "or justify the offered test pressure."
    )


def test_hydrotest_basis_mismatch_is_unclear() -> None:
    item = evaluate([hydro_pressure("60"), mawp("41", basis="absolute")])["hydrotest"]
    assert item.classification == "unclear"
    assert item.checks[0].details["reason"] == "basis_mismatch"


def test_hydrotest_stated_factor_below_and_from_row() -> None:
    low = cand("hydrotest_requirement", "1.3 × MAWP", "Hydrotest: 1.3 × MAWP", 4,
               text_value="1.3 × MAWP", multiplier="1.3")
    assert evaluate([low])["hydrotest"].classification == "deviating"
    row_item = evaluate([], ["Hydrostatic test at 1.5 x MAWP"])["hydrotest"]
    assert row_item.classification == "compliant"
    assert row_item.offered_display == "1.5 × MAWP"


def test_hydrotest_missing() -> None:
    item = evaluate([], ["Performance test: witnessed"])["hydrotest"]
    assert item.classification == "missing"
    assert clarifications.generate(item, requirements(), CONFIG_DIR).text == (
        "Please state the hydrotest pressure in bar g."
    )


# --- motor --------------------------------------------------------------------------------------


def test_motor_power_differs_is_deviating() -> None:
    item = evaluate(motor("37", "IP55"))["motor"]
    assert item.classification == "deviating"
    assert item.proposed_severity == "minor"
    assert item.checks[0].classification == "deviating"
    assert item.checks[1].classification == "compliant"
    assert item.explanation == (
        "Vendor motor rated power 37 kW differs from the required motor rated power 30 kW"
    )


def test_motor_missing_and_partial() -> None:
    assert evaluate([])["motor"].classification == "missing"
    assert evaluate([])["motor"].offered_display == "Not stated"
    power_only = cand("motor_rated_power", "30", "Motor rated power: 30 kW", 5, unit="kW",
                      norm=qty("30", "kW", "30", "kW"))
    partial = evaluate([power_only])["motor"]
    assert partial.classification == "missing"
    assert partial.offered_display == "30 kW, Not stated"
    text = clarifications.generate(partial, requirements(), CONFIG_DIR).text
    assert text == "Please state the motor rated power and enclosure protection (IP code) offered."


# --- lexicon helpers ----------------------------------------------------------------------------


def test_word_bounded_matching() -> None:
    assert contains("Flow ~120 m³/h", "~")
    assert contains("approx. 120", "approx.")
    assert contains("As per manufacturer’s standard", "manufacturer's standard")
    assert not contains("hydrotest", "test")
    assert contains("IP55", "ip")
    assert not contains("CF8M", "CF8", alnum_boundary=True)
    predicate = EvidencePredicate(subjects=["casing"], attributes=["material"])
    assert matches_predicate("Casing material: WCB", predicate)
    assert not matches_predicate("Casing design: radially split", predicate)


# --- LLM precedence -----------------------------------------------------------------------------


class FakeProvider:
    """Local fake (tests only): returns a fixed clause answer and counts calls."""

    name = "fake"
    model = "fake-model"

    def __init__(self, classification: str, quote: str) -> None:
        self.classification = classification
        self.quote = quote
        self.calls: list[str] = []

    def extract_fields(self, rows, fields) -> list[LlmFieldAnswer]:
        return []

    def classify_clause(self, requirement, evidence_rows) -> LlmClauseAnswer | None:
        self.calls.append(requirement)
        anchor = evidence_rows[0][0] if evidence_rows else "e1"
        return LlmClauseAnswer(classification=self.classification, quote=self.quote,
                               anchor=anchor, rationale="fake")


def test_llm_cannot_make_code_check_compliant() -> None:
    provider = FakeProvider("compliant", "Plan 53B or equivalent")
    items = evaluate([seal("Plan 53B", quote="Seal plan: Plan 53B or equivalent")],
                     provider=provider)
    item = items["seal_plan"]
    assert item.classification == "unclear"
    assert item.method == "llm"
    assert item.checks[0].details["llm_classification"] == "compliant"
    assert provider.calls == ["Mechanical seal: Plan 53B"]


def test_llm_never_consulted_for_numeric_results_and_ungrounded_answer_ignored() -> None:
    provider = FakeProvider("deviating", "text that is not in the offer")
    items = evaluate([flow("115", "m³/h", "115"), seal("Plan 53B or similar")],
                     provider=provider)
    assert items["rated_flow"].classification == "deviating"
    assert items["rated_flow"].method == "deterministic"
    assert provider.calls == ["Mechanical seal: Plan 53B"]
    seal_item = items["seal_plan"]
    assert seal_item.classification == "unclear"
    assert seal_item.method == "lexicon"
    assert seal_item.checks[0].details["llm"] == "no grounded answer"
