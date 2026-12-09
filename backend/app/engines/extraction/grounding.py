"""Grounded LLM extraction for fields still missing (D5).

The model only points at text. Every answer is verified at TOKEN level against the cited row before
it becomes a candidate; nothing the model says is used as a number without this check.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.engines.extraction.config import ConfidenceConfig
from app.engines.extraction.labels import row_mentions_label
from app.engines.extraction.values import build_candidate, parse_designation, parse_expression
from app.engines.schema import FieldDef
from app.engines.types import (
    DocumentContent,
    ExtractedCandidate,
    LlmFieldAnswer,
    LlmProvider,
    UnitPolicy,
)
from app.engines.units.config import UnitTable, unit_table
from app.engines.units.parsing import canonical_number, find_numbers, unit_after

_ANCHOR = re.compile(r"^r(\d+)$")


class GroundingError(ValueError):
    """An LLM answer failed verification (message goes to ExtractionResult.notes)."""


def field_payload(fdef: FieldDef) -> dict:
    return {
        "key": fdef.key,
        "name": fdef.name,
        "labels": list(fdef.labels),
        "value_type": fdef.value_type,
        "unit_set": fdef.unit_set,
    }


@dataclass(frozen=True)
class _Verified:
    value_text: str
    unit_text: str | None
    note: str | None = None


def _unit_token_present(unit: str, quote: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(unit)}(?![A-Za-z0-9])", quote))


def _verify_quantity(answer: LlmFieldAnswer, quote: str, table: UnitTable) -> _Verified:
    value_numbers = find_numbers(answer.value_text)
    if len(value_numbers) != 1:
        raise GroundingError("value is not exactly one number")
    wanted = canonical_number(value_numbers[0].text)
    occurrences = [t for t in find_numbers(quote) if canonical_number(t.text) == wanted]
    if not occurrences:
        raise GroundingError(f"number '{value_numbers[0].text}' is not a token of the quote")
    embedded = unit_after(answer.value_text, value_numbers[0].end, table)
    if embedded.unit_text is not None and embedded.lookup and embedded.lookup.recognised:
        return _Verified(answer.value_text, None)  # unit verbatim inside a verbatim value
    unit = (answer.unit_text or "").strip()
    if unit:
        recognised = table.lookup(unit).recognised
        adjacent = any(
            re.match(rf"[\s|:]*{re.escape(unit)}(?![A-Za-z0-9])", quote[tok.end :])
            for tok in occurrences
        )
        if recognised and _unit_token_present(unit, quote) and adjacent:
            return _Verified(value_numbers[0].text, unit)
        return _Verified(
            value_numbers[0].text, None,
            f"unit '{unit}' not verified in the quote; treated as unit missing",
        )
    # no unit given: use the unit written right after the number in the document, if any
    for tok in occurrences:
        split = unit_after(quote, tok.end, table)
        if split.unit_text is not None and split.lookup is not None and split.lookup.recognised:
            return _Verified(value_numbers[0].text, split.unit_text)
    return _Verified(value_numbers[0].text, None)


def verify_answer(
    answer: LlmFieldAnswer, fdef: FieldDef, content: DocumentContent, table: UnitTable
) -> tuple[int, _Verified, str]:
    """(row index, verified value, label found) or raise GroundingError."""
    anchor = _ANCHOR.match(answer.anchor.strip())
    if anchor is None or int(anchor.group(1)) >= len(content.rows):
        raise GroundingError(f"anchor '{answer.anchor}' does not exist")
    row_index = int(anchor.group(1))
    row_text = content.rows[row_index].text
    quote = answer.quote
    if not quote.strip() or quote not in row_text:
        raise GroundingError("quote is not verbatim text of the cited row")
    if not answer.value_text.strip() or answer.value_text not in quote:
        raise GroundingError("value is not verbatim text of the quote")
    label = row_mentions_label(row_text, fdef)
    if label is None:
        raise GroundingError("no label synonym of the field appears in the cited row")
    if fdef.value_type == "quantity":
        return row_index, _verify_quantity(answer, quote, table), label
    if fdef.value_type == "designation":
        assert fdef.designation is not None
        value = parse_designation(fdef.designation, answer.value_text)
        if value is None:
            raise GroundingError("value is not a recognised designation")
        codes_in_quote = {
            parse_designation(fdef.designation, quote[m.start():])
            for m in re.finditer(fdef.designation.pattern, quote)
        }
        if value not in codes_in_quote:
            raise GroundingError(f"designation '{value}' does not parse from the quote")
        return row_index, _Verified(answer.value_text, None), label
    if fdef.value_type == "expression":
        assert fdef.expression is not None
        value_expr = parse_expression(fdef.expression, answer.value_text)
        quote_expr = parse_expression(fdef.expression, quote)
        if value_expr is None or quote_expr is None or value_expr[0] != quote_expr[0]:
            raise GroundingError("expression does not parse identically from the quote")
        return row_index, _Verified(answer.value_text, None), label
    if fdef.value_type == "integer":
        numbers = find_numbers(answer.value_text)
        quote_tokens = {canonical_number(t.text) for t in find_numbers(quote)}
        if len(numbers) != 1 or canonical_number(numbers[0].text) not in quote_tokens:
            raise GroundingError("integer is not a token of the quote")
    return row_index, _Verified(answer.value_text, None), label


def run_llm(
    content: DocumentContent, missing: list[FieldDef], provider: LlmProvider, policy: UnitPolicy,
    config_dir: Path, confidence: ConfidenceConfig,
) -> tuple[list[ExtractedCandidate], list[str]]:
    """Ask the provider for the missing fields and keep only grounded answers.

    Provider errors propagate to the caller (which falls back to the pattern check)."""
    if not missing or not content.rows:
        return [], []
    rows = [(f"r{i}", row.text) for i, row in enumerate(content.rows)]
    by_key = {f.key: f for f in missing}
    answers = provider.extract_fields(rows, [field_payload(f) for f in missing])
    table = unit_table(config_dir)
    candidates: list[ExtractedCandidate] = []
    notes: list[str] = []
    for answer in answers:
        fdef = by_key.get(answer.field_key)
        if fdef is None:
            notes.append(f"AI answer for '{answer.field_key}' rejected: field was not requested")
            continue
        try:
            row_index, verified, label = verify_answer(answer, fdef, content, table)
        except GroundingError as exc:
            notes.append(f"AI answer for '{fdef.key}' rejected: {exc}")
            continue
        if verified.note:
            notes.append(f"AI answer for '{fdef.key}': {verified.note}")
        row = content.rows[row_index]
        candidates.append(
            build_candidate(
                fdef, method="llm_structured", value_text=verified.value_text,
                unit_text=verified.unit_text, unit_hint=None, quote=row.text, label_text=label,
                location=row.cells[0].location, policy=policy, config_dir=config_dir,
                confidence=confidence,
            )
        )
    return candidates, notes
