"""Pattern fallback (no AI): one generic label-synonym regex for fields still missing.

Labelled ``pattern_fallback`` ("Rule-based extraction (no AI)"). No per-file or per-vendor logic:
a label synonym found anywhere in a row (word boundaries), optional ':' / '=' or a configured
connector word, then the value up to the next cell separator, ';' or the next label.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.engines.extraction.config import ConfidenceConfig, MatchingConfig
from app.engines.extraction.labels import label_regex, normalise_label
from app.engines.extraction.values import build_candidate
from app.engines.schema import FieldDef
from app.engines.types import DocumentContent, ExtractedCandidate, Row, SourceLocation, UnitPolicy
from app.engines.units.config import unit_table
from app.engines.units.parsing import find_numbers

_UNIT_HINT = re.compile(r"^\s*[\(\[]([^()\[\]]+)[\)\]]")
_VALUE_END = re.compile(r"\s\|\s|;")


@dataclass(frozen=True)
class _Hit:
    start: int
    end: int
    fdef: FieldDef
    label: str


def _hits(text: str, fields: list[FieldDef]) -> list[_Hit]:
    found: list[_Hit] = []
    for fdef in fields:
        for label in {normalise_label(lbl)[0] for lbl in [fdef.name, *fdef.labels]}:
            for match in label_regex(label).finditer(text):
                found.append(_Hit(match.start(), match.end(), fdef, match.group(0)))
    # longest label first; drop overlapping shorter hits
    # ("casing design pressure" wins over "design pressure")
    found.sort(key=lambda h: (-(h.end - h.start), h.start))
    kept: list[_Hit] = []
    for hit in found:
        if all(hit.end <= k.start or hit.start >= k.end for k in kept):
            kept.append(hit)
    return sorted(kept, key=lambda h: h.start)


def _location_at(row: Row, offset: int) -> SourceLocation:
    """The cell of ``row`` that contains character ``offset`` of ``row.text``."""
    position = 0
    for cell in row.cells:
        end = position + len(cell.text)
        if offset < end:
            return cell.location
        position = end + 3  # " | "
    return row.cells[-1].location


def _value_after(text: str, start: int, stop: int, fdef: FieldDef, matching: MatchingConfig,
                 config_dir: Path) -> tuple[str, str | None, int] | None:
    """(value text, unit hint, value offset) after a label, or None."""
    rest = text[start:stop]
    offset = start
    hint: str | None = None
    paren = _UNIT_HINT.match(rest)
    if paren and unit_table(config_dir).lookup(paren.group(1)).recognised:
        hint = paren.group(1).strip()
        offset += paren.end()
        rest = rest[paren.end():]
    explicit = "|".join(re.escape(s) for s in matching.fallback_explicit_separators)
    connectors = "|".join(
        re.escape(c) for c in sorted(matching.fallback_connectors, key=len, reverse=True)
    )
    sep = re.match(rf"\s*(?:{explicit})\s*", rest)
    if sep is None:
        if fdef.value_type == "text":
            return None  # free text needs an explicit "Label: value"
        sep = re.match(rf"\s*(?:\|\s*)?(?:(?:{connectors})(?![A-Za-z0-9]))?\s*", rest, re.I)
    assert sep is not None
    offset += sep.end()
    rest = rest[sep.end():]
    end = _VALUE_END.search(rest)
    value = (rest[: end.start()] if end else rest).strip().rstrip(".,")
    return (value, hint, offset) if value else None


def run_fallback(
    content: DocumentContent, missing: list[FieldDef], policy: UnitPolicy, config_dir: Path,
    matching: MatchingConfig, confidence: ConfidenceConfig,
    used_labels: dict[int, set[str]] | None = None,
) -> list[ExtractedCandidate]:
    """``used_labels``: per row, labels the deterministic matcher already read (skipped)."""
    candidates: list[ExtractedCandidate] = []
    for row_index, row in enumerate(content.rows):
        used = (used_labels or {}).get(row_index, set())
        hits = [h for h in _hits(row.text, missing) if normalise_label(h.label)[0] not in used]
        for n, hit in enumerate(hits):
            stop = hits[n + 1].start if n + 1 < len(hits) else len(row.text)
            found = _value_after(row.text, hit.end, stop, hit.fdef, matching, config_dir)
            if found is None:
                continue
            value_text, hint, value_offset = found
            if hit.fdef.value_type == "quantity" and not _number_leads(value_text):
                continue
            candidate = build_candidate(
                hit.fdef, method="pattern_fallback", value_text=value_text, unit_text=None,
                unit_hint=hint, quote=row.text, label_text=hit.label,
                location=_location_at(row, value_offset), policy=policy, config_dir=config_dir,
                confidence=confidence,
            )
            if _usable(candidate):
                candidates.append(candidate)
    return candidates


def _number_leads(value_text: str) -> bool:
    """A quantity value must start with its number (at most two qualifier words before it)."""
    numbers = find_numbers(value_text)
    return bool(numbers) and len(value_text[: numbers[0].start].split()) <= 2


def _usable(candidate: ExtractedCandidate) -> bool:
    """The fallback only keeps values it could actually read (a number, a code, an expression)."""
    blocking = {"not_numeric", "designation_not_recognised", "expression_not_recognised"}
    return not blocking & set(candidate.flags)
