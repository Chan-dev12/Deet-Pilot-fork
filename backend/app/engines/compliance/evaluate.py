"""Compliance orchestration: method dispatch, hedge/negation lexicon, optional LLM, item roll-up."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from app.engines.compliance.config import (
    CheckDef,
    ItemDef,
    PhrasesConfig,
    load_compliance_config,
    referenced_fields,
)
from app.engines.compliance.context import CheckContext, MethodResult
from app.engines.compliance.expression import expression_ratio
from app.engines.compliance.lexicon import find_phrases, is_blanket
from app.engines.compliance.numeric import numeric_equal, numeric_min
from app.engines.compliance.textual import designation_match, material_match
from app.engines.schema import FieldSchema
from app.engines.types import (
    CheckOutcome,
    Classification,
    DocumentContent,
    Evidence,
    ExtractedCandidate,
    FieldValue,
    ItemOutcome,
    LlmProvider,
)

Method = Callable[[CheckDef, CheckContext], MethodResult]

METHODS: dict[str, Method] = {
    "numeric_min": numeric_min,
    "numeric_equal": numeric_equal,
    "designation_match": designation_match,
    "material_match": material_match,
    "expression_ratio": expression_ratio,
}
# The LLM may never produce COMPLIANT or DEVIATING for these (numeric / ratio / code / material).
DETERMINISTIC_METHODS = frozenset(METHODS)

RANK: dict[str, int] = {"compliant": 0, "unclear": 1, "missing": 2, "deviating": 3}
# UNCLEAR reasons caused by the wording of the offer (an LLM may be consulted on these).
WORDING_REASONS = frozenset({"qualified", "no_number", "no_code", "no_grade", "not_recognised"})


def more_conservative(a: Classification, b: Classification) -> Classification:
    return a if RANK[a] >= RANK[b] else b


def _apply_lexicon(result: MethodResult, phrases: PhrasesConfig) -> bool:
    """Negation -> DEVIATING, blanket-only evidence -> MISSING, hedge -> UNCLEAR. True if the
    lexicon decided the outcome."""
    if result.classification == "missing" or not result.texts:
        return False
    negations = find_phrases(result.texts, phrases.negations)
    if negations:
        result.classification = "deviating"
        result.reason = "explicit_exclusion"
        result.explanation = f"The offer explicitly excludes it (\"{negations[0]}\")"
        result.rule_text = "Rule: an explicit exclusion is a deviation"
        result.details["negation"] = negations[0]
        return True
    blanket = all(is_blanket(t, phrases.blanket_statements) for t in result.texts)
    if not result.value_found and blanket:
        result.details["blanket_statement"] = result.texts[0]
        result.classification = "missing"
        result.reason = "blanket_statement_only"
        result.offered_display = "Not stated"
        result.explanation = (
            "Only a blanket compliance statement was found; it is not accepted as evidence (DA-016)"
        )
        result.evidence = []
        return True
    hedges = find_phrases(result.texts, phrases.hedges)
    if hedges:
        result.details["hedge"] = hedges[0]
        if result.classification != "unclear":
            result.reason = "qualified"
            result.explanation = (
                f"The offer qualifies the statement (\"{hedges[0]}\"); "
                "compliance cannot be confirmed"
            )
        result.classification = "unclear"
        return True
    return False


def _consult_llm(
    item: ItemDef, check: CheckDef, result: MethodResult, provider: LlmProvider
) -> bool:
    """Ask the LLM about a wording-caused UNCLEAR. Its answer is only accepted when the quote is
    found verbatim in the evidence, and for deterministic methods it is advisory only (it can never
    make the check COMPLIANT or DEVIATING). Returns True when a grounded answer was recorded."""
    rows = [(f"e{i + 1}", text) for i, text in enumerate(result.texts)]
    answer = provider.classify_clause(f"{item.title}: {result.required_display}", rows)
    if answer is None or not answer.quote or not any(answer.quote in t for _, t in rows):
        result.details["llm"] = "no grounded answer"
        return False
    result.details["llm_classification"] = answer.classification
    llm_class: Classification = answer.classification
    if llm_class == "missing":
        llm_class = "unclear"  # evidence exists, so "no evidence" is not MISSING
    if check.method in DETERMINISTIC_METHODS and llm_class in ("compliant", "deviating"):
        result.details["llm"] = "advisory only (deterministic check)"
        return True
    result.classification = more_conservative(result.classification, llm_class)
    return True


def run_check(
    item: ItemDef, check: CheckDef, ctx: CheckContext, provider: LlmProvider | None
) -> CheckOutcome:
    result = METHODS[check.method](check, ctx)
    method = "deterministic"
    if _apply_lexicon(result, ctx.config.phrases):
        method = "pattern_fallback" if provider is None else "lexicon"
    if (
        provider is not None
        and result.classification == "unclear"
        and result.reason in WORDING_REASONS
        and result.texts
        and _consult_llm(item, check, result, provider)
    ):
        method = "llm"
    details = {"reason": result.reason, **result.details}
    return CheckOutcome(
        check_id=check.id,
        field_key=check.field_key,
        classification=result.classification,
        required_display=result.required_display,
        offered_display=result.offered_display,
        explanation=result.explanation,
        rule_text=result.rule_text,
        method=method,  # type: ignore[arg-type]
        evidence=result.evidence,
        details=details,
    )


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def roll_up(item: ItemDef, checks: list[CheckOutcome]) -> ItemOutcome:
    worst = max(checks, key=lambda c: RANK[c.classification])  # first of equals wins
    classification = worst.classification
    if len(checks) == 1:
        explanation = checks[0].explanation
    else:
        relevant = [c for c in checks if c.classification != "compliant"] or checks
        explanation = "; ".join(_unique([c.explanation for c in relevant]))
    if all(c.classification == "missing" for c in checks):
        offered = checks[0].offered_display
    else:
        offered = ", ".join(c.offered_display for c in checks)
    evidence: list[Evidence] = []
    seen: set[tuple[str, str]] = set()
    for check in checks:
        for ev in check.evidence:
            key = (ev.quote, ev.location.label())
            if key not in seen:
                seen.add(key)
                evidence.append(ev)
    return ItemOutcome(
        item_key=item.key,
        title=item.title,
        order=item.order,
        classification=classification,
        required_display=", ".join(c.required_display for c in checks),
        offered_display=offered,
        explanation=explanation,
        rule_text="; ".join(_unique([c.rule_text for c in checks])),
        method=" + ".join(_unique([c.method for c in checks])),
        checks=checks,
        evidence=evidence,
        proposed_severity=item.proposed_severity if classification == "deviating" else None,
    )


def evaluate(
    requirements: dict[str, FieldValue],
    offer_candidates: list[ExtractedCandidate],
    offer_content: DocumentContent,
    document_name: str,
    schema: FieldSchema,
    config_dir: Path,
    provider: LlmProvider | None,
) -> list[ItemOutcome]:
    config = load_compliance_config(config_dir)
    ctx = CheckContext(
        requirements=requirements,
        candidates=offer_candidates,
        content=offer_content,
        document_name=document_name,
        schema=schema,
        config=config,
    )
    known = schema.by_key()
    outcomes: list[ItemOutcome] = []
    for item in config.items.active_items():
        for check in item.checks:
            if check.field_key not in known:
                raise ValueError(f"{check.id}: unknown field key {check.field_key}")
        checks = [run_check(item, check, ctx, provider) for check in item.checks]
        outcomes.append(roll_up(item, checks))
    return outcomes


def unchecked_fields(schema: FieldSchema, config_dir: Path) -> list[str]:
    config = load_compliance_config(config_dir)
    checked: set[str] = set()
    for item in config.items.active_items():
        for check in item.checks:
            checked.update(referenced_fields(check, schema))
    return [f.key for f in schema.mds_fields() if f.key not in checked]
