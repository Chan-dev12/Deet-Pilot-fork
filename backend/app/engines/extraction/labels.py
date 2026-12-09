"""Label normalisation and the label -> field index (role aware, exact matching only)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.engines.extraction.config import MatchingConfig
from app.engines.schema import FieldDef, FieldSchema
from app.engines.types import DocumentRole
from app.engines.units.config import UnitTable, unit_table

_WS = re.compile(r"\s+")
_TRAILING = ":*.："
_PAREN_TAIL = re.compile(r"\s*[\(\[]([^()\[\]]+)[\)\]]$")
_COMMA_TAIL = re.compile(r",\s*([^,]+)$")


def fields_for_role(schema: FieldSchema, role: DocumentRole) -> list[FieldDef]:
    """vendor_offer -> vendor|both fields; every other role -> purchaser|both fields."""
    parties = ("vendor", "both") if role == "vendor_offer" else ("purchaser", "both")
    return [f for f in schema.fields if f.party in parties]


def _strip_trailing(text: str) -> str:
    return text.strip().rstrip(_TRAILING).strip()


def normalise_label(text: str, table: UnitTable | None = None) -> tuple[str, str | None]:
    """casefold, collapse whitespace, strip trailing ':' '*' '.', and strip a trailing unit part
    ("Rated flow (USgpm)", "Rated flow, m3/h") which is returned as a unit hint."""
    label = _strip_trailing(_WS.sub(" ", text))
    hint: str | None = None
    if table is not None:
        for tail in (_PAREN_TAIL, _COMMA_TAIL):
            match = tail.search(label)
            if match and table.lookup(match.group(1)).recognised:
                hint = match.group(1).strip()
                label = _strip_trailing(label[: match.start()])
                break
    return label.casefold(), hint


@dataclass
class LabelIndex:
    """Normalised label -> fields (schema order). A label shared by two fields maps to both."""

    fields: list[FieldDef]
    table: UnitTable
    matching: MatchingConfig
    exact: dict[str, list[FieldDef]] = field(default_factory=dict)

    @classmethod
    def build(
        cls, fields: list[FieldDef], config_dir: Path, matching: MatchingConfig
    ) -> LabelIndex:
        index = cls(fields=fields, table=unit_table(config_dir), matching=matching)
        for fdef in fields:
            for label in [fdef.name, *fdef.labels]:
                key, _ = normalise_label(label)
                bucket = index.exact.setdefault(key, [])
                if fdef not in bucket:
                    bucket.append(fdef)
        return index

    def match(self, text: str) -> tuple[list[FieldDef], str | None]:
        """Fields whose label equals ``text`` after normalisation, plus the unit hint."""
        key, hint = normalise_label(text, self.table)
        return self.exact.get(key, []), hint

    def is_label(self, text: str) -> bool:
        return bool(self.match(text)[0])


@dataclass(frozen=True)
class LabelSplit:
    label_text: str  # the label part as written
    value_text: str
    unit_hint: str | None
    fields: list[FieldDef]
    value_offset: int  # index of the value part in the text


def _split_points(text: str, matching: MatchingConfig) -> list[tuple[int, int]]:
    points: list[tuple[int, int]] = []
    for sep in matching.label_value_separators:
        start = text.find(sep)
        while start > 0:
            points.append((start, start + len(sep)))
            start = text.find(sep, start + 1)
    if matching.split_on_multiple_spaces:
        points.extend((m.start(), m.end()) for m in re.finditer(r" {2,}", text) if m.start() > 0)
    return points


def split_label_value(text: str, index: LabelIndex) -> LabelSplit | None:
    """Split "Label: value" (or '=', tab, ' - ', 2+ spaces) where the label part EXACTLY matches a
    field label after normalisation. The longest matching label wins."""
    best: tuple[int, int, LabelSplit] | None = None
    for start, end in _split_points(text, index.matching):
        label_part = text[:start]
        value_raw = text[end:]
        value_part = value_raw.strip()
        if not value_part:
            continue
        fields, hint = index.match(label_part)
        if not fields:
            continue
        key_len = len(normalise_label(label_part, index.table)[0])
        offset = end + (len(value_raw) - len(value_raw.lstrip()))
        split = LabelSplit(label_part.strip(), value_part, hint, fields, offset)
        if best is None or key_len > best[0] or (key_len == best[0] and start < best[1]):
            best = (key_len, start, split)
    return best[2] if best else None


def label_regex(label: str) -> re.Pattern[str]:
    """Word-bounded, case-insensitive, whitespace-flexible pattern for a label synonym."""
    words = [re.escape(w) for w in label.split()]
    body = r"\s+".join(words)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])", re.IGNORECASE)


def row_mentions_label(row_text: str, fdef: FieldDef) -> str | None:
    """The first label synonym of ``fdef`` found in ``row_text`` (word boundaries), else None."""
    for label in sorted({fdef.name.casefold(), *fdef.labels}, key=len, reverse=True):
        match = label_regex(_strip_trailing(label)).search(row_text)
        if match:
            return match.group(0)
    return None
