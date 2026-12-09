"""Scenario model for the synthetic demo dataset (loaded from ``p101_scenario.yaml``).

The scenario is the single source of truth for every generated document and for the hand-written
gold values. Writers are generic: they only know the document formats, never a particular file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

SCENARIO_PATH = Path(__file__).with_name("p101_scenario.yaml")

DocFormat = Literal["xlsx", "pdf_table", "pdf_lines", "pdf_scanned"]
DocRole = Literal["pds", "project_spec", "material_spec", "vendor_offer", "other"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TableRow(_Strict):
    """A section header (``section``) or a label/value/unit data row."""

    section: str | None = None
    field: str | None = None  # schema field key the row feeds (None for non-field rows)
    label: str | None = None
    value: str | None = None
    unit: str | None = None
    numeric: bool = False  # write the value as a number even without a unit

    @model_validator(mode="after")
    def _check(self) -> TableRow:
        if (self.section is None) == (self.label is None):
            raise ValueError("a table row is either a section or a labelled row")
        return self

    @property
    def is_number(self) -> bool:
        return self.value is not None and (self.unit is not None or self.numeric)


class TableSpec(_Strict):
    header: list[str]
    rows: list[TableRow]


class LineEntry(_Strict):
    text: str
    field: str | None = None
    style: Literal["normal", "heading"] = "normal"
    gap_before: int = 0  # blank line slots before this line (nothing is drawn in a gap)


class Edit(_Strict):
    op: Literal["remove_field", "set_unit", "set_value", "set_line"]
    field: str
    unit: str | None = None
    value: str | None = None
    text: str | None = None


class Expectation(_Strict):
    mechanism: str
    field: str | None = None
    detail: str


class DocumentSpec(_Strict):
    id: str
    path: str
    base: str | None = None
    format: DocFormat | None = None
    role: DocRole | None = None
    vendor: str | None = None
    purpose: str = ""
    title: str = ""
    subtitle: str | None = None
    sheet: str = "Sheet1"
    preamble: list[TableRow] = Field(default_factory=list)
    table: str | None = None
    lines: list[LineEntry] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    variant_note: str | None = None
    edits: list[Edit] = Field(default_factory=list)
    use_with: list[str] = Field(default_factory=list)
    expected_detection: list[Expectation] = Field(default_factory=list)


class ResolvedDocument(_Strict):
    """A document with its base merged, its table expanded and its edits applied."""

    id: str
    path: str
    format: DocFormat
    role: DocRole
    vendor: str | None
    purpose: str
    title: str
    subtitle: str | None
    sheet: str
    preamble: list[TableRow]
    header: list[str]
    rows: list[TableRow]
    lines: list[LineEntry]
    notes: list[str]
    variant_of: str | None
    use_with: list[str]
    expected_detection: list[Expectation]

    @property
    def file_name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


class GoldSource(_Strict):
    doc: str
    original_value: str
    original_unit: str | None = None


class GoldField(_Strict):
    sources: list[GoldSource]
    corroborated_by: list[str] = Field(default_factory=list)
    normalised_value: str | None = None
    normalised_unit: str | None = None
    proposed_mds_display: str | None = None
    derivation: dict[str, str] | None = None
    expected_text_value: str | None = None
    expression_multiplier: str | None = None
    pressure_basis: str | None = None
    demo_assumptions: list[str] = Field(default_factory=list)


class TbeConfigGold(_Strict):
    assumption: str
    weights: dict[str, str]
    severity_weights: dict[str, str]
    completeness_credit: dict[str, str]
    item_importance: str


class VendorGold(_Strict):
    doc: str
    classes: list[Literal["compliant", "deviating", "unclear", "missing"]]
    clarifications: list[str] = Field(default_factory=list)
    flow_explanation: str | None = None
    flow_rule_text: str | None = None
    tbe: dict[str, str]


class VendorsGold(_Strict):
    items: list[str]
    tbe_config: TbeConfigGold
    proposed_severity_by_item: dict[str, Literal["minor", "major", "critical"]]
    by_vendor: dict[str, VendorGold]


class Gold(_Strict):
    mds: dict[str, GoldField]
    vendors: VendorsGold


class Scenario(_Strict):
    dataset: str
    banner: str
    project: str
    equipment_tag: str
    fixed_timestamp: str
    regenerate_command: str
    tables: dict[str, TableSpec]
    documents: list[DocumentSpec]
    gold: Gold

    def resolve(self) -> list[ResolvedDocument]:
        by_id = {d.id: d for d in self.documents}
        return [self._resolve(d, by_id) for d in self.documents]

    def _resolve(self, doc: DocumentSpec, by_id: dict[str, DocumentSpec]) -> ResolvedDocument:
        merged = doc
        if doc.base is not None:
            base = by_id[doc.base]
            data = base.model_dump()
            data.update(doc.model_dump(exclude_unset=True))
            data["edits"] = doc.edits
            merged = DocumentSpec.model_validate(data)
        if merged.format is None or merged.role is None:
            raise ValueError(f"document {doc.id}: format and role are required")
        table = self.tables[merged.table] if merged.table else TableSpec(header=[], rows=[])
        preamble = list(merged.preamble)
        rows = list(table.rows)
        lines = list(merged.lines)
        for edit in merged.edits:
            preamble, rows, lines = _apply_edit(doc.id, edit, preamble, rows, lines)
        notes = list(merged.notes)
        if merged.variant_note:
            notes.append(merged.variant_note)
        return ResolvedDocument(
            id=merged.id,
            path=merged.path,
            format=merged.format,
            role=merged.role,
            vendor=merged.vendor,
            purpose=merged.purpose,
            title=merged.title,
            subtitle=merged.subtitle,
            sheet=merged.sheet,
            preamble=preamble,
            header=table.header,
            rows=rows,
            lines=lines,
            notes=notes,
            variant_of=doc.base,
            use_with=merged.use_with,
            expected_detection=merged.expected_detection,
        )


def _apply_edit(
    doc_id: str,
    edit: Edit,
    preamble: list[TableRow],
    rows: list[TableRow],
    lines: list[LineEntry],
) -> tuple[list[TableRow], list[TableRow], list[LineEntry]]:
    if edit.op == "set_line":
        if edit.text is None:
            raise ValueError(f"{doc_id}: set_line needs text")
        hits = [i for i, line in enumerate(lines) if line.field == edit.field]
        if len(hits) != 1:
            raise ValueError(f"{doc_id}: set_line field {edit.field} matched {len(hits)} lines")
        lines = list(lines)
        lines[hits[0]] = lines[hits[0]].model_copy(update={"text": edit.text})
        return preamble, rows, lines

    def edit_rows(source: list[TableRow]) -> tuple[list[TableRow], int]:
        out: list[TableRow] = []
        hits = 0
        for row in source:
            if row.field != edit.field:
                out.append(row)
                continue
            hits += 1
            if edit.op == "set_unit":
                out.append(row.model_copy(update={"unit": edit.unit}))
            elif edit.op == "set_value":
                out.append(row.model_copy(update={"value": edit.value}))
            # remove_field: drop the row
        return out, hits

    preamble, hits_pre = edit_rows(preamble)
    rows, hits_rows = edit_rows(rows)
    if hits_pre + hits_rows != 1:
        raise ValueError(f"{doc_id}: edit {edit.op} on {edit.field} matched {hits_pre + hits_rows}")
    return preamble, rows, lines


def load_scenario(path: Path = SCENARIO_PATH) -> Scenario:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Scenario.model_validate(data)
