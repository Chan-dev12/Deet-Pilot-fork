"""Deterministic label/synonym matcher over the unified row model (D5).

* Cell rows (xlsx, pdf table): a cell whose normalised text EXACTLY equals a field label; the value
  is the next non-empty cell to the right; the unit is the following cell when it is a unit spelling
  (or the label's unit hint, or a unit written inside the value cell). A cell holding
  "Label: value" is split like a text line.
* Text lines: "Label: value" (also '=', tab, ' - ', 2+ spaces); the label part must match exactly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.engines.extraction.labels import LabelIndex, split_label_value
from app.engines.schema import FieldDef
from app.engines.types import ExtractionMethod, Row, SourceLocation
from app.engines.units.parsing import find_numbers

_UNIT_START = re.compile(r"[A-Za-z°º%µ]")
_BARE_NUMBER = re.compile(r"[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")

METHOD_BY_KIND: dict[str, ExtractionMethod] = {
    "excel_cell": "excel_cell",
    "pdf_table_cell": "pdf_table_cell",
    "pdf_text_line": "pdf_text_line",
}


@dataclass(frozen=True)
class LabelMatch:
    fields: list[FieldDef]
    label_text: str
    value_text: str
    unit_text: str | None  # a separate unit cell
    unit_hint: str | None  # from the label, e.g. "Rated flow (USgpm)"
    location: SourceLocation  # the value cell / line
    method: ExtractionMethod
    quote: str


def _is_unit_cell(text: str, index: LabelIndex) -> bool:
    return index.table.lookup(text).recognised and not find_numbers(text)


def _looks_like_unit(text: str, index: LabelIndex) -> bool:
    """An unrecognised short unit-like cell after a bare number (reported as unknown_unit rather
    than silently dropped): at most 2 words / 12 characters, no digits-only text, not a label."""
    words = text.split()
    return (
        0 < len(words) <= 2 and len(text) <= 12 and bool(_UNIT_START.match(text))
        and not index.is_label(text) and text.casefold() not in index.table.non_unit_words
    )


def match_row(row: Row, index: LabelIndex) -> list[LabelMatch]:
    if not row.cells:
        return []
    if row.cells[0].location.kind == "pdf_text_line":
        return _match_text_line(row, index)
    return _match_cells(row, index)


def _match_text_line(row: Row, index: LabelIndex) -> list[LabelMatch]:
    cell = row.cells[0]
    split = split_label_value(cell.text, index)
    if split is None:
        return []
    return [
        LabelMatch(split.fields, split.label_text, split.value_text, None, split.unit_hint,
                   cell.location, "pdf_text_line", row.text)
    ]


def _match_cells(row: Row, index: LabelIndex) -> list[LabelMatch]:
    cells = row.cells
    method = METHOD_BY_KIND[cells[0].location.kind]
    matches: list[LabelMatch] = []
    i = 0
    while i < len(cells):
        fields, hint = index.match(cells[i].text)
        if not fields:
            split = split_label_value(cells[i].text, index)
            if split is not None:
                matches.append(
                    LabelMatch(split.fields, split.label_text, split.value_text, None,
                               split.unit_hint, cells[i].location, method, row.text)
                )
            i += 1
            continue
        wants_unit = any(f.value_type == "quantity" for f in fields)
        j = i + 1
        lead_unit: str | None = None
        if (
            wants_unit and j + 1 < len(cells) and _is_unit_cell(cells[j].text, index)
            and find_numbers(cells[j + 1].text)
        ):
            lead_unit = cells[j].text  # "Rated flow | m³/h | 120"
            j += 1
        if j >= len(cells) or index.is_label(cells[j].text):
            i += 1
            continue
        value_cell = cells[j]
        unit_text = lead_unit
        consumed = j
        if unit_text is None and wants_unit and j + 1 < len(cells):
            following = cells[j + 1].text
            bare_number = _BARE_NUMBER.fullmatch(value_cell.text.strip()) is not None
            if _is_unit_cell(following, index) or (
                bare_number and _looks_like_unit(following, index)
            ):
                unit_text = following
                consumed = j + 1
        matches.append(
            LabelMatch(fields, cells[i].text, value_cell.text, unit_text, hint,
                       value_cell.location, method, row.text)
        )
        i = consumed + 1
    return matches
